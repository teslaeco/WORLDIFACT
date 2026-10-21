"""One owner-approved Runpod H100 Serverless general3D pilot with immutable R2 claims.

Requires a real generic GPU image built and pinned AFTER the source code was
reviewed; a real source+mask in private R2; exact authorized scope/job UUID.
No startup without source. Never retry paid create/submit on ambiguous ACK.
The durable artifacts are saved inside the Runpod worker BEFORE endpoint cleanup.
"""
from __future__ import annotations
import hashlib,io,json,math,os,re,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'tools/runpod_worker'))
from contracts import GENERIC_REVISION,validate_job,fingerprint,Rejected
from storage import S3Store
from tools.runpod_owner_v3.execute import Provider,CONTROL,RUNTIME,rows,Refused
from tools.general3d import operator_budget
from tools.general3d.prepare_owner_existing_r2 import (
    admission_intent,admission_fingerprint,stage_existing_source,commit_staged_source)

CONFIRM='ONE-GENERAL3D-H100-MAX-6USD'
POOL='ADA_80_PRO'
REGISTRY='cmvbbpdxq000pi81ul0ltivxv'
IMAGE=re.compile(r'ghcr\.io/teslaeco/worldifact-runpod3d@sha256:[a-f0-9]{64}')
UUID=re.compile(r'[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}')
SHA=re.compile(r'[a-f0-9]{64}')
LOCAL=Path('generic3d-gpu-state.json')
CREATE_REVISION='general3d-provider-create-intent-v1'
SAFE=re.compile(r'[A-Z0-9_]{1,100}')

def need(ok,reason):
    if not ok:raise Refused(reason)

def provider_timing_ms(value):
    # Informational provider evidence, never a price or billing calculation.
    # Preserve only finite bounded numbers; missing or malformed is unknown.
    return value if type(value) in (int,float) and 0<=value<=86400000 and math.isfinite(value) else None

def ident(env,*,cleanup_mode=False):
    need(env.get('GITHUB_REPOSITORY')=='teslaeco/WORLDIFACT' and
         env.get('GITHUB_REF')=='refs/heads/main' and env.get('GITHUB_RUN_ATTEMPT')=='1',
         'TRUSTED_MAIN_FIRST_ATTEMPT_REQUIRED')
    need(env.get('GENERAL3D_CONFIRMATION')==CONFIRM,'EXPLICIT_PAID_CONFIRMATION_REQUIRED')
    job_id=env.get('GENERAL3D_JOB_ID','');scope=env.get('GENERAL3D_SCOPE','')
    run=env.get('GITHUB_RUN_ID','')
    need(bool(UUID.fullmatch(job_id)) and bool(SHA.fullmatch(scope)) and
         re.fullmatch(r'[0-9]{4,20}',run) is not None,'OWNER_JOB_IDENTITY_INVALID')
    image=env.get('GENERAL3D_APPROVED_IMAGE','')
    need(bool(IMAGE.fullmatch(image)),'REVIEWED_GENERIC_IMAGE_DIGEST_REQUIRED')
    need(env.get('GENERAL3D_APPROVED_LICENSES')=='true' and
         env.get('GENERAL3D_SM90_QUALIFIED')=='true',
         'GENERIC_IMAGE_LICENSES_OR_SM90_UNQUALIFIED')
    need(cleanup_mode or not LOCAL.exists(),'PREVIOUS_OPERATOR_STATE_REQUIRES_RECONCILIATION')
    return {'jobId':job_id,'scope':scope,'githubRunId':run,'image':image}

