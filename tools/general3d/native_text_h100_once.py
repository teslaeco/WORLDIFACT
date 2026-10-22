"""One H100 native TEXT->3D Runpod pilot, only after private image qualification.

The old TRELLIS.2 operator, previous R2 models, any customer billing ledger and
existing endpoints are not mutated. Exactly one endpoint CREATE and one /run POST.
If either acknowledgement is unknown, NO automatic retry. Cleanup reconciles
the endpoint by its deterministic one-run name and validated image digest.
"""
from __future__ import annotations
import hashlib,json,math,os,re,sys,time,uuid
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'tools/runpod_worker'))
from tools.runpod_owner_v3.execute import Provider,CONTROL,RUNTIME,rows,Refused
from storage import S3Store

REPO='teslaeco/WORLDIFACT'
CONFIRM='ONE-NATIVE-TEXT-H100-MAX-6USD'
POOL='ADA_80_PRO'
REGISTRY='cmvbbpdxq000pi81ul0ltivxv'
UUID=re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}')
IMAGE=re.compile(r'ghcr\.io/teslaeco/worldifact-runpod3d@sha256:[a-f0-9]{64}')
SHA=re.compile(r'[a-f0-9]{64}')
IDENTITY=re.compile(r'[A-Za-z0-9_-]{5,100}')
IDLE_SECONDS=5
MAX_EXECUTION_SECONDS=1000
MAX_COLD_SECONDS=500
MAX_MODELED_MICRO_USD=6000000
PROMPT='Create one complete three-dimensional fantasy dragon with four visible legs, two separate wings, long tail, horns, claws and detailed anatomy. Standalone object, full body, no scene background.'
RESULT='native-text-h100-operator-receipt.json'
STATE=Path('native-text-provider-state.json')

def require(ok,reason):
 if not ok:raise Refused(reason)
def identity(env):
 require(env.get('GITHUB_REPOSITORY')==REPO and
  env.get('GITHUB_EVENT_NAME')=='push' and
  env.get('GITHUB_REF')=='refs/heads/main' and
  env.get('GITHUB_RUN_ATTEMPT')=='1' and
  env.get('NATIVE_TEXT_CONFIRMATION')==CONFIRM,'TRUSTED_OWNER_ONE_SHOT_MAIN_REQUIRED')
 require(re.fullmatch(r'[0-9]{4,20}',env.get('GITHUB_RUN_ID','')) is not None,
         'TRUSTED_GITHUB_RUN_ID_REQUIRED')
 require(UUID.fullmatch(env.get('NATIVE_TEXT_JOB_ID','')) and
  SHA.fullmatch(env.get('NATIVE_TEXT_SCOPE','')) and
  IMAGE.fullmatch(env.get('NATIVE_TEXT_APPROVED_IMAGE','')),
  'EXACT_NATIVE_TEXT_IMAGE_JOB_SCOPE_REQUIRED')
 require(env.get('NATIVE_TEXT_REVIEWED_LICENSE')=='true' and
  env.get('NATIVE_TEXT_CPU_CONTRACT_PASS')=='true' and
  env.get('NATIVE_TEXT_IMAGE_CPU_VALIDATED')=='true',
  'LICENSE_CPU_OR_IMAGE_REVIEW_MISSING')
 require(env.get('ARTIFACT_BUCKET')=='worldifact-artifacts' and
  env.get('ARTIFACT_S3_ENDPOINT','').startswith('https://') and
  bool(env.get('ARTIFACT_ACCESS_KEY_ID')) and bool(env.get('ARTIFACT_SECRET_ACCESS_KEY')),
  'PRIVATE_R2_CONFIG_UNCONFIRMED')
 return dict(run=env['GITHUB_RUN_ID'],job=env['NATIVE_TEXT_JOB_ID'],
             scope=env['NATIVE_TEXT_SCOPE'],image=env['NATIVE_TEXT_APPROVED_IMAGE'])

