"""Post-mortem read-only inventory of the exact first H100 native-text failure.

Only Runpod GET account resources and Cloudflare R2 HEAD of known immutable
keys; never creates, retries, stops or deletes a paid worker or R2 artifact.
"""
from __future__ import annotations
import json,os,re,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'tools/runpod_worker'))
from tools.runpod_owner_v3.execute import Provider,CONTROL,rows,Refused
from storage import S3Store
RUN='39767834512'
JOB='f9ff09f3-e395-4bc4-ba53-76c26230f830'
SCOPE='55055d5f79ce5573d5fb08fb0b0ca7295fe32385ba172872dc2843b51d5d7249'
IMAGE='ghcr.io/teslaeco/worldifact-runpod3d@sha256:61be07903ed292daf8154b92346cdaae419211e5200c3e3fa4e732043cfcc624'
TARGET='WORLDIFACT-NATIVE-TEXT-'+RUN
PREFIX=f'jobs/native-text-pilot-v1/{SCOPE}/{JOB}/'
FILES=(
 'operator-create-intent.json','operator-dispatch-claim.json',
 'operator-provider-accepted.json','claim.json','result.json',
 'outputs/game.glb','operator-completion.json'
)
PROVIDER_JOB='0e037a65-948f-43a6-b350-ae6dcf800c9e-u2'
SAFE_WORKER_REASONS={
 'NATIVE_TEXT_UNKNOWN_NO_PAID_RETRY','NATIVE_TEXT_CUDA_GPU_REQUIRED',
 'PINNED_NEURAL_MODEL_FILES_UNVERIFIED','NATIVE_TEXT_NEURAL_MESH_INVALID',
 'NATIVE_TEXT_OPERATOR_NOT_BOUND','NATIVE_TEXT_REQUEST_OWNER_SCOPE_MISMATCH',
 'NATIVE_TEXT_INCOMPLETE_RECONCILE_NO_PAID_RETRY','NATIVE_TEXT_REFUSED',
 'NATIVE_TEXT_RESULT_IDENTITY_CHANGED','INVALID_NATIVE_TEXT_GLB',
 'NATIVE_TEXT_GLB_GEOMETRY_INVALID','INVALID_NATIVE_TEXT_GEOMETRY_COUNT'
}
def provider_output_evidence(api,store):
 # One read of the exact immutable dispatch claim; no raw provider output leaked.
 raw=store.read(PREFIX+'operator-dispatch-claim.json',262144)
 if raw is None:return {'available':False,'reason':'NO_DURABLE_DISPATCH_CLAIM'}
 try:claim=json.loads(raw)
 except (ValueError,TypeError):return {'available':False,'reason':'INVALID_DISPATCH_CLAIM'}
 job=claim.get('job') if type(claim) is dict else None
 endpoint=claim.get('endpointId') if type(claim) is dict else None
 if (type(job) is not dict or job.get('jobId')!=JOB or job.get('scope')!=SCOPE or
  not isinstance(endpoint,str) or re.fullmatch('[A-Za-z0-9_-]{5,100}',endpoint) is None):
  return {'available':False,'reason':'DISPATCH_IDENTITY_UNVERIFIED'}
 try:status=api.request('https://api.runpod.ai','GET',f'/v2/{endpoint}/status/{PROVIDER_JOB}')
 except Refused:return {'available':False,'reason':'PROVIDER_STATUS_UNAVAILABLE_AFTER_CLEANUP'}
 if type(status) is not dict:return {'available':False,'reason':'PROVIDER_STATUS_EXPIRED_OR_UNAVAILABLE'}
 output=status.get('output')
 if type(output) is not dict:return {'available':True,'providerStatus':status.get('status') if status.get('status') in ('COMPLETED','FAILED','CANCELLED','TIMED_OUT') else 'UNVERIFIED','outputKind':'non-object'}
 state=output.get('state')
 reason=output.get('reason')
 return {'available':True,
  'providerStatus':status.get('status') if status.get('status') in ('COMPLETED','FAILED','CANCELLED','TIMED_OUT') else 'UNVERIFIED',
  'outputKind':'object',
  'workerState':state if state in ('REFUSED','RECONCILIATION_REQUIRED','COMPLETED') else 'UNVERIFIED',
  'workerReason':reason if reason in SAFE_WORKER_REASONS else 'UNKNOWN_OR_NOT_RETURNED'}