def read_prepared(store,identity,now_ms):
    p=f"jobs/{identity['scope']}/{identity['jobId']}/"
    raw=store.read(p+'prepared-general3d.json',262144)
    need(raw is not None,'PRIVATE_GENERIC3D_PREPARED_JOB_MISSING')
    value=json.loads(raw)
    need(type(value) is dict and value.get('revision')==GENERIC_REVISION and
         value.get('jobId')==identity['jobId'] and
         value.get('scope')==identity['scope'],'GENERIC_SOURCE_IDENTITY_MISMATCH')
    # Source must be actual identical private PNG bytes. Never dispatch with
    # reference hashes that are only JSON declarations.
    reference_size=None
    for kind in ('reference','mask'):
        claim=value.get(kind,{})
        need(type(claim) is dict and claim.get('key')==p+kind+'.png' and
             isinstance(claim.get('sha256'),str) and SHA.fullmatch(claim['sha256']),
             'PRIVATE_REFERENCE_IDENTITY_MISSING')
        blob=store.read(claim['key'],12*1024*1024)
        need(blob is not None and hashlib.sha256(blob).hexdigest()==claim['sha256']
             and blob[:8]==b'\x89PNG\r\n\x1a\n','PRIVATE_SOURCE_FULL_HASH_MISMATCH')
        from PIL import Image
        try:
            with Image.open(io.BytesIO(blob)) as img:
                need(img.format=='PNG' and img.width*img.height <= 16_000_000
                     and min(img.size)>=32,'SOURCE_IMAGE_DIMENSIONS_INVALID')
                img.load()
                if kind=='mask':
                    hist=img.convert('L').histogram()
                    frac=sum(hist[205:])/(img.width*img.height)
                    need(0.01<frac<0.98,'SOURCE_MASK_EMPTY_OR_FULL')
                if reference_size is not None:
                    need(img.size==reference_size,'SOURCE_MASK_DIMENSIONS_MISMATCH')
                reference_size=img.size
        except (OSError,ValueError):
            raise Refused('PRIVATE_SOURCE_PNG_DECODE_FAILED') from None
    for suffix in ('operator-run-claim.json','operator-dispatch-claim.json','operator-accepted.json','claim.json','result.json'):
        need(store.read(p+suffix,262144) is None,'PREVIOUS_PROVIDER_OPERATION_RECONCILE_FIRST')
    return value,p

def inventory_and_price(api):
    endpoints=rows(api.request(CONTROL,'GET','/v2/serverless'),'endpoints')
    pods=rows(api.request(CONTROL,'GET','/v2/pods'),'pods')
    volumes=rows(api.request(CONTROL,'GET','/v2/network-volumes'),'networkVolumes')
    need(not pods,'EXISTING_PAID_POD_REQUIRES_REVIEW')
    need(all(ep.get('workers',{}).get('min')==0 for ep in endpoints),
         'EXISTING_ALWAYS_ON_ENDPOINT_REQUIRES_REVIEW')
    # Existing paid network volumes may be owned by the user; do not delete,
    # reuse without ID proof, or charge for another one.
    catalogue=api.request(CONTROL,'GET','/v2/catalog/gpus?include=AVAILABILITY&product=SERVERLESS&count=1')
    need(isinstance(catalogue,dict) and isinstance(catalogue.get('gpus'),list)
         and len(catalogue['gpus'])<300,'H100_CATALOG_UNVERIFIED')
    eligible=[]
    for row in catalogue['gpus']:
        if not isinstance(row,dict):continue
        price=row.get('price',{}).get('serverless') if isinstance(row.get('price'),dict) else None
        if (row.get('pool')==POOL and row.get('memory')==80 and
            re.search(r'\bH100\b',str(row.get('name','')),re.I) and
            type(price) in (int,float) and math.isfinite(price) and 0<price<=6 and
            row.get('availability') in ('HIGH','MEDIUM','LOW')):
            eligible.append({'pool':POOL,'rateUsdPerHour':float(price),
                             'rateMicroUsdPerSecond':math.ceil(price*1e6/3600)})
    need(eligible,'NO_BOUNDED_H100_80GB_POOL')
    return min(eligible,key=lambda x:x['rateUsdPerHour']),len(volumes),endpoints