def quote(api):
 eps=rows(api.request(CONTROL,'GET','/v2/serverless'),'endpoints')
 pods=rows(api.request(CONTROL,'GET','/v2/pods'),'pods')
 volumes=rows(api.request(CONTROL,'GET','/v2/network-volumes'),'networkVolumes')
 require(not pods,'PREEXISTING_PAID_POD_REQUIRES_REVIEW')
 require(all(isinstance(x,dict) and x.get('workers',{}).get('min')==0 for x in eps),
         'ALWAYS_ON_ENDPOINT_REQUIRES_REVIEW')
 catalog=api.request(CONTROL,'GET','/v2/catalog/gpus?include=AVAILABILITY&product=SERVERLESS&count=1')
 require(isinstance(catalog,dict) and isinstance(catalog.get('gpus'),list) and len(catalog['gpus'])<=300,
         'H100_PRICE_CATALOG_UNVERIFIED')
 available=[]
 for gpu in catalog['gpus']:
  if not isinstance(gpu,dict):continue
  rate=gpu.get('price',{}).get('serverless') if isinstance(gpu.get('price'),dict) else None
  if (gpu.get('pool')==POOL and gpu.get('memory')==80 and
   re.search(r'\bH100\b',str(gpu.get('name','')),re.I) and
   type(rate) in (int,float) and math.isfinite(rate) and 0<rate<=5.25 and
   gpu.get('availability') in ('HIGH','MEDIUM','LOW')):
    available.append(rate)
 require(available,'H100_80GB_COST_OR_SUPPLY_UNAVAILABLE')
 rate=min(available)
 rateMicroUsdPerSecond=math.ceil(rate*1000000/3600)
 modeled=(MAX_EXECUTION_SECONDS+MAX_COLD_SECONDS+IDLE_SECONDS)*rateMicroUsdPerSecond
 require(modeled<=MAX_MODELED_MICRO_USD,
         'MAXIMUM_H100_BUDGET_EXCEEDED')
 return dict(hourlyUsd=rate,microUsdSecond=rateMicroUsdPerSecond,
             modeledGpuUsd=modeled/1000000),eps,len(volumes)

def endpoint_plan(x,env):
 vars={k:env.get(k,'') for k in ('ARTIFACT_S3_ENDPOINT','ARTIFACT_BUCKET','ARTIFACT_REGION',
   'ARTIFACT_ACCESS_KEY_ID','ARTIFACT_SECRET_ACCESS_KEY')}
 return {'name':'WORLDIFACT-NATIVE-TEXT-'+x['run'],
    'image':x['image'],'registry':REGISTRY,'type':'QUEUE',
    'gpu':{'pools':[POOL],'count':1,'minCudaVersion':'12.4'},
    'disk':100,'workers':{'min':0,'max':1,'idleTimeout':IDLE_SECONDS},
    'scaling':{'type':'QUEUE_DELAY','queueDelay':4},
    'timeout':1200000,'flashboot':'OFF',
    'dataCenterIds':[],'mounts':{'network':[],'global':[]},
    'env':{**vars,'WORLDIFACT_NATIVE_TEXT_ENABLED':'true',
          'WORLDIFACT_NATIVE_TEXT_JOB_ID':x['job'],
          'WORLDIFACT_NATIVE_TEXT_SCOPE':x['scope']}}

def checked_endpoint(candidate,plan):
 require(isinstance(candidate,dict) and isinstance(candidate.get('id'),str)
  and IDENTITY.fullmatch(candidate['id']) is not None,'PAID_ENDPOINT_ACK_UNKNOWN')
 require(all(candidate.get(k)==plan[k] for k in ('name','image','registry','type','disk','timeout'))
  and candidate.get('gpu',{}).get('pools')==[POOL]
  and candidate.get('workers',{}).get('min')==0
  and candidate.get('workers',{}).get('max')==1
  and candidate.get('workers',{}).get('idleTimeout')==IDLE_SECONDS
  and candidate.get('mounts',{}).get('network')==[]
  and candidate.get('mounts',{}).get('global')==[],
  'ENDPOINT_BUDGET_OR_IMAGE_READBACK_MISMATCH')
 return candidate['id']

def cleanup(api,x,plan,created=None):
 endpoint=created
 if endpoint is None:
  entries=rows(api.request(CONTROL,'GET','/v2/serverless'),'endpoints')
  matches=[e for e in entries if isinstance(e,dict) and
   e.get('name')==plan['name'] and e.get('image')==x['image']]
  require(len(matches)<=1,'ENDPOINT_IDENTITY_AMBIGUOUS_MANUAL_CLEANUP')
  if not matches:return {'deleted':True,'alreadyAbsent':True}
  endpoint=matches[0]
 endpoint_id=checked_endpoint(endpoint,plan)
 path='/v2/serverless/'+endpoint_id
 live=api.request(CONTROL,'GET',path)
 if live is None:return {'deleted':True,'alreadyAbsent':True}
 checked_endpoint(live,plan)
 try:api.request(CONTROL,'DELETE',path)
 except Refused:pass # A lost DELETE acknowledgement must not cause another DELETE.
 for _ in range(12):
  if api.request(CONTROL,'GET',path) is None:return {'deleted':True}
  time.sleep(5)
 return {'deleted':False,'reason':'TARGETED_ENDPOINT_DELETE_UNCONFIRMED'}

