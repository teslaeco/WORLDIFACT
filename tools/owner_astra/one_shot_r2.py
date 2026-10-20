"""Immutable R2 one-shot admission and private result persistence for owner Astra smoke."""
from __future__ import annotations
import hashlib,json,os,re,sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'tools'/'runpod_worker'))
from tools.runpod_worker.storage import S3Store

MARKER=ROOT/"ops"/"OWNER_ASTRA_RAPPER_PAID_ONCE_20261020.json"
ROOT_PREFIX="ops/worldifact-owner-astra-rapper-p0/"
SOURCE_SHA="80571d593471f06e52635f544b280c2a63e9c490213c2473050fa89742e15e42"
KEYS=("schemaVersion","operation","operationId","sourceSha256","sourceMode","maxModeledAstraUsd","maxGpuCreation","allowRetries","approvedByOwner")

def marker():
    data=json.loads(MARKER.read_text())
    if (type(data) is not dict or set(data)!=set(KEYS) or
        data.get("schemaVersion")!=1 or data.get("operation")!="OWNER_ASTRA_PLAN_ONCE" or
        data.get("sourceSha256")!=SOURCE_SHA or
        data.get("sourceMode")!="TEXT_ONLY_NO_IMAGE_CLAIM" or
        data.get("maxModeledAstraUsd")!=0.50 or data.get("maxGpuCreation")!=0 or
        data.get("allowRetries") is not False or data.get("approvedByOwner") is not True or
        not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}",data.get("operationId",""))):
        raise ValueError("UNREVIEWED_OWNER_MARKER")
    return data

def verify_context(env):
    if (env.get("GITHUB_REPOSITORY")!="teslaeco/WORLDIFACT" or
        env.get("GITHUB_EVENT_NAME")!="push" or env.get("GITHUB_REF")!="refs/heads/main" or
        env.get("GITHUB_RUN_ATTEMPT")!="1"):
        raise ValueError("TRUSTED_MAIN_ONCE_ONLY")

def prefix(data):
    return ROOT_PREFIX+data["operationId"]+"/"

def admission(store, data):
    obj={"kind":"ASTRA_DISPATCH_CLAIM_NO_RETRY","operationId":data["operationId"],
         "sourceSha256":SOURCE_SHA,"sourceImagesSupplied":False,
         "maxModeledUsd":0.5,"allowRetries":False}
    key=prefix(data)+"paid-dispatch-claim.json"
    if not store.create_json(key,obj):raise ValueError("ALREADY_CLAIMED_OR_UNCERTAIN_NO_RETRY")
    return key

def store_result(store,data,result):
    if result.get("operationId")!=data["operationId"] or result.get("mode")!="live" or result.get("agent")!="WORLDIFACT_NATIVE_AGENT_P0":
        raise ValueError("WRONG_AGENT_RESULT")
    if result.get("execution",{}).get("gpuStarted") is not False or result.get("provenance",{}).get("geometry")!="NOT_GENERATED":
        raise ValueError("FALSE_GPU_CLAIM")
    usage=result.get("providerUsage")
    if not isinstance(usage,dict) or usage.get("model")!="gpt-6-astra" or not usage.get("attemptReserved"):
        raise ValueError("INVALID_PAID_PROVIDER_RECEIPT")
    raw=json.dumps(result,separators=(",",":"),ensure_ascii=False).encode()
    if not 200<len(raw)<60000:raise ValueError("INVALID_PLAN_SIZE")
    path=prefix(data)+"private-agent-plan.json"
    if not store.create_json(path,result):raise ValueError("PLAN_ALREADY_STORED")
    readback=store.read(path,60000)
    if hashlib.sha256(readback or b"").hexdigest()!=hashlib.sha256(raw).hexdigest():
        raise ValueError("PLAN_READBACK_FAILED")
    return {"status":"ASTRA_PLAN_PERSISTED","sourceMode":"TEXT_ONLY_NO_IMAGES",
            "model":"gpt-6-astra","operationId":data["operationId"],
            "planSha256":hashlib.sha256(raw).hexdigest(),
            "inputTokens":usage["inputTokens"],"outputTokens":usage["outputTokens"],
            "gpuStarted":False,"actual3dModel":False,"privateR2Stored":True,
            "providerResponseId":usage.get("responseId")}

def main(argv, env=os.environ):
    data=marker()
    verify_context(env)
    store=S3Store.from_env()
    if store.bucket!="worldifact-artifacts":raise ValueError("R2_BUCKET_NOT_REVIEWED")
    if len(argv)!=2 or argv[1] not in ("claim","persist"):raise ValueError("INVALID_COMMAND")
    if argv[1]=="claim":
        admission(store,data)
        print(json.dumps({"status":"ONE_SHOT_R2_CLAIM_PERSISTED","paidPostDispatched":False}))
    else:
        p=Path(".private-worldifact-agent-result.json")
        if not p.is_file() or p.is_symlink() or p.stat().st_size>60000:raise ValueError("PRIVATE_PLAN_MISSING")
        response=json.loads(p.read_text())
        print(json.dumps(store_result(store,data,response),sort_keys=True))

if __name__=="__main__":
    try:main(sys.argv)
    except Exception as exc:
        message=str(exc)
        allowed={"UNREVIEWED_OWNER_MARKER","TRUSTED_MAIN_ONCE_ONLY","ALREADY_CLAIMED_OR_UNCERTAIN_NO_RETRY",
                 "WRONG_AGENT_RESULT","FALSE_GPU_CLAIM","INVALID_PAID_PROVIDER_RECEIPT",
                 "INVALID_PLAN_SIZE","PLAN_ALREADY_STORED","PLAN_READBACK_FAILED","R2_BUCKET_NOT_REVIEWED",
                 "INVALID_COMMAND","PRIVATE_PLAN_MISSING"}
        print(json.dumps({"status":"NO_GO","reason":message if message in allowed else "R2_OR_RUNTIME_ERROR","noAutomaticPaidRetry":True}))
        raise SystemExit(2)