def endpoint_plan(identity,env,price):
    storage={k:env.get(k,'') for k in ('ARTIFACT_S3_ENDPOINT','ARTIFACT_BUCKET',
                      'ARTIFACT_REGION','ARTIFACT_ACCESS_KEY_ID','ARTIFACT_SECRET_ACCESS_KEY')}
    need(re.fullmatch(r'https://[a-f0-9]{32}\.r2\.cloudflarestorage\.com/?',
          storage['ARTIFACT_S3_ENDPOINT']) is not None and
         all(storage[k] for k in storage),'PRIVATE_R2_CONFIG_REQUIRED')
    name='WORLDIFACT-GENERAL3D-'+identity['githubRunId']
    return {'name':name,'image':identity['image'],'registry':REGISTRY,'type':'QUEUE',
            'gpu':{'pools':[POOL],'count':1,'minCudaVersion':'12.4'},'disk':100,
            'workers':{'min':0,'max':1,'idleTimeout':5},
            'scaling':{'type':'QUEUE_DELAY','queueDelay':4},
            'timeout':1800000,'flashboot':'OFF','dataCenterIds':[],
            'mounts':{'network':[],'global':[]},
            'env':{**storage,'ENABLE_RUNPOD_WORKER':'true',
              'ENABLE_GENERAL3D_EXPERIMENT':'true',
              'WORLDIFACT_GENERAL3D_JOB_ID':identity['jobId'],
              'WORLDIFACT_GENERAL3D_SCOPE':identity['scope'],
              'WORLDIFACT_GENERAL3D_IMAGE':identity['image']}}

def valid_created(actual,planned):
    need(isinstance(actual,dict) and re.fullmatch(r'[A-Za-z0-9_-]{5,100}',
         actual.get('id','')) is not None,'ENDPOINT_ID_UNVERIFIED')
    for key in ('name','image','registry','type','disk','timeout'):
        need(actual.get(key)==planned[key],'PROVIDER_ENDPOINT_READBACK_MISMATCH')
    need(actual.get('gpu',{}).get('pools')==planned['gpu']['pools'] and
         actual.get('gpu',{}).get('count')==1 and
         actual.get('workers',{}).get('min')==0 and
         actual.get('workers',{}).get('max')==1 and
         actual.get('workers',{}).get('idleTimeout')==5 and
         actual.get('mounts',{}).get('network')==[] and
         actual.get('mounts',{}).get('global')==[],
         'PROVIDER_UNBOUNDED_RESOURCE')
    return actual['id']

def save_local(value):
    with LOCAL.open('x') as f:
        os.chmod(LOCAL,0o600);json.dump(value,f);f.flush();os.fsync(f.fileno())

def create_intent(identity,fingerprint_value=None):
    intent={'revision':CREATE_REVISION,'name':'WORLDIFACT-GENERAL3D-'+identity['githubRunId'],
            'image':identity['image'],'githubRunId':identity['githubRunId'],
            'jobId':identity['jobId'],'scope':identity['scope']}
    if fingerprint_value is not None:intent['fingerprint']=fingerprint_value
    return intent

def save_created(intent,state):
    need(not LOCAL.is_symlink() and json.loads(LOCAL.read_text())==intent,
         'LOCAL_CREATE_INTENT_CHANGED_RECONCILE')
    pending=LOCAL.with_name(LOCAL.name+'.created')
    with pending.open('x') as f:
        os.chmod(pending,0o600);json.dump(state,f);f.flush();os.fsync(f.fileno())
    os.replace(pending,LOCAL)

def save_acceptance(store,prefix,state,provider_id):
    # Record the acknowledged ID before polling. Preserve the original claims
    # and any uncertain write; neither a conflict nor a lost ACK permits POST.
    accepted={**state,'revision':'general3d-provider-accepted-v1','providerId':provider_id}
    need(not LOCAL.is_symlink() and json.loads(LOCAL.read_text())==state,
         'LOCAL_PROVIDER_STATE_CHANGED_RECONCILE')
    pending=LOCAL.with_name(LOCAL.name+'.accepted')
    with pending.open('x') as f:
        os.chmod(pending,0o600);json.dump(accepted,f);f.flush();os.fsync(f.fileno())
    os.replace(pending,LOCAL)
    need(store.create_json(prefix+'operator-accepted.json',accepted),
         'PROVIDER_ACCEPTANCE_ALREADY_RECORDED_RECONCILE')
    raw=store.read(prefix+'operator-accepted.json',262144)
    need(raw is not None and json.loads(raw)==accepted,
         'PROVIDER_ACCEPTANCE_READBACK_UNCONFIRMED')

