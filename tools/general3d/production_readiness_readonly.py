"""Read-only Production Runpod+R2 readiness for generalized WORLDIFACT 3D.

No customer source bytes, account identifiers or credentials in logs.
No GPU, POST, DELETE, S3 PUT, point/ledger changes or retried paid requests.
"""
from __future__ import annotations
import hashlib,json,math,os,re,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"tools/runpod_worker"))
from tools.runpod_owner_v3.execute import Provider,CONTROL,rows
from storage import S3Store

SHA="fb2a19cb749c21146af658746177fa9a893ea074ab978f5beb74b072fe4e4f52"
SIZE=7956749
SOURCE_KEY=f"owner-sources/rapper-v6/{SHA}/WORLDIFACT_ULTRA_Rapper_References_20261019.zip"

class Refuse(ValueError):pass
def need(ok,name):
    if not ok:raise Refuse(name)

def original_input_status(store):
    try:head=store.client.head_object(Bucket=store.bucket,Key=SOURCE_KEY)
    except Exception as e:
        details=getattr(e,"response",{})
        status=details.get("ResponseMetadata",{}).get("HTTPStatusCode") if type(details) is dict else None
        code=details.get("Error",{}).get("Code") if type(details) is dict else None
        if status==404 and code in ("404","NotFound","NoSuchKey"):
            return {"exactOwnerArchive":"NOT_FOUND_AT_PINNED_R2_KEY","sha256Checked":False}
        raise Refuse("R2_SOURCE_HEAD_UNKNOWN") from None
    need(head.get("ContentLength")==SIZE,"R2_SOURCE_SIZE_CHANGED")
    try:body=store.client.get_object(Bucket=store.bucket,Key=SOURCE_KEY)["Body"]
    except Exception:raise Refuse("R2_SOURCE_GET_FAILED") from None
    n=0;digest=hashlib.sha256()
    try:
        while True:
            data=body.read(1024*1024)
            if not data:break
            n+=len(data);need(n<=SIZE,"R2_SOURCE_OVERSIZED")
            digest.update(data)
    except Refuse:raise
    except Exception:raise Refuse("R2_SOURCE_READ_INTERRUPTED") from None
    finally:body.close()
    need(n==SIZE and digest.hexdigest()==SHA,"R2_SOURCE_FULL_HASH_MISMATCH")
    return {"exactOwnerArchive":"FULL_BYTES_SHA256_VERIFIED","sha256Checked":True}

def provider_summary(provider):
    endpoints=rows(provider.request(CONTROL,"GET","/v2/serverless"),"endpoints")
    pods=rows(provider.request(CONTROL,"GET","/v2/pods"),"pods")
    volumes=rows(provider.request(CONTROL,"GET","/v2/network-volumes"),"networkVolumes")
    catalog=provider.request(CONTROL,"GET","/v2/catalog/gpus?include=AVAILABILITY&product=SERVERLESS&count=1")
    need(type(catalog) is dict and type(catalog.get("gpus")) is list
         and len(catalog["gpus"])<300,"H100_CATALOG_UNAVAILABLE")
    prices=[]
    for gpu in catalog["gpus"]:
        if type(gpu) is not dict:continue
        price=gpu.get("price",{}).get("serverless") if type(gpu.get("price")) is dict else None
        if (gpu.get("pool")=="ADA_80_PRO" and gpu.get("memory")==80 and
                re.search(r"\bH100\b",str(gpu.get("name","")),re.I)
                and type(price) in (float,int) and math.isfinite(price)
                and 0<price<30 and gpu.get("availability") in ("HIGH","MEDIUM","LOW")):
            prices.append({"hourlyUsd":round(price,4),
                           "modeled40MinUsd":round(price*40/60,4),
                           "availability":gpu["availability"]})
    return {"authenticatedGet":True,"endpoints":len(endpoints),"pods":len(pods),
            "networkVolumes":len(volumes),
            "alwaysOnWorkers":sum(1 for ep in endpoints if type(ep) is dict
                and type(ep.get("workers")) is dict
                and type(ep["workers"].get("min")) is int and ep["workers"]["min"]>0),
            "h10080ServerlessChoices":prices}

def main():
    state={"state":"READ_ONLY_GENERAL3D_PREFLIGHT",
           "runpodWrites":0,"r2Writes":0,"paidGpuCalls":0,
           "newModelGenerated":False}
    try:
        need(os.environ.get("GITHUB_REPOSITORY")=="teslaeco/WORLDIFACT"
             and os.environ.get("GITHUB_REF")=="refs/heads/main"
             and os.environ.get("GITHUB_RUN_ATTEMPT")=="1",
             "MAIN_FIRST_ATTEMPT_REQUIRED")
        provider=Provider(os.environ.get("RUNPOD_API_KEY",""))
        state["runpod"]=provider_summary(provider)
        state["rapperSourceR2"]=original_input_status(S3Store.from_env())
        state["approvedGenericImageDigest"]="71ef1ee205d5ca4704650a73b6a463323d20b261dd578e15170a93fc9a991299"
        state["preparedGenericOwnerJobVerified"]=False
    except Refuse as error:
        code=str(error)
        state.update(state="READ_ONLY_GENERAL3D_BLOCKED",
                     reason=code if re.fullmatch("[A-Z0-9_]{1,80}",code) else "UNKNOWN_READ_ONLY_FAILURE")
    except Exception:
        state.update(state="READ_ONLY_GENERAL3D_UNCONFIRMED",
                     reason="RUNPOD_OR_R2_PROBE_UNAVAILABLE")
    print(json.dumps(state,sort_keys=True))
    if state["state"]!="READ_ONLY_GENERAL3D_PREFLIGHT":raise SystemExit(2)

if __name__=="__main__":main()
