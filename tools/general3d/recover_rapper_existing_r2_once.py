"""Recover exact owner Rapper source from a DIFFERENT private R2 object key.

No Oracle SSH, no public exposure, no GPU or account/credit updates.
List only known owner source prefixes; never scan tenant-wide job objects.
Exact bytes+SHA and ZIP contents must match prior to a create-only R2 PUT.
A missing source is an honest no-op, not permission to invent input.
"""
from __future__ import annotations
import hashlib, io, json, os, re, zipfile
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"tools"/"runpod_worker"))
SHA = "fb2a19cb749c21146af658746177fa9a893ea074ab978f5beb74b072fe4e4f52"
SIZE = 7_956_749
NAME = "WORLDIFACT_ULTRA_Rapper_References_20261019.zip"
BUCKET = "worldifact-artifacts"
TARGET = "owner-sources/rapper-v6/" + SHA + "/" + NAME
PREFIXES = ("owner-sources/rapper-v6/", "owner-sources/rapper/",
            "owner-sources/20261019/", "experiments/rapper-v6/",
            "worldifact/rapper-v6/")
EXPECTED = {
    "hero_front.png":"fa2f5636855bd4b2a8c16cb22e61ecafe4f7daa0f3e15ec9df206cc8fd9ed7d5",
    "multiview_design_sheet.png":"984e78667d9d5dbebed4765a75e42e3ff81327f53f1053f81a43685ae97b45ff",
    "front_view_uncalibrated.png":"60d3fb2a3fc8d59c47e49c7b8d5328ce27bf8ad0506da31583d719536a23d648",
    "three_quarter_view_uncalibrated.png":"9f9db64b54197ed932cc7226c2c91b89f50b89d9ff3948c8750e2610f97d2ec2",
    "side_view_uncalibrated.png":"19b00f482e4f55a1d0c2d2256c7563b9c516ccb2b73529a8339af5c25562446b",
    "back_view_uncalibrated.png":"f7cb422049962543e364c484b96cf1815bb3c49856cf857c6af6f22c3b582200"
}
class Stop(Exception): pass
def demand(ok, code):
    if not ok: raise Stop(code)
def digest(data):return hashlib.sha256(data).hexdigest()

def verify(raw):
    demand(type(raw) is bytes and len(raw)==SIZE and digest(raw)==SHA, "ZIP_BYTES_SHA_MISMATCH")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            p="WORLDIFACT_ULTRA_Rapper/"
            items=z.namelist()
            demand(len(items)==len(set(items)) and set(items)==
                   ({p+n for n in EXPECTED}|{p+"reference_manifest.json",p+"CODEX_TASK.md"}),
                   "OWNER_ZIP_CONTENT_MISMATCH")
            demand(z.testzip() is None, "ZIP_CRC_MISMATCH")
            manifest=json.loads(z.read(p+"reference_manifest.json"))
            demand(manifest.get("project")=="WORLDIFACT ULTRA", "OWNER_MANIFEST_MISMATCH")
            for name, sha in EXPECTED.items():
                raw_img=z.read(p+name)
                demand(digest(raw_img)==sha and
                       manifest.get("images",{}).get(name,{}).get("sha256")==sha,
                       "ORIGINAL_REFERENCE_SHA_MISMATCH")
    except Stop:raise
    except Exception:raise Stop("ZIP_FORMAT_OR_CONTENTS_INVALID") from None

def full_bytes(client,key):
    response=client.get_object(Bucket=BUCKET,Key=key)
    body=response["Body"];chunks=[];total=0
    try:
        while True:
            item=body.read(1024*1024)
            if not item:break
            total+=len(item);demand(total<=SIZE, "SOURCE_OBJECT_OVERSIZED")
            chunks.append(item)
    finally:body.close()
    raw=b"".join(chunks)
    verify(raw)
    return raw

def head(client,key):
    try:return client.head_object(Bucket=BUCKET,Key=key)
    except Exception as e:
        r=getattr(e,"response",None)
        status=r.get("ResponseMetadata",{}).get("HTTPStatusCode") if type(r) is dict else None
        code=r.get("Error",{}).get("Code") if type(r) is dict else None
        if status==404 and code in ("404","NotFound","NoSuchKey"):return None
        raise Stop("R2_OBJECT_HEAD_UNKNOWN") from None