def cleanup_provider(api,state):
    if 'endpointId' not in state:
        need(state.get('revision')==CREATE_REVISION and
             isinstance(state.get('githubRunId'),str) and
             re.fullmatch(r'[0-9]{4,20}',state['githubRunId']) is not None and
             state.get('name')=='WORLDIFACT-GENERAL3D-'+state['githubRunId'] and
             isinstance(state.get('image'),str) and IMAGE.fullmatch(state['image']) is not None and
             isinstance(state.get('jobId'),str) and UUID.fullmatch(state['jobId']) is not None and
             isinstance(state.get('scope'),str) and SHA.fullmatch(state['scope']) is not None,
             'CLEANUP_CREATE_INTENT_INVALID')
        inventory=rows(api.request(CONTROL,'GET','/v2/serverless'),'endpoints')
        matched=[endpoint for endpoint in inventory if isinstance(endpoint,dict) and
                 endpoint.get('name')==state['name'] and endpoint.get('image')==state['image']]
        need(len(matched)<=1,'CLEANUP_CREATE_IDENTITY_AMBIGUOUS')
        if not matched:return {'deleted':True,'alreadyAbsent':True,'identityLookup':True}
        state={**state,'endpointId':matched[0].get('id')}
    need(state.get('name','').startswith('WORLDIFACT-GENERAL3D-') and
         isinstance(state.get('endpointId'),str) and
         re.fullmatch(r'[A-Za-z0-9_-]{5,100}',state.get('endpointId','')) is not None,
         'CLEANUP_IDENTITY_INVALID')
    deadline=time.monotonic()+120
    path='/v2/serverless/'+state['endpointId']
    current=api.request(CONTROL,'GET',path)
    if current is None:return {'deleted':True,'alreadyAbsent':True}
    need(current.get('name')==state['name'] and current.get('image')==state['image'],
         'CLEANUP_OWNER_IDENTITY_MISMATCH')
    api.request(CONTROL,'DELETE',path)
    for _ in range(12):
        if time.monotonic()>=deadline:break
        if api.request(CONTROL,'GET',path) is None:return {'deleted':True}
        time.sleep(5)
    return {'deleted':False,'reason':'DELETE_NOT_YET_CONFIRMED'}

def admit_prepared_job(store,identity,env,rate):
    # The immutable source intent is known from the already verified ingest.
    # Reserve the entire run ceiling BEFORE any new R2 reads or writes.
    started=int(time.time()*1000)
    intent=admission_intent(identity['scope'],identity['jobId'])
    need(identity['image']==intent['image'],'OWNER_REVIEWED_IMAGE_MISMATCH')
    request,receipt,authority=operator_budget.reserve(intent,
        admission_fingerprint(identity['scope'],identity['jobId']),started+3600000,env)
    with stage_existing_source(store,identity['scope'],identity['jobId'],
            budget_authority=authority,timestamp_ms=started) as source:
        job=dict(source.job)
        job['budget']={'maxGpuMicroUsd':6000000,
             'rateMicroUsdPerSecond':rate['rateMicroUsdPerSecond'],
             'executionSeconds':1800,'coldStartAllowanceSeconds':600,
             'idleSeconds':5,'expiresAt':started+3600000}
        job=validate_job(job)
        operator_budget.validate_receipt(receipt,request,env)
        commit_staged_source(store,source,job,
            budget_authority={**authority,'runtimeFingerprint':fingerprint(job)})
    operator_budget.validate_receipt(receipt,request,env)
    return job,f"jobs/{identity['scope']}/{identity['jobId']}/",request,receipt