def validate_durable_native_game(store,prefix,job):
 """R2 is authoritative only when original GLB and strict owner receipt match.
 No retries, no writes and no trust in unbounded provider output.
 """
 from native_text_shap_e import fingerprint,REVISION,MODEL
 raw=store.read(prefix+'result.json',262144)
 require(raw is not None,'PRIVATE_R2_RECEIPT_NOT_DURABLE')
 try:final=json.loads(raw)
 except (ValueError,TypeError):raise Refused('PRIVATE_R2_RECEIPT_UNPARSABLE') from None
 require(type(final) is dict and final.get('revision')==REVISION and
   final.get('jobId')==job['jobId'] and final.get('scope')==job['scope'] and
   final.get('fingerprint')==fingerprint(job) and
   final.get('model')==MODEL and final.get('subject')==job['subject'] and
   final.get('realTextConditioning') is True and final.get('referenceImages')==0 and
   final.get('has8kTextures') is False and final.get('makeReady') is False and
   final.get('printReady') is False and final.get('ownerGalleryRegistered') is False and
   final.get('state')=='GAME_EXPERIMENTAL_REVIEW_REQUIRED',
   'NEURAL_RESULT_PROVENANCE_UNVERIFIED')
 art=final.get('artifact')
 require(type(art) is dict and
   art.get('key')==prefix+'outputs/game.glb' and
   art.get('mime')=='model/gltf-binary' and
   isinstance(art.get('sha256'),str) and SHA.fullmatch(art['sha256']) and
   type(art.get('bytes')) is int and 28<=art['bytes']<=64*1024*1024,
   'PRIVATE_GAME_ASSET_RECEIPT_UNVERIFIED')
 content=store.read(art['key'],64*1024*1024)
 require(content is not None and len(content)==art['bytes'] and
   content[:4]==b'glTF' and
   len(content)>=12 and int.from_bytes(content[8:12],'little')==len(content) and
   hashlib.sha256(content).hexdigest()==art['sha256'],
   'PRIVATE_GAME_ASSET_FULL_SHA_UNVERIFIED')
 geometry=final.get('geometry')
 require(type(geometry) is dict and type(geometry.get('triangleCount')) is int and
   100<=geometry['triangleCount']<=2000000 and
   type(geometry.get('meshCount')) is int and geometry['meshCount']>0,
   'NEURAL_GEOMETRY_RECEIPT_UNVERIFIED')
 return final

def native_job(x,now):
 from native_text_shap_e import validate,REVISION
 j={'revision':REVISION,'jobId':x['job'],'scope':x['scope'],
    'subject':'dragon','prompt':PROMPT,'seed':42,'expiresAt':now+3600000}
 return validate(j,now)

