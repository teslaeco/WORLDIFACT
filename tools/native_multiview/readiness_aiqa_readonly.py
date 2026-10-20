"""Recheck owner Rapper R2 source against the AI-QA reviewed masks, no GPU writes."""
from __future__ import annotations
import json
from pathlib import Path
import live_readiness_readonly as base

QA_SHA="fc2e5fcdd1af20439d2be6b5a72633c3669d13a4a916abc8a3fa7f498d9fc610"
QA_BYTES=24_614
QA_KEY=base.PREFIX+"WORLDIFACT_RAPPER_FOUR_MASKS_AI_QA_REVIEWED_20261020.zip"

def main():
    # Isolated job process: changing module constants affects this interpreter only.
    # Never change the historical DRAFT receipt or rewrite old production markers.
    base.MASK_SHA=QA_SHA
    base.MASK_BYTES=QA_BYTES
    base.MASK_KEY=QA_KEY
    base.main()
    path=Path("native-h100-readiness.json")
    report=json.loads(path.read_text())
    report["maskAdmission"]="AI_VISUAL_QA_NOT_MANUFACTURING_APPROVED"
    report["maskSha256"]=QA_SHA
    Path("native-rapper-aiqa-readiness.json").write_text(
        json.dumps(report,sort_keys=True)+"\n")
    print(json.dumps({"status":report.get("status"),"reasonCodes":report.get("reasons",[]),
          "input":report.get("input"),
          "gpuCreated":0,"modelGenerated":False,"maskAdmission":"AI_VISUAL_QA_ONLY"},
          sort_keys=True))

if __name__=="__main__":main()
