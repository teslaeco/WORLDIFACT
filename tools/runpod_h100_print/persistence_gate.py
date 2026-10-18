"""Fail-closed read-only H100 durable-output and checkpoint verification.

No API writes. A failed test means reconcile saved work, NOT paid retry.
"""
import json
import re

HEX = re.compile(r"[0-9a-f]{64}")
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
V2_OWNER_REFERENCE_SHA = "ef78fd74dc8a0974afe280bf89194afbe21694a040363e08596296ee008e9dbe"
V1_REVISION = "astra-runpod-blender-h100-print-v1"
V1_SCOPE = "881f163cc40c9edb9d9c690696e65e1cfec57b2f501d6f42df598e4a1f7fc3e6"
V1_JOB_ID = "cd97df75-f4ad-4488-9a9d-551cd48691e5"
BASE = frozenset({
    "raw/decoder.npz", "raw/original.glb", "raw/engine.json", "raw/texture-evidence.json",
    "outputs/game.glb", "outputs/source.blend", "outputs/scene-report.json",
    "outputs/qa.initial.json", "outputs/qa.json", "outputs/print-qa.json",
    *(f"outputs/{kind}_{view}.png" for kind in ("pbr","clay")
      for view in ("front","three_quarter","side","back"))
})
MAKE = frozenset(f"outputs/make.{ext}" for ext in ("glb","stl","3mf","blend"))
MIMES = {**{x:"application/json" for x in BASE if x.endswith(".json")},
         **{x:"image/png" for x in BASE if x.endswith(".png")},
         "raw/decoder.npz":"application/octet-stream",
         "raw/original.glb":"model/gltf-binary",
         "outputs/game.glb":"model/gltf-binary",
         "outputs/source.blend":"application/octet-stream",
         "outputs/make.glb":"model/gltf-binary",
         "outputs/make.stl":"model/stl",
         "outputs/make.3mf":"model/3mf",
         "outputs/make.blend":"application/octet-stream"}


class CloseoutRejected(ValueError):
    pass


def require(value, reason):
    if not value:
        raise CloseoutRejected(reason)


def inspect_result(result, scope, job_id, fingerprint, revision):
    require(type(scope) is str and HEX.fullmatch(scope), "SCOPE_INVALID")
    require(type(job_id) is str and UUID.fullmatch(job_id), "JOB_ID_INVALID")
    require(type(fingerprint) is str and HEX.fullmatch(fingerprint), "FINGERPRINT_INVALID")
    require(type(revision) is str and len(revision)>4 and revision != V1_REVISION
            and scope != V1_SCOPE and job_id != V1_JOB_ID,
            "NEW_V2_IDENTITY_REQUIRED")
    require(type(result) is dict and result.get("jobId")==job_id
            and result.get("revision")==revision and result.get("fingerprint")==fingerprint
            and result.get("state")=="REVIEW_REQUIRED"
            and result.get("inferenceAttempts")==1
            and result.get("automaticRetryAllowed") is False
            and result.get("referenceSha256") == V2_OWNER_REFERENCE_SHA,
            "RESULT_MISSING_OR_FAILED")
    require(all(result.get(f) is False for f in
            ("visualAccepted","supplierAccepted","printReady")),
            "FALSE_MANUFACTURING_OR_VISUAL_APPROVAL")
    exported=result.get("makeArtifactsExported")
    status=result.get("makeStatus")
    require(type(exported) is bool and
            ((exported and status=="REVIEW_REQUIRED") or (not exported and status=="REFUSED")),
            "MAKE_STATUS_CONFLICT")
    expected=BASE | (MAKE if exported else frozenset())
    artifacts=result.get("artifacts")
    require(type(artifacts) is list and len(artifacts)==len(expected),
            "INCOMPLETE_ARTIFACT_SET")
    prefix=f"jobs/{scope}/{job_id}/"
    out={}
    for item in artifacts:
        require(type(item) is dict and set(item)=={"key","bytes","sha256","mime"},
                "INVALID_ARTIFACT_FIELDS")
        key=item["key"]
        require(type(key) is str and key.startswith(prefix), "ARTIFACT_SCOPE_CHANGED")
        name=key[len(prefix):]
        require(name in expected and name not in out,"DUPLICATE_OR_UNKNOWN_ARTIFACT")
        max_size=(1024**3 if name=="raw/decoder.npz" else
                  (262144 if name.endswith(".json") else 256*1024**2))
        require(type(item["bytes"]) is int and 0<item["bytes"]<=max_size
                and type(item["sha256"]) is str and HEX.fullmatch(item["sha256"])
                and item["mime"]==MIMES[name], "INVALID_ARTIFACT_METADATA")
        out[name]=item
    require(set(out)==expected,"MISSING_ARTIFACT")
    return prefix,out


def verify_remote(store, result, scope, job_id, fingerprint, revision):
    prefix,files=inspect_result(result,scope,job_id,fingerprint,revision)
    for name,item in sorted(files.items()):
        try:
            head=store.client.head_object(Bucket=store.bucket,Key=item["key"])
        except Exception:
            raise CloseoutRejected("REMOTE_HEAD_UNKNOWN") from None
        require(head.get("ContentLength")==item["bytes"]
                and head.get("Metadata",{}).get("sha256")==item["sha256"]
                and head.get("ContentType")==item["mime"],
                "REMOTE_OBJECT_NOT_DURABLE")
        try:
            raw=store.read(prefix+"checkpoints/"+name+".json",262144)
        except Exception:
            raise CloseoutRejected("CHECKPOINT_READ_UNKNOWN") from None
        require(type(raw) is bytes and 0<len(raw)<=262144,"MISSING_CHECKPOINT_RECEIPT")
        try:
            proof=json.loads(raw)
        except Exception:
            raise CloseoutRejected("CHECKPOINT_JSON_INVALID") from None
        require(type(proof) is dict
                and proof.get("state")=="ARTIFACT_DURABLE"
                and proof.get("revision")==revision
                and proof.get("jobId")==job_id
                and proof.get("fingerprint")==fingerprint
                and proof.get("artifact")==item, "CHECKPOINT_IDENTITY_OR_HASH_CHANGED")
    return {"status":"REMOTE_FILES_AND_CHECKPOINTS_VERIFIED",
            "objects":len(files),"checkpoints":len(files),
            "makeStatus":result["makeStatus"],
            "newPaidRequests":0,"fullBytesHashed":False,
            "requiresIndependentPostCleanupByteCollector":True,
            "printReady":False,"supplierAccepted":False}