def run(env,*,api=None,store=None,sleep=time.sleep,clock=time.time):
 from native_text_shap_e import fingerprint,REVISION
 x=identity(env)
 api=api or Provider(env.get('RUNPOD_API_KEY',''))
 rate,endpoints,volumes=quote(api)
 plan=endpoint_plan(x,env)
 require(not any(e.get('name')==plan['name'] for e in endpoints),
         'PRIOR_GITHUB_RUN_ENDPOINT_EXISTS')
 store=store or S3Store.from_env()
 job=native_job(x,int(clock()*1000));prefix=f"jobs/native-text-pilot-v1/{x['scope']}/{x['job']}/"
 # Provider submit identity and spend ceiling BEFORE any paid resource creation.
 for key in ('operator-create-intent.json','operator-dispatch-claim.json','claim.json','result.json'):
  require(store.read(prefix+key,262144) is None,'PREEXISTING_NATIVE_TEXT_PAID_JOB_RECONCILE')
 proof={'revision':'worldifact-native-text-paid-dispatch-v1','jobId':x['job'],
   'scope':x['scope'],'image':x['image'],'githubRunId':x['run'],
   'fingerprint':fingerprint(job),'rateUsdPerHour':rate['hourlyUsd'],
   'maxModeledUsd':6,'modeledGpuUsd':rate['modeledGpuUsd'],
   'maxWorkers':1,'minWorkers':0,'runpodPostLimit':1,'promptSha256':hashlib.sha256(PROMPT.encode()).hexdigest()}
 require(store.create_json(prefix+'operator-create-intent.json',proof),
         'PRIOR_PAID_PROVIDER_CREATE_INTENT_RECONCILE')
 receipt={'revision':'worldifact-native-text-pilot-operator-result-v1','runId':x['run'],
  'jobId':x['job'],'providerInvoiceUsd':None,'modeledGpuUsd':rate['modeledGpuUsd'],
  'rateUsdPerHour':rate['hourlyUsd'],'status':'RECONCILIATION_REQUIRED',
  'pointDebit':0,'automaticPaidRetry':False,'endpointCleanup':{'deleted':False}}
 created=None;endpoint_id=None;provider_id=None;create_attempted=False
 try:
  create_attempted=True
  created=api.request(CONTROL,'POST','/v2/serverless',plan)
  endpoint_id=checked_endpoint(created,plan)
  checked_endpoint(api.request(CONTROL,'GET','/v2/serverless/'+endpoint_id),plan)
  require(store.create_json(prefix+'operator-dispatch-claim.json',
         {'revision':proof['revision'],'fingerprint':proof['fingerprint'],
          'endpointId':endpoint_id,'job':job}),
         'PAID_SUBMIT_ALREADY_CLAIMED')
  # The ONLY paid job POST. No retry if HTTP ACK is missing or malformed.
  accepted=api.request(RUNTIME,'POST','/v2/'+endpoint_id+'/run',{
    'input':job,'policy':{'executionTimeout':MAX_EXECUTION_SECONDS*1000,'ttl':2700000}})
  require(isinstance(accepted,dict) and isinstance(accepted.get('id'),str)
          and IDENTITY.fullmatch(accepted['id']),
          'PAID_PROVIDER_ACK_UNKNOWN_NO_RETRY')
  provider_id=accepted['id']
  receipt['providerId']=provider_id
  require(store.create_json(prefix+'operator-provider-accepted.json',
   {'fingerprint':proof['fingerprint'],'endpointId':endpoint_id,'providerId':provider_id}),
   'PAID_ACCEPTANCE_ALREADY_EXISTS')
  deadline=time.monotonic()+2200
  terminal=None
  while time.monotonic()<deadline:
   status=api.request(RUNTIME,'GET',f'/v2/{endpoint_id}/status/{provider_id}')
   if isinstance(status,dict) and status.get('status') in ('COMPLETED','FAILED','CANCELLED','TIMED_OUT'):
    terminal=status;break
   sleep(15)
  require(terminal is not None,'PROVIDER_TERMINAL_NOT_CONFIRMED')
  receipt['providerStatus']=terminal['status']
  require(terminal['status']=='COMPLETED','NATIVE_TEXT_PROVIDER_NO_USABLE_OUTPUT')
  # The provider may return an error wrapper or discard large output metadata,
  # even AFTER the worker has committed a complete artifact + receipt to R2.
  # Never resubmit a paid job because of this response mismatch: reconcile by
  # authenticated full-byte R2 evidence bound to this exact owner/job/prompt.
  final=validate_durable_native_game(store,prefix,job)
  output=terminal.get('output')
  provider_value=output.get('result') if isinstance(output,dict) else None
  receipt['providerResultMatchesR2']=provider_value==final
  receipt['modelGlbSha256']=final['artifact']['sha256']
  receipt['modelGlbBytes']=final['artifact']['bytes']
  receipt['status']='GAME_EXPERIMENTAL_REVIEW_REQUIRED'
 except Exception as e:
  code=str(e)
  receipt['failure']=code if isinstance(e,Refused) and re.fullmatch(r'[A-Z0-9_]{1,100}',code) else 'UNKNOWN_PROVIDER_OR_R2_STATE_RECONCILE'
 finally:
  # If the provider CREATE acknowledgement was lost, GET by this run's name
  # only; no second CREATE/submit regardless of cleanup result.
  try:
   receipt['endpointCleanup']=cleanup(api,x,plan,created if endpoint_id else None) if create_attempted else {'deleted':True,'notCreated':True}
  except Exception:
   receipt['endpointCleanup']={'deleted':False,'reason':'OPERATOR_MANUAL_CLEANUP_REQUIRED'}
  if receipt['endpointCleanup'].get('deleted') is not True:
   receipt['status']='FAILED_CLEANUP_REQUIRES_OPERATOR'
  receipt['stopTime']=int(clock())
  try:receipt['durableReceiptCreated']=store.create_json(prefix+'operator-completion.json',receipt)
  except Exception:receipt['durableReceiptCreated']=False
  Path(RESULT).write_text(json.dumps(receipt,sort_keys=True)+'\n')
  print(json.dumps(receipt,sort_keys=True))
 return receipt

def cleanup_only(env):
 x=identity(env)
 provider=Provider(env.get('RUNPOD_API_KEY',''))
 plan=endpoint_plan(x,env)
 result=cleanup(provider,x,plan)
 print(json.dumps({'jobId':x['job'],'githubRunId':x['run'],'endpointCleanup':result},sort_keys=True))
 return result.get('deleted') is True

if __name__=='__main__':
 if len(sys.argv)==2 and sys.argv[1]=='--reconcile-cleanup':
  if not cleanup_only(os.environ):raise SystemExit(2)
 elif len(sys.argv)==1:
  result=run(os.environ)
  if result['status']!='GAME_EXPERIMENTAL_REVIEW_REQUIRED' or result.get('durableReceiptCreated') is not True:
   raise SystemExit(2)
 else:raise SystemExit('NATIVE_TEXT_ARGUMENTS_REFUSED')