def main():
    import argparse
    cli=argparse.ArgumentParser()
    modes=cli.add_mutually_exclusive_group()
    modes.add_argument('--cleanup',action='store_true')
    modes.add_argument('--reconcile-cleanup',action='store_true')
    args=cli.parse_args()
    env=os.environ
    if args.reconcile_cleanup:
        identity=ident(env,cleanup_mode=True)
        intent=admission_intent(identity['scope'],identity['jobId'])
        need(identity['image']==intent['image'],'OWNER_REVIEWED_IMAGE_MISMATCH')
        api=Provider(env.get('RUNPOD_API_KEY',''))
        result={'jobId':identity['jobId'],'githubRunId':identity['githubRunId'],
                'cleanup':cleanup_provider(api,create_intent(identity))}
        path=Path('general3d-gpu-cleanup.json')
        with path.open('x') as output:
            os.chmod(path,0o600);json.dump(result,output);output.flush();os.fsync(output.fileno())
        print(json.dumps(result))
        if result['cleanup'].get('deleted') is not True:raise SystemExit(2)
        return
    if args.cleanup:
        if not LOCAL.is_file():
            print(json.dumps({'status':'NO_LOCAL_PROVIDER_RESOURCE_RECORD'}));return
        state=json.loads(LOCAL.read_text())
        api=Provider(env.get('RUNPOD_API_KEY',''))
        cleanup=cleanup_provider(api,state)
        print(json.dumps({'cleanup':cleanup}))
        if cleanup.get('deleted') is not True:raise SystemExit(2)
        return
    ident_data=ident(env)
    api=Provider(env.get('RUNPOD_API_KEY',''))
    rate,volume_count,endpoints=inventory_and_price(api)
    modeled=(1800+600+5)*rate['rateMicroUsdPerSecond']
    need(modeled<=6000000,'H100_QUOTE_EXCEEDS_6USD')
    plan=endpoint_plan(ident_data,env,rate)
    need(not any(ep.get('name')==plan['name'] for ep in endpoints),'EXISTING_OWNER_GPU_ENDPOINT')
    store=S3Store.from_env()
    job,p,budget_request,budget_receipt=admit_prepared_job(store,ident_data,env,rate)
    fingerprint_value=fingerprint(job)
    need(store.create_json(p+'operator-run-claim.json',
        {'jobId':job['jobId'],'scope':job['scope'],'githubRunId':ident_data['githubRunId'],
         'fingerprint':fingerprint_value,'image':ident_data['image'],
         'admissionFingerprint':budget_request['terms']['fingerprint'],
         'operatorRunId':operator_budget.RUN_ID,'operatorReservationCents':2000,
         'ceilingMicroUsd':6000000}),'GENERIC_JOB_ALREADY_CLAIMED')
    receipt={'jobId':job['jobId'],'status':'REQUIRES_RECONCILIATION',
             'fingerprint':fingerprint_value,'resultSha256':None,
             'providerTimingMs':{'delayTime':None,'executionTime':None},
             'gpu':rate,'existingNetworkVolumesUntouched':volume_count,
             'maxModeledUsd':6,'actualProviderInvoiceUsd':None,
             'operatorRunId':operator_budget.RUN_ID,'operatorReservationCents':2000,
             'fundingMode':'operator-funded','pointDebit':0,'pointHold':0,
             'automaticPaidRetry':False,'startTime':int(time.time())}
    created=None;create_started=False;stage='CREATE';deadline=time.monotonic()+2400
    try:
        operator_budget.validate_receipt(budget_receipt,budget_request,env)
        intent=create_intent(ident_data,fingerprint_value)
        save_local(intent)
        create_started=True
        created=api.request(CONTROL,'POST','/v2/serverless',plan)
        endpoint_id=valid_created(created,plan)
        state={'endpointId':endpoint_id,'name':plan['name'],'image':plan['image'],
               'githubRunId':ident_data['githubRunId'],'jobId':job['jobId'],
               'scope':job['scope'],'fingerprint':fingerprint_value}
        save_created(intent,state)
        require_readback=api.request(CONTROL,'GET','/v2/serverless/'+endpoint_id)
        valid_created(require_readback,plan)
        stage='SUBMIT'
        need(store.create_json(p+'operator-dispatch-claim.json',
             {'fingerprint':fingerprint_value,'endpointId':endpoint_id,'job':job}),
             'GENERIC_JOB_DISPATCH_ALREADY_CLAIMED')
        operator_budget.validate_receipt(budget_receipt,budget_request,env)
        validate_job(job)
        accepted=api.request(RUNTIME,'POST','/v2/'+endpoint_id+'/run',
             {'input':job,'policy':{'executionTimeout':1800000,'ttl':2400000}})
        need(isinstance(accepted,dict) and re.fullmatch(r'[A-Za-z0-9_-]{5,100}',accepted.get('id','')) is not None,
             'PROVIDER_SUBMISSION_ACK_UNKNOWN_NO_RETRY')
        receipt['providerId']=accepted['id']
        stage='SAVE_ACCEPTANCE'
        save_acceptance(store,p,state,accepted['id'])
        stage='POLL'
        terminal=None
        while time.monotonic()<deadline:
            value=api.request(RUNTIME,'GET','/v2/'+endpoint_id+'/status/'+accepted['id'])
            if isinstance(value,dict) and value.get('status') in ('COMPLETED','FAILED','CANCELLED','TIMED_OUT'):
                terminal=value;break
            time.sleep(15)
        need(terminal is not None,'PROVIDER_TERMINAL_NOT_CONFIRMED')
        receipt['providerStatus']=terminal['status']
        receipt['providerTimingMs']={field:provider_timing_ms(terminal.get(field))
                                     for field in ('delayTime','executionTime')}
        output=terminal.get('output')
        need(terminal['status']=='COMPLETED' and isinstance(output,dict)
             and output.get('state')=='REVIEW_REQUIRED' and
             output.get('fingerprint')==fingerprint_value and output.get('inferenceAttempts')==1,
             'PROVIDER_FINISHED_WITHOUT_USABLE_MODEL')
        stage='DURABLE_READBACK'
        saved=store.read(p+'result.json',262144)
        need(saved is not None and json.loads(saved)==output,'PRIVATE_R2_RESULT_NOT_DURABLE')
        receipt['resultSha256']=hashlib.sha256(saved).hexdigest()
        parts=output.get('artifacts')
        need(isinstance(parts,list) and any(x.get('key')==p+'outputs/separate/model.geometry.glb'
               for x in parts if isinstance(x,dict)) and
             any(x.get('key')==p+'outputs/separate/manifest.json'
               for x in parts if isinstance(x,dict)),
             'SEPARATE_GEOMETRY_AND_PBR_NOT_SAVED')
        receipt['status']='MODEL_SAVED_REVIEW_REQUIRED'
        receipt['artifactCount']=len(parts)
    except Exception as error:
        code=str(error)
        receipt['failure']=code if isinstance(error,(Refused,Rejected)) and SAFE.fullmatch(code) else 'UNKNOWN_PHASE_RECONCILE'
        receipt['stage']=stage
    finally:
        # A lost CREATE response is ambiguous, not permission for another POST.
        # Look up only the deterministic name of this exact GitHub run.
        confirmed_create=(isinstance(created,dict) and isinstance(created.get('id'),str) and
            re.fullmatch(r'[A-Za-z0-9_-]{5,100}',created['id']) is not None and
            created.get('name')==plan['name'] and created.get('image')==plan['image'])
        if not confirmed_create and create_started:
            created=None
            try:
                inventory=rows(api.request(CONTROL,'GET','/v2/serverless'),'endpoints')
                matched=[ep for ep in inventory if ep.get('name')==plan['name']
                         and ep.get('image')==plan['image']]
                if len(matched)==1:
                    created=matched[0]
                    receipt['ambiguousCreateRecoveredByGet']=True
                else:
                    receipt['unconfirmedProviderCreate']=True
            except Exception:
                receipt['unconfirmedProviderCreate']=True
        if created is not None:
            try:
                ident_created={'endpointId':created['id'],'name':plan['name'],'image':plan['image']}
                receipt['cleanup']=cleanup_provider(api,ident_created)
            except Exception:
                receipt['cleanup']={'deleted':False,'reason':'CLEANUP_REQUIRES_OPERATOR_REVIEW'}
        elif create_started:
            receipt['cleanup']={'deleted':False,'reason':'NO_CONFIRMED_ENDPOINT_ID'}
        else:
            receipt['cleanup']={'deleted':True,'notCreated':True}
        if receipt['cleanup'].get('deleted') is not True:
            receipt['status']='FAILED_CLEANUP_REQUIRES_OPERATOR'
        receipt['finishTime']=int(time.time())
        try:
            receipt['receiptDurable']=store.create_json(p+'operator-completion.json',receipt)
        except Exception:receipt['receiptDurable']=False
        receipt_path=Path('general3d-gpu-receipt.json')
        if not receipt_path.exists():
            receipt_path.write_text(json.dumps(receipt,sort_keys=True)+'\n')
        print(json.dumps(receipt,sort_keys=True))
    if receipt['status']!='MODEL_SAVED_REVIEW_REQUIRED' or not receipt.get('receiptDurable'):
        raise SystemExit(2)

if __name__=='__main__':main()
