"""Read-only H100 result/QA derivation for reviewed GAME-only publication.

No OpenAI, RunPod, order, R2 object writes or production deployment.
All original bytes and private receipts stay in the protected runner's temp folder.
Only validated public-asset SHA/size, curated QA and provenance are returned.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT / "tools/runpod_worker"))
from tools.runpod_h100_print import collect, publish
from tools.runpod_h100_print.prepare import config
from tools.runpod_h100_print.transfer import configured_client, STORAGE_BUCKET

RUN=39069183817
SOURCE_SHA="ba7ea6f434fadc1cee8a3ae22c6e1c09b8ad803e"

def require(cond,reason):
    if not cond: raise ValueError(reason)

def check_run(run):
    require(type(run) is dict and run.get("id")==RUN and run.get("head_sha")==SOURCE_SHA
        and run.get("status")=="completed" and run.get("conclusion")=="success"
        and run.get("event")=="push" and run.get("run_attempt")==1
        and run.get("repository",{}).get("full_name")=="teslaeco/WORLDIFACT"
        and run.get("head_repository",{}).get("full_name")=="teslaeco/WORLDIFACT"
        and run.get("path","").split("@",1)[0]==".github/workflows/h100-print-gpu-resume-once.yml",
        "WRONG_PRIOR_H100_RUN")
    return True

def derive():
    client=configured_client(os.environ)
    cfg=config(ROOT/publish.SOURCE,ROOT/publish.RUN,
               review_path=ROOT/publish.REVIEW,allow_expired=True)
    with tempfile.TemporaryDirectory(prefix="worldifact-h100-private-qa-") as directory:
        private=Path(directory)
        final, raw=collect.get_json(client,STORAGE_BUCKET,"result.json")
        require(final is not None and type(raw) is bytes and final.get("state")=="REVIEW_REQUIRED"
                and final.get("makeStatus")=="REFUSED" and final.get("makeArtifactsExported") is False,
                "H100_RESULT_NOT_GAME_ONLY")
        receipts=private/"receipts"
        receipts.mkdir(mode=0o700)
        (receipts/"result.json").write_bytes(raw)
        assets={collect.check_artifact(item):item for item in final.get("artifacts",[])}
        require(set(assets)==collect.BASE and final.get("inferenceAttempts")==1,"H100_ASSETS_NOT_COMPLETE")
        selected=publish.PUBLIC_BASE | publish.EVIDENCE_NAMES
        for name in sorted(selected):
            dest=private/name
            dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            collect.download(client,STORAGE_BUCKET,assets[name],dest)
        for name in publish.GPU_RESUME_RECEIPTS:
            value,data=collect.get_json(client,STORAGE_BUCKET,name)
            require(value is not None and data, "REQUIRED_GPU_RESUME_RECEIPT_MISSING")
            (receipts/name).write_bytes(data)
        data=publish.derive_local(private,cfg,root=ROOT)
        require(data["qa"]["make"]["status"]=="REFUSED"
                and data["qa"]["game"]["triangles"]==925468 and len(data["assets"])==9,
                "ACTUAL_GAME_QA_NOT_MATCHED")
        return data

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--source-run",required=True,type=Path)
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    check_run(json.loads(args.source_run.read_text()))
    if args.output is None:
        print("H100_SOURCE_RUN_VERIFIED_NO_STORAGE_ACCESS")
        return
    require(not args.output.exists(),"OUTPUT_MUST_BE_NEW")
    data=derive()
    safe={
        "schemaVersion":1,
        "sourceRunId":RUN,
        "sourceCommit":SOURCE_SHA,
        "status":"H100_REAL_GAME_CURATED_QA_VERIFIED",
        "resultSha256":data["resultSha256"],
        "evidenceFiles":data["evidenceFiles"],
        "assets":data["assets"],
        "qa":data["qa"],
        "plannerResume":data["plannerResume"],
        "gpuResume":data["gpuResume"],
        "supplierAccepted":False,
        "printReady":False,
        "publicationApproved":False,
        "manufacturingPrice":None,
        "providerWriteCalls":0,
    }
    args.output.write_text(json.dumps(safe,indent=2,ensure_ascii=False)+"\n")
    print(json.dumps({"result":safe["status"],"sourceRun":RUN,"assets":len(data["assets"]),
                      "makeStatus":"REFUSED","paidGenerationCalls":0,"supplierPrice":None}))

if __name__=="__main__":
    try:main()
    except Exception as error:
        code=str(error)
        if not isinstance(error,ValueError) or not re.fullmatch(r"[A-Z0-9_]{1,100}",code):
            code="PRIVATE_QA_DERIVATION_FAILED"
        print(code,file=sys.stderr)
        raise SystemExit(1) from None
