"""Prepare (do not publish) one hash-pinned H100 GAME-only experiment marker.

The immutable original GAME and eight authentic renders are approved for an
experiment display; the refused MAKE and any supplier/print approval stay false.
No cloud credentials or billable provider requests are used here.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from tools.runpod_h100_print import publish

SOURCE_RUN=39069183817
EXECUTION_COMMIT="ba7ea6f434fadc1cee8a3ae22c6e1c09b8ad803e"
PUBLIC_ASSETS=publish.PUBLIC_BASE

def require(test,code):
    if not test:raise ValueError(code)

def checked_facts(value):
    require(type(value) is dict and value.get("status")=="H100_REAL_GAME_CURATED_QA_VERIFIED"
            and value.get("sourceRunId")==SOURCE_RUN and value.get("sourceCommit")==EXECUTION_COMMIT
            and value.get("supplierAccepted") is False and value.get("printReady") is False
            and value.get("publicationApproved") is False and value.get("providerWriteCalls")==0,
            "DERIVED_PROOF_INVALID")
    selected=publish.specs(value["assets"],PUBLIC_ASSETS)
    require(set(selected)==PUBLIC_ASSETS and selected["outputs/game.glb"]["sha256"]==
            "6b1a00fd87b189850d3f2e208ce946703a94087edac6a4bc98c50512fafce3a7",
            "REAL_GAME_ARTIFACTS_CHANGED")
    require(value.get("qa",{}).get("game",{}).get("triangles")==925468
            and value["qa"]["game"]["texture"]["sizeVerified"] is True
            and value["qa"]["game"]["topology"]["status"]=="FAIL"
            and value["qa"]["make"]["status"]=="REFUSED"
            and value["qa"]["make"]["triangles"] is None
            and value["qa"]["make"]["thickness"]["status"]=="UNKNOWN",
            "ACTUAL_QA_STATUS_CHANGED")
    require(value.get("plannerResume",{}).get("repairStatus")=="completed"
            and value["plannerResume"]["ultrafastObserved"] is True
            and value.get("gpuResume",{}).get("astraCallsAdded")==0,
            "PAID_PROVENANCE_CHANGED")
    return selected

def file_item(path,name):
    path=publish.regular(path)
    return {"name":name,"bytes":path.stat().st_size,"sha256":publish.file_digest(path)}

def assemble(proof, now):
    selected=checked_facts(proof)
    run=publish.json_file(ROOT/publish.RUN)
    code_commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    require(re.fullmatch(r"[a-f0-9]{40}",code_commit),"REVIEW_CODE_COMMIT_INVALID")
    require(run["id"]==publish.EXPERIMENT_ID and run["image"]==proof["gpuResume"]["image"]
            and run["sourceManifestSha256"]==publish.file_digest(ROOT/publish.SOURCE)
            and run["reviewManifestSha256"]==publish.file_digest(ROOT/publish.REVIEW),
            "SOURCE_IMAGE_REVIEW_IDENTITY_CHANGED")
    marker={
        "schemaVersion":1,"id":publish.EXPERIMENT_ID,"enabled":True,
        "scope":publish.FIXED_SCOPE,"jobId":publish.FIXED_JOB_ID,
        "reviewedCodeCommit":code_commit,
        "sourceManifestSha256":publish.file_digest(ROOT/publish.SOURCE),
        "reviewManifestSha256":publish.file_digest(ROOT/publish.REVIEW),
        "runActivationSha256":publish.file_digest(ROOT/publish.RUN),
        "image":run["image"],"imageSourceCommit":run["imageSourceCommit"],
        "imageBuildRunId":run["imageBuildRunId"],
        "imageReceiptSha256":proof["gpuResume"]["imageReceiptSha256"],
        "executionRunId":str(SOURCE_RUN),"executionSourceCommit":EXECUTION_COMMIT,
        "resultSha256":proof["resultSha256"],
        "evidenceFiles":proof["evidenceFiles"],"assets":proof["assets"],
        "viewerFiles":[file_item(ROOT/publish.PUBLIC_PATH/name,name)
                       for name in publish.VIEWER_FILES],
        "galleryEntry":file_item(ROOT/publish.GALLERY_FILE,publish.GALLERY_FILE),
        "publicationReview":{
            "accepted":True,
            "reviewedAt":now.isoformat().replace("+00:00","Z"),
            "reviewedBy":"WORLDIFACT QA — operator visual inspection of actual 8 PBR/clay renders and GLB",
            "reviewedAssetSha256":[selected[name]["sha256"] for name in sorted(selected)]
        },
        "display":{
            "title":"WORLDIFACT H100 robot — 3D experiment",
            "summary":"An actual GPT-6 Astra-reviewed H100-generated digital robot, with verified 8K texture atlases and authentic eight-view renders. GAME only: automated structural MAKE repair was refused, so this is not a print-ready object.",
            "notes":[
                "GAME geometry: 925,468 triangles and approximately 200 mm study height. 8K atlas size is not 8K source detail.",
                "MAKE structural export refused (VOXEL_COMPONENT_TRACKING_LIMIT). No STL/3MF or manufacturing approval.",
                "JLC3DP and Sculpteo preliminary B2B inquiries sent; supplier price and delivery are UNKNOWN."
            ]
        },
        "qa":proof["qa"],"plannerResume":proof["plannerResume"],"gpuResume":proof["gpuResume"],
    }
    publish.validate_marker(marker,(ROOT/publish.SOURCE).read_bytes(),
        (ROOT/publish.RUN).read_bytes(),ROOT,now=now)
    return marker

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--facts",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    require(not args.output.exists(),"OUTPUT_ALREADY_EXISTS")
    proof=publish.json_file(args.facts)
    marker=assemble(proof,datetime.now(timezone.utc))
    args.output.write_text(json.dumps(marker,indent=2,ensure_ascii=False)+"\n")
    print("MARKER_VALIDATED_FOR_EXPERIMENT_GAME_ONLY")
    print("WORLDIFACT_H100_MARKER_START")
    print(json.dumps(marker,ensure_ascii=False,separators=(",",":")))
    print("WORLDIFACT_H100_MARKER_END")

if __name__=="__main__":
    try:main()
    except Exception as error:
        code=str(error)
        if not isinstance(error,ValueError) or not re.fullmatch(r"[A-Z0-9_]{1,100}",code):code="PUBLICATION_MARKER_DERIVATION_FAILED"
        print(code,file=sys.stderr)
        raise SystemExit(1) from None
