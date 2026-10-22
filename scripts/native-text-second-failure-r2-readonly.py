"""Fixed-key read-only forensic inspection of exact second paid H100 Shap-E job.
No provider POST, no GPU, no R2 writes or customer ledger access. Never logs
raw prompts, fingerprints, secrets, arbitrary stack traces or artifact bytes.
"""
from __future__ import annotations
import json,os,re,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'/'runpod_worker'))
from storage import S3Store
PREFIX='jobs/native-text-pilot-v1/55055d5f79ce5573d5fb08fb0b0ca7295fe32385ba172872dc2843b51d5d7249/6ba52d1c-35eb-4885-8dba-6ec41b9824a3/'
PHASES=('CLAIMED','CUDA_VERIFIED','WEIGHTS_VERIFIED','MODELS_LOADED',
 'LATENTS_SAMPLED','MESH_DECODED','GLB_EXPORTED','GLB_UPLOADED','RESULT_COMMITTED')
FILES=('operator-create-intent.json','operator-dispatch-claim.json','operator-provider-accepted.json',
 'claim.json','result.json','failure.json','operator-completion.json')
REASONS=frozenset({'NATIVE_TEXT_UNKNOWN_NO_PAID_RETRY','PINNED_NEURAL_MODEL_FILES_UNVERIFIED',
 'NATIVE_TEXT_CUDA_GPU_REQUIRED','NATIVE_TEXT_VRAM_UNQUALIFIED',
 'NATIVE_TEXT_LATENT_COUNT_INVALID','NATIVE_TEXT_NEURAL_MESH_INVALID','INVALID_NATIVE_TEXT_GLB',
 'INVALID_NATIVE_TEXT_GEOMETRY_COUNT','NATIVE_TEXT_PRIVATE_R2_SHA_MISMATCH',
 'NATIVE_TEXT_RESULT_CLAIM_CONFLICT','NATIVE_TEXT_R2_FINAL_READBACK_FAILED'})
def inspect(store):
 evidence={}
 for name in FILES:
  raw=store.read(PREFIX+name,262144)
  evidence[name]={'present':raw is not None}
  if name=='failure.json' and raw:
   try:
    document=json.loads(raw)
    failure_reason=document.get('reason') if isinstance(document,dict) else None
    last_phase=document.get('lastDurablePhase') if isinstance(document,dict) else None
    evidence[name]['lastPhase']=last_phase if last_phase in PHASES else 'UNKNOWN'
    evidence[name]['reason']=failure_reason if failure_reason in REASONS else 'UNKNOWN'
   except Exception:evidence[name]['reason']='INVALID_FAILURE_RECEIPT'
 for phase in PHASES:
  raw=store.read(PREFIX+'progress/'+phase+'.json',262144)
  evidence['progress/'+phase+'.json']={'present':raw is not None}
 # Never stream a 64MB model merely to check existence.
 try:
  head=store.client.head_object(Bucket=store.bucket,Key=PREFIX+'outputs/game.glb')
  size=head.get('ContentLength')
  evidence['outputs/game.glb']={'present':True,'bytes':size if type(size) is int and 0<size<=64*1024*1024 else None,
    'hasHash':bool(re.fullmatch('[a-f0-9]{64}',head.get('Metadata',{}).get('sha256','')))}
 except Exception as e:
  details=getattr(e,'response',{})
  code=details.get('Error',{}).get('Code') if isinstance(details,dict) else None
  status=details.get('ResponseMetadata',{}).get('HTTPStatusCode') if isinstance(details,dict) else None
  if code in ('404','NoSuchKey','NotFound') and status==404:evidence['outputs/game.glb']={'present':False}
  else:evidence['outputs/game.glb']={'present':'UNKNOWN_READ_FAILURE'}
 return {'revision':'worldifact-native-text-second-r2-phase-forensic-v1',
  'jobId':'6ba52d1c-35eb-4885-8dba-6ec41b9824a3','sourceRun':'39784190733',
  'artifacts':evidence,'providerPosts':0,'r2Writes':0,'customerPointsDebited':0}
def main():
 if(os.environ.get('GITHUB_REPOSITORY')!='teslaeco/WORLDIFACT'
    or os.environ.get('GITHUB_EVENT_NAME')!='push' or os.environ.get('GITHUB_REF')!='refs/heads/main'
    or os.environ.get('GITHUB_RUN_ATTEMPT')!='1'
    or os.environ.get('WORLDIFACT_NATIVE_PHASE_AUDIT')!='READONLY-SECOND-H100-20261022'
    or os.environ.get('ARTIFACT_BUCKET')!='worldifact-artifacts'):
  raise SystemExit('PHASE_AUDIT_OWNER_CONTEXT_REFUSED')
 try:print(json.dumps(inspect(S3Store.from_env()),sort_keys=True))
 except Exception:print(json.dumps({'status':'PHASE_AUDIT_READ_UNCONFIRMED','providerPosts':0,'r2Writes':0}));raise SystemExit(2)
if __name__=='__main__':main()
