"""Read the exact second Shap-E Dragon H100 pilot, without triggering GPU.
Run only under approved GitHub workflow_run identity. Reuse original
full SHA and geometry validator, do not register a customer gallery entry.
"""
from __future__ import annotations
import json,os
from tools.general3d.native_text_result_readback import (
 verify_existing_result,QARefused,SCOPE,S3Store)
JOB='6ba52d1c-35eb-4885-8dba-6ec41b9824a3'
RUN_ID='39784190733'
SOURCE_SHA='cdb100d649758a0791c6a3ee39fa1e183f32469c'
def main():
 if (os.environ.get('GITHUB_REPOSITORY')!='teslaeco/WORLDIFACT' or
     os.environ.get('GITHUB_EVENT_NAME')!='workflow_run' or
     os.environ.get('APPROVED_H100_SOURCE_RUN_ID')!=RUN_ID or
     os.environ.get('APPROVED_H100_SOURCE_SHA')!=SOURCE_SHA or
     os.environ.get('ARTIFACT_BUCKET')!='worldifact-artifacts'):
  raise QARefused('WRONG_PAID_SOURCE_NO_R2_READ')
 try:
  outcome=verify_existing_result(S3Store.from_env(),job_id=JOB,scope=SCOPE,subject='dragon')
  print(json.dumps(outcome,sort_keys=True))
 except QARefused as e:
  print(json.dumps({'status':'POSTFIX_GLB_NOT_VERIFIED','reason':str(e),'gpuCalls':0}))
  raise SystemExit(2)
 except Exception:
  print(json.dumps({'status':'POSTFIX_GLB_NOT_VERIFIED','reason':'PRIVATE_READ_OR_GEOMETRY_UNAVAILABLE','gpuCalls':0}))
  raise SystemExit(2)
if __name__=='__main__':main()