class EvidenceRefused(ValueError):pass
def need(ok,code):
 if not ok:raise EvidenceRefused(code)
def head_present(client,bucket,key):
 try:
  obj=client.head_object(Bucket=bucket,Key=key)
  size=obj.get('ContentLength')
  need(type(size) is int and 0<=size<=64*1024*1024,
      'NATIVE_TEXT_R2_OBJECT_SIZE_UNCONFIRMED')
  return {'present':True,'bytes':size,'hasShaMetadata':bool(re.fullmatch('[a-f0-9]{64}',obj.get('Metadata',{}).get('sha256','')))}
 except EvidenceRefused:raise
 except Exception as error:
  response=getattr(error,'response',{})
  status=response.get('ResponseMetadata',{}).get('HTTPStatusCode') if type(response) is dict else None
  code=response.get('Error',{}).get('Code') if type(response) is dict else None
  if status==404 and code in ('404','NoSuchKey','NotFound'):return {'present':False}
  raise EvidenceRefused('NATIVE_TEXT_R2_HEAD_NOT_CONFIRMED') from None
def summarize(api,store):
 endpoints=rows(api.request(CONTROL,'GET','/v2/serverless'),'endpoints')
 pods=rows(api.request(CONTROL,'GET','/v2/pods'),'pods')
 volumes=rows(api.request(CONTROL,'GET','/v2/network-volumes'),'networkVolumes')
 need(all(type(ep) is dict for ep in endpoints),'PROVIDER_ENDPOINT_INVENTORY_UNTRUSTED')
 target=[ep for ep in endpoints if ep.get('name')==TARGET]
 need(len(target)<=1,'NATIVE_TARGET_ENDPOINT_ID_AMBIGUOUS')
 if target:need(target[0].get('image')==IMAGE,'NATIVE_TARGET_IMAGE_UNEXPECTED')
 objects={name:head_present(store.client,store.bucket,PREFIX+name) for name in FILES}
 return {'revision':'worldifact-first-native-h100-readonly-evidence-v1',
  'sourceRun':RUN,'providerResourceOperations':['GET /v2/serverless','GET /v2/pods','GET /v2/network-volumes'],
  'targetEndpointAbsent':len(target)==0,'targetEndpointScaleToZero':target[0].get('workers',{}).get('min')==0 if target else None,
  'accountEndpointCount':len(endpoints),'accountRunningPodsCount':len(pods),
  'accountNetworkVolumesCount':len(volumes),
  'allAccountMinWorkersZero':all(ep.get('workers',{}).get('min')==0 for ep in endpoints),
  'privateR2KnownObjectMetadata':objects,
  'postCleanupProviderStatusEvidence':provider_output_evidence(api,store),
  'runpodCreates':0,'runpodSubmissions':0,'runpodDeletes':0,'r2Writes':0,
  'customerLedgerWrites':0,'neuralModelSuccessClaimed':False}
def main():
 need(os.environ.get('GITHUB_REPOSITORY')=='teslaeco/WORLDIFACT'
  and os.environ.get('GITHUB_EVENT_NAME')=='push'
  and os.environ.get('GITHUB_REF')=='refs/heads/main'
  and os.environ.get('GITHUB_RUN_ATTEMPT')=='1'
  and os.environ.get('NATIVE_INCIDENT_CONFIRMATION')=='CHECK-FIRST-H100-NATIVE-FAILURE-NO-WRITES'
  and os.environ.get('ARTIFACT_BUCKET')=='worldifact-artifacts',
  'TRUSTED_READONLY_PRODUCTION_EVENT_REQUIRED')
 try:
  report=summarize(Provider(os.environ.get('RUNPOD_API_KEY','')),S3Store.from_env())
  print(json.dumps(report,sort_keys=True))
  if not report['targetEndpointAbsent'] or report['accountRunningPodsCount']!=0:
   raise SystemExit(2)
 except EvidenceRefused as e:
  print(json.dumps({'state':'READ_ONLY_UNCONFIRMED','reason':str(e),
   'providerMutations':0,'customerChanges':0}))
  raise SystemExit(2)
 except Exception:
  print(json.dumps({'state':'READ_ONLY_UNCONFIRMED','reason':'RUNPOD_OR_R2_READ_FAILED',
   'providerMutations':0,'customerChanges':0}))
  raise SystemExit(2)
if __name__=='__main__':main()
