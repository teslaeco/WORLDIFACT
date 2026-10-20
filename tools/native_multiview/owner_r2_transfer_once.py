"""One private R2 owner transfer ZIP -> two immutable R2 objects; no GPU/API calls.

Manual owner action: upload the sealed transfer ZIP to the bucket root. The
trusted GitHub Actions runner then performs exact-byte validation and conditional
create-only writes; original photos never enter the public repo or CI logs.
"""
from __future__ import annotations
import hashlib,io,json,os,sys,zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"tools"/"runpod_worker"))
sys.path.insert(0,str(ROOT/"tools"/"native_multiview"))
from tools.runpod_worker.storage import S3Store
from tools.native_multiview.source_contract import prepare_archive, prepare_mask_bundle

NAME="WORLDIFACT_RAPPER_SINGLE_R2_TRANSFER_20261020.zip"
BYTES=5_216_291
SHA="e7dd5ecd88773d624cbcb1a10be030ef82ccf696dd60359cc2e7b9b850f3bdc9"
SOURCE_NAME="WORLDIFACT_RAPPER_4VIEWS_PRIVATE_READY_20261020.zip"
SOURCE_SHA="80571d593471f06e52635f544b280c2a63e9c490213c2473050fa89742e15e42"
SOURCE_BYTES=5_190_569
MASK_NAME="WORLDIFACT_RAPPER_FOUR_MASKS_AI_QA_REVIEWED_20261020.zip"
MASK_SHA="fc2e5fcdd1af20439d2be6b5a72633c3669d13a4a916abc8a3fa7f498d9fc610"
MASK_BYTES=24_614
PREFIX="owner-sources/rapper-multiview/"+SOURCE_SHA+"/"

class Rejected(ValueError):
    pass
def require(ok,why):
    if not ok:raise Rejected(why)
def digest(raw):return hashlib.sha256(raw).hexdigest()

def verify_bundle(raw):
    require(isinstance(raw,bytes) and len(raw)==BYTES and digest(raw)==SHA,
            "TRANSFER_SHA_OR_SIZE_CHANGED")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(z.testzip() is None,"TRANSFER_CRC_FAILED")
        require(set(z.namelist())=={SOURCE_NAME,MASK_NAME,"transfer-manifest.json"},"TRANSFER_FILES_WRONG")
        require(all(not item.is_dir() and not item.flag_bits&1
                    and "/" not in item.filename and "\\" not in item.filename
                    for item in z.infolist()),"TRANSFER_UNSAFE_PATH")
        manifest=json.loads(z.read("transfer-manifest.json"))
        require(manifest.get("schemaVersion")==1 and manifest.get("project")=="WORLDIFACT"
                and manifest.get("scope")=="owner-rapper-source-transfer"
                and manifest.get("privacy")=="PRIVATE_R2_ONLY","TRANSFER_MANIFEST_CHANGED")
        expected={SOURCE_NAME:(SOURCE_BYTES,SOURCE_SHA),MASK_NAME:(MASK_BYTES,MASK_SHA)}
        for name,(size,sha) in expected.items():
            value=manifest.get("files",{}).get(name,{})
            require(value.get("bytes")==size and value.get("sha256")==sha,
                    "TRANSFER_MANIFEST_HASH_MISMATCH")
        a=z.read(SOURCE_NAME);b=z.read(MASK_NAME)
        require(len(a)==SOURCE_BYTES and digest(a)==SOURCE_SHA
                and len(b)==MASK_BYTES and digest(b)==MASK_SHA,"OWNER_SOURCE_SHA_MISMATCH")
    source=prepare_archive(a,expected_sha256=SOURCE_SHA)
    masks=prepare_mask_bundle(source,b)
    require(len(masks)==4,"REVIEWED_FOUR_MASKS_REQUIRED")
    return {SOURCE_NAME:a,MASK_NAME:b}