def candidates(client):
    matched=[]
    for prefix in PREFIXES:
        token=None
        for _ in range(3):
            kwargs={"Bucket":BUCKET,"Prefix":prefix,"MaxKeys":100}
            if token:kwargs["ContinuationToken"]=token
            page=client.list_objects_v2(**kwargs)
            demand(type(page) is dict, "INVALID_LIST_RESULT")
            for item in page.get("Contents",[]):
                key=item.get("Key","")
                if (type(key) is str and key !=TARGET and
                    key.startswith(prefix) and len(key)<512 and
                    type(item.get("Size")) is int and item["Size"]==SIZE and
                    (key.endswith("/"+NAME) or key.endswith("/"+SHA+".zip") or key==prefix+NAME)):
                    matched.append(key)
            if not page.get("IsTruncated",False):break
            token=page.get("NextContinuationToken")
            demand(type(token) is str and 0<len(token)<256, "PAGINATION_UNKNOWN")
        else:raise Stop("OWNER_PREFIX_MORE_THAN_THREE_PAGES")
    return list(dict.fromkeys(matched))

def recover(client):
    existing=head(client,TARGET)
    if existing is not None:
        raw=full_bytes(client,TARGET)
        return {"state":"EXACT_OWNER_R2_ALREADY_VERIFIED","bytes":len(raw),
                "sha256Verified":True,"r2Writes":0,"gpuCalls":0}
    matches=candidates(client)
    for key in matches:
        try:source=full_bytes(client,key)
        except Stop:continue
        # A maximum of one original user-owned byte-exact source object.
        demand(head(client,TARGET) is None, "TARGET_APPEARED_RECONCILE_FIRST")
        try:
            client.put_object(Bucket=BUCKET,Key=TARGET,Body=source,
               ContentType="application/zip",ContentLength=len(source),
               IfNoneMatch="*",Metadata={"sha256":SHA})
        except Exception:raise Stop("CREATE_ONLY_RESULT_UNKNOWN_DO_NOT_RETRY") from None
        checked=full_bytes(client,TARGET)
        demand(checked==source, "FULL_REMOTE_READBACK_DIFFERENT")
        return {"state":"OWNER_ARCHIVE_RECOVERED_FROM_PRIVATE_R2",
                "sha256Verified":True,"bytes":len(source),"r2Writes":1,"gpuCalls":0}
    return {"state":"OWNER_ARCHIVE_NOT_PRESENT_IN_KNOWN_PRIVATE_R2_PREFIXES",
            "candidateKeysInspected":len(matches),"sha256Verified":False,"r2Writes":0,
            "gpuCalls":0}

def main():
    response={"state":"OWNER_RECOVERY_NOT_EXECUTED","r2Writes":0,"gpuCalls":0}
    try:
        demand(os.environ.get("GITHUB_REPOSITORY")=="teslaeco/WORLDIFACT" and
               os.environ.get("GITHUB_REF")=="refs/heads/main" and
               os.environ.get("GITHUB_RUN_ATTEMPT")=="1", "TRUSTED_FIRST_MAIN_REQUIRED")
        demand(os.environ.get("ARTIFACT_BUCKET")==BUCKET,
               "PRIVATE_BUCKET_MISMATCH")
        from tools.runpod_worker.storage import S3Store
        store=S3Store.from_env()
        response=recover(store.client)
    except Stop as e:
        response={"state":"OWNER_RECOVERY_BLOCKED","reason":str(e),
                  "r2Writes":None,"gpuCalls":0}
    except Exception:
        response={"state":"OWNER_RECOVERY_INCONCLUSIVE","r2Writes":None,"gpuCalls":0}
    print(json.dumps(response,sort_keys=True))
    if response["state"] in ("OWNER_RECOVERY_BLOCKED","OWNER_RECOVERY_INCONCLUSIVE"):
        raise SystemExit(2)

if __name__=="__main__":main()
