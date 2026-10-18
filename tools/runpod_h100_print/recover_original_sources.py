"""Read-only one-shot recovery of immutable H100 raw/BLEND originals.

Use the existing owner RSA recipient from the completed H100 recovery. The
matching RSA private key remains outside GitHub. Never print signed URLs,
source images, raw receipts, plaintext assets or secret data.
"""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from tools.runpod_h100_print.readback_game import (
    seal_one, check as check_existing_game_source,
    SOURCE_RUN, SOURCE_COMMIT, SCOPE, JOB_ID, BUCKET)
from tools.runpod_h100_print.transfer import configured_client
from tools.runpod_h100_print import collect

SELECTION=("outputs/source.blend","raw/original.glb")
PREVIOUS_FINAL_SHA="c19b8724a8c39ff5a8bcbf4aff89dba2b4fbb93d90cc082ff9e580e3d9d75a95"
EXISTING_RECIPIENT=ROOT/"ops/RUNPOD_H100_GAME_READBACK_20261018.json"
MAX_PAYLOAD=440*1024*1024
SAFE_CODE=re.compile(r"[A-Z0-9_]{1,100}")

class RecoveryBlocked(ValueError):pass

def require(value,code):
    if not value:raise RecoveryBlocked(code)

def validate_result(raw):
    require(type(raw) is bytes and 0<len(raw)<262144,"RESULT_RECEIPT_INVALID")
    require(hashlib.sha256(raw).hexdigest()==PREVIOUS_FINAL_SHA,"PREVIOUS_RESULT_HASH_CHANGED")
    try:result=json.loads(raw)
    except Exception:raise RecoveryBlocked("PREVIOUS_RESULT_JSON_INVALID") from None
    require(type(result) is dict and result.get("state")=="REVIEW_REQUIRED"
            and result.get("jobId")==JOB_ID and result.get("makeStatus")=="REFUSED"
            and result.get("makeArtifactsExported") is False
            and result.get("inferenceAttempts")==1,"PREVIOUS_RESULT_IDENTITY_CHANGED")
    specs={collect.check_artifact(item):item for item in result.get("artifacts",[])}
    require(len(specs)==len(result["artifacts"])==len(collect.BASE),"ORIGINAL_ARTIFACTS_INCOMPLETE")
    items=[]
    for name in SELECTION:
        spec=specs[name]
        require(spec["key"]==f"jobs/{SCOPE}/{JOB_ID}/{name}"
                and 0<spec["bytes"]<=256*1024*1024,"PRIVATE_SOURCE_SCOPE_OR_SIZE_CHANGED")
        items.append({"file":name,"bytes":spec["bytes"],"sha256":spec["sha256"]})
    require(sum(item["bytes"] for item in items)<=MAX_PAYLOAD,"RECOVERY_SPLIT_REQUIRED")
    return items

def retrieve(client):
    key=f"jobs/{SCOPE}/{JOB_ID}/result.json"
    try:response=client.get_object(Bucket=BUCKET,Key=key)
    except Exception:raise RecoveryBlocked("PREVIOUS_RESULT_READ_FAILED") from None
    body=response.get("Body")
    require(body is not None,"PREVIOUS_RESULT_BODY_MISSING")
    try:raw=body.read(262145)
    finally:body.close()
    return validate_result(raw)

def main():
    # A stale marker cannot prompt a new job; this operator never creates one.
    source=json.loads(EXISTING_RECIPIENT.read_bytes())
    require(source.get("sourceRunId")==SOURCE_RUN
            and source.get("sourceCommit")==SOURCE_COMMIT
            and source.get("scope")==SCOPE
            and source.get("jobId")==JOB_ID, "PREVIOUS_RECIPIENT_CHANGED")
    try:key=serialization.load_pem_public_key(source["recipientPublicKeyPem"].encode())
    except Exception:raise RecoveryBlocked("PREVIOUS_PUBLIC_KEY_INVALID") from None
    require(isinstance(key,rsa.RSAPublicKey) and key.key_size>=3072,
            "PREVIOUS_PUBLIC_KEY_INVALID")
    fingerprint=hashlib.sha256(key.public_bytes(
        serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()
    client=configured_client(os.environ)
    items=retrieve(client)
    output=Path("h100-private-original-source")
    require(not output.exists(),"OUTPUT_MUST_BE_NEW")
    output.mkdir(mode=0o700)
    records=[]
    for item in items:
        records.append(seal_one(client,item,key,fingerprint,output))
    (output/"manifest.json").write_text(json.dumps({
        "format":"WORLDIFACT_H100_OWNER_ORIGINAL_RECOVERY",
        "sourceRunId":SOURCE_RUN,"sourceCommit":SOURCE_COMMIT,
        "previousResultSha256":PREVIOUS_FINAL_SHA,"recipientSha256":fingerprint,
        "artifacts":records,"plaintextFilesPublished":False,
        "sourceImagesIncluded":False,"newPaidGPUorAstraCalls":0,
        "printReady":False,"supplierAccepted":False
    },sort_keys=True,indent=2)+"\n")
    print(json.dumps({"status":"ENCRYPTED_OLD_SOURCE_AND_BLENDER_PRESERVED",
        "encryptedFiles":len(records),"unsealedBytesPublished":0,
        "newPaidRequests":0}))

if __name__=="__main__":
    try:main()
    except Exception as error:
        code=str(error)
        if not isinstance(error,RecoveryBlocked) or SAFE_CODE.fullmatch(code) is None:
            code="ORIGINAL_SOURCE_PRIVATE_RECOVERY_BLOCKED"
        print(code,file=sys.stderr)
        raise SystemExit(1) from None