def read_exact(store,key,size,sha,missing_code):
    try:
        raw=store.read(key,size)
    except Exception:raise Rejected("PRIVATE_R2_READ_UNKNOWN") from None
    require(raw is not None,missing_code)
    require(len(raw)==size and digest(raw)==sha,"PRIVATE_R2_SHA_CHANGED")
    return raw

def put_once(store,key,value):
    expected=digest(value)
    prior=store.read(key,len(value))
    if prior is not None:
        require(len(prior)==len(value) and digest(prior)==expected,"IMMUTABLE_OBJECT_CONFLICT")
        return False
    try:
        store.client.put_object(Bucket=store.bucket,Key=key,Body=value,
            ContentLength=len(value),ContentType="application/zip",
            Metadata={"sha256":expected},IfNoneMatch="*")
    except Exception:
        # Never retry after ambiguous provider ACK. Verify and reconcile first.
        raise Rejected("AMBIGUOUS_PUT_NO_RETRY") from None
    read_exact(store,key,len(value),expected,"PUT_READBACK_MISSING")
    return True

def relay(store):
    require(store.bucket=="worldifact-artifacts","WRONG_PRIVATE_BUCKET")
    raw=read_exact(store,NAME,BYTES,SHA,"OWNER_TRANSFER_NOT_UPLOADED")
    contents=verify_bundle(raw)
    writes=0
    for name,source in contents.items():
        if put_once(store,PREFIX+name,source):writes+=1
    for name,value in contents.items():
        read_exact(store,PREFIX+name,len(value),digest(value),"OUTPUT_READBACK_MISSING")
    return {"status":"OWNER_RAPPER_FOUR_VIEW_AND_REVIEWED_MASKS_R2_VERIFIED",
            "sourceSha256":SOURCE_SHA,"maskSha256":MASK_SHA,
            "transferSha256":SHA,"privateR2ObjectsVerified":2,
            "r2Writes":writes,"gpuCreated":0,"paidAstraCalls":0,
            "imageKind":"GENERATED_SYNTHETIC_UNCALIBRATED",
            "modelGenerated":False,"makeValidated":False}

def run(env,store):
    require(env.get("GITHUB_REPOSITORY")=="teslaeco/WORLDIFACT" and
            env.get("GITHUB_REF")=="refs/heads/main" and
            env.get("GITHUB_EVENT_NAME")=="push" and
            env.get("GITHUB_RUN_ATTEMPT")=="1",
            "PRODUCTION_FIRST_ATTEMPT_ONLY")
    return relay(store)

if __name__=="__main__":
    try:
        print(json.dumps(run(os.environ,S3Store.from_env()),sort_keys=True))
    except Exception as error:
        allowed={ "WRONG_PRIVATE_BUCKET","OWNER_TRANSFER_NOT_UPLOADED","TRANSFER_SHA_OR_SIZE_CHANGED",
             "TRANSFER_CRC_FAILED","TRANSFER_FILES_WRONG","TRANSFER_UNSAFE_PATH",
             "TRANSFER_MANIFEST_CHANGED","TRANSFER_MANIFEST_HASH_MISMATCH","OWNER_SOURCE_SHA_MISMATCH",
             "REVIEWED_FOUR_MASKS_REQUIRED","PRIVATE_R2_READ_UNKNOWN","PRIVATE_R2_SHA_CHANGED",
             "IMMUTABLE_OBJECT_CONFLICT","AMBIGUOUS_PUT_NO_RETRY","PUT_READBACK_MISSING",
             "OUTPUT_READBACK_MISSING","PRODUCTION_FIRST_ATTEMPT_ONLY"}
        msg=str(error)
        print(json.dumps({"status":"NO_GO","reason":msg if msg in allowed else "TRANSFER_VALIDATION_FAILED",
            "noAutomaticRetry":True,"paidGpuCalls":0,"paidAstraCalls":0}))
        raise SystemExit(2)
