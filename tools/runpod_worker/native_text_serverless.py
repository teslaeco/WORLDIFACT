"""Optional isolated Runpod Serverless handler for REAL Shap-E text->GLB.

Cannot start unless a one-off trusted owner/scope binding exists. Reuses existing
S3Store with create-only R2 claims, not legacy image-conditioned job contract.
The Runpod API's paid dispatch must be separately admitted; no API POST here.
"""
from __future__ import annotations
import os,re
from native_text_shap_e import Refused,run_once,validate
from storage import S3Store

UUID=re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}')
SHA=re.compile(r'[0-9a-f]{64}')
VALID_ERRORS={'NATIVE_TEXT_OPERATOR_NOT_BOUND','NATIVE_TEXT_REQUEST_OWNER_SCOPE_MISMATCH',
 'INVALID_NATIVE_TEXT_ENVELOPE','INVALID_NATIVE_TEXT_IDENTITY',
 'UNAPPROVED_TEXT_SUBJECT','INVALID_NATIVE_TEXT_PROMPT','INVALID_NATIVE_TEXT_SEED',
 'EXPIRED_OR_UNBOUNDED_NATIVE_TEXT_JOB','NATIVE_TEXT_JOB_CLAIM_CONFLICT',
 'NATIVE_TEXT_INCOMPLETE_RECONCILE_NO_PAID_RETRY','NATIVE_TEXT_RESULT_IDENTITY_CHANGED',
 'PINNED_NEURAL_MODEL_FILES_UNVERIFIED','NATIVE_TEXT_CUDA_GPU_REQUIRED',
 'NATIVE_TEXT_VRAM_UNQUALIFIED','NATIVE_TEXT_LATENT_COUNT_INVALID',
 'NATIVE_TEXT_NEURAL_MESH_INVALID','INVALID_NATIVE_TEXT_GLB',
 'INVALID_NATIVE_TEXT_GEOMETRY_COUNT','NATIVE_TEXT_PRIVATE_R2_SHA_MISMATCH',
 'NATIVE_TEXT_RESULT_CLAIM_CONFLICT','NATIVE_TEXT_R2_FINAL_READBACK_FAILED'}
def checked_owner_bind(event,env):
 if (env.get('WORLDIFACT_NATIVE_TEXT_ENABLED')!='true' or
     env.get('WORLDIFACT_NATIVE_TEXT_JOB_ID','')=='' or
     not UUID.fullmatch(env.get('WORLDIFACT_NATIVE_TEXT_JOB_ID','')) or
     not SHA.fullmatch(env.get('WORLDIFACT_NATIVE_TEXT_SCOPE',''))):
  raise Refused('NATIVE_TEXT_OPERATOR_NOT_BOUND')
 job=event.get('input') if type(event) is dict else None
 job=validate(job)
 if(job['jobId']!=env['WORLDIFACT_NATIVE_TEXT_JOB_ID'] or
    job['scope']!=env['WORLDIFACT_NATIVE_TEXT_SCOPE']):
  raise Refused('NATIVE_TEXT_REQUEST_OWNER_SCOPE_MISMATCH')
 return job
def handle(event,env=None,store=None,infer=None):
 env=os.environ if env is None else env
 try:
  job=checked_owner_bind(event,env)
  if store is None:store=S3Store.from_env()
  result=run_once(job,store,**({'infer':infer} if infer else {}))
  return {'state':'COMPLETED','result':result}
 except Refused as e:
  code=str(e)
  # Runpod must report a failed task rather than COMPLETED with an error-like
  # ordinary output. Do not expose private exception strings or raw input.
  return {'error':code if code in VALID_ERRORS else 'NATIVE_TEXT_REFUSED','state':'REFUSED'}
 except Exception:
  # Unknown errors can include keys or prompts; report only the fixed code.
  # Returning 'error' keeps provider job metrics distinct from real success.
  return {'error':'NATIVE_TEXT_UNKNOWN_NO_PAID_RETRY','state':'RECONCILIATION_REQUIRED'}

if __name__=='__main__':
 if os.environ.get('WORLDIFACT_NATIVE_TEXT_ENABLED')!='true':
  raise SystemExit('NATIVE_TEXT_OPERATOR_NOT_BOUND')
 import runpod
 runpod.serverless.start({'handler':handle})
