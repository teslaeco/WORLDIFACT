"""Move only the accepted, idle Dragon task to a compatible available GPU pool.

No CREATE or /run POST exists here. The old operator still owns result polling;
this reconciler owns deletion after that operator has finished, even when its
strict H100 cleanup rejects the changed pool. Secrets never enter the report.
"""
import json, math, os, re, subprocess, sys, time, urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tools/runpod_worker'))
from tools.runpod_owner_v3.execute import Provider, NoRedirect, CONTROL, RUNTIME
from tools.general3d.dragon_v2_paid import JOB,SCOPE
from storage import S3Store
ENDPOINT='0sce9xowkv8x8q'
TASK='450501b6-99ad-4c79-a575-3d8541df1f3f-u1'
PARENT=39937188024
IMAGE='ghcr.io/teslaeco/worldifact-runpod3d@sha256:4e917eb00a1790d6cb960f67d77c4afb4e9c0ca2d04826d0a4cdc59f778d621a'
PATH='/v2/serverless/'+ENDPOINT
PREFIX=f'jobs/native-text-pilot-v1/{SCOPE}/{JOB}/'
TERMINAL=('COMPLETED','FAILED','CANCELLED','CANCELED','TIMED_OUT')
STABLE=('id','name','image','registry','type','disk','timeout','workers','mounts','env','scaling','dataCenterIds','flashboot','args','cmd','ports')
def need(ok,code):
    if not ok: raise ValueError(code)
def owned(value):
    need(isinstance(value,dict) and value.get('id')==ENDPOINT and value.get('name')=='WORLDIFACT-NATIVE-TEXT-'+str(PARENT)
         and value.get('image')==IMAGE and value.get('type')=='QUEUE' and value.get('disk')==100
         and value.get('workers')=={'min':0,'max':1,'idleTimeout':5}
         and value.get('env',{}).get('WORLDIFACT_NATIVE_TEXT_JOB_ID')==JOB
         and value.get('env',{}).get('WORLDIFACT_NATIVE_TEXT_SCOPE')==SCOPE
         and value.get('gpu',{}).get('count')==1,'EXACT_OWNED_TEMPORARY_ENDPOINT_REQUIRED')
    return value

def choose(catalog):
    need(isinstance(catalog,dict) and isinstance(catalog.get('gpus'),list),'CATALOG_REQUIRED')
    candidates=[]
    for gpu in catalog['gpus']:
        rate=gpu.get('price',{}).get('serverless')
        if (gpu.get('memory')==24 and re.search(r'\b4090\b',str(gpu.get('name','')))
            and gpu.get('availability') in ('HIGH','MEDIUM') and type(rate) in (float,int)
            and math.isfinite(rate) and 0<rate<=1.5 and isinstance(gpu.get('pool'),str)
            and re.fullmatch(r'[A-Z0-9_]{3,30}',gpu['pool'])):
            candidates.append((rate,gpu['pool']))
    need(candidates,'COMPATIBLE_24GB_CAPACITY_UNAVAILABLE')
    rate,pool=min(candidates)
    # Verify every member of a selectable pool fits the same VRAM/rate bounds.
    members=[g for g in catalog['gpus'] if g.get('pool')==pool]
    need(all(type(g.get('memory')) in (int,float) and g['memory']>=24 and
         type(g.get('price',{}).get('serverless')) in (int,float) and 0<g['price']['serverless']<=1.5 for g in members),'POOL_COST_OR_VRAM_UNQUALIFIED')
    return pool,max(g['price']['serverless'] for g in members)

def reroute(api,store,patch):
    before=owned(api.request(CONTROL,'GET',PATH))
    need(before['gpu'].get('pools')==['ADA_80_PRO'],'ORIGINAL_POOL_REQUIRED')
    accepted=json.loads(store.read(PREFIX+'operator-provider-accepted.json',262144))
    need(accepted.get('endpointId')==ENDPOINT and accepted.get('providerId')==TASK,'ACCEPTED_TASK_REQUIRED')
    for key in ('claim.json','result.json','failure.json'):
        need(store.read(PREFIX+key,262144) is None,'WORKER_ALREADY_STARTED')
    status=api.request(RUNTIME,'GET',f'/v2/{ENDPOINT}/status/{TASK}')
    health=api.request(RUNTIME,'GET',f'/v2/{ENDPOINT}/health')
    need(status.get('status')=='IN_QUEUE' and health.get('jobs',{}).get('inProgress')==0
         and health.get('jobs',{}).get('inQueue')==1
         and all(health.get('workers',{}).get(k,0)==0 for k in ('running','initializing','ready','idle')),
         'TASK_NOT_EXCLUSIVELY_QUEUED')
    pool,rate=choose(api.request(CONTROL,'GET','/v2/catalog/gpus?include=AVAILABILITY&product=SERVERLESS&count=1'))
    gpu={**before['gpu'],'pools':[pool]}
    # Durable claim before the single PATCH; a retry never repeats the mutation.
    need(store.create_json(PREFIX+'operator-capacity-fallback.json',{'endpointId':ENDPOINT,'providerId':TASK,'pool':pool,'hourlyUsd':rate,'runId':os.environ['GITHUB_RUN_ID']}),'CAPACITY_CHANGE_ALREADY_CLAIMED')
    try: patch({'gpu':gpu})
    except Exception: pass
    after=owned(api.request(CONTROL,'GET',PATH))
    need(all(before.get(k)==after.get(k) for k in STABLE) and after.get('gpu')==gpu,'CAPACITY_PATCH_READBACK_UNCONFIRMED')
    return {'endpointId':ENDPOINT,'providerJobId':TASK,'pool':pool,'hourlyUsd':rate,'newProviderJobs':0}

def parent_done():
    raw=subprocess.check_output(['gh','api',f'repos/teslaeco/WORLDIFACT/actions/runs/{PARENT}'],stderr=subprocess.DEVNULL)
    value=json.loads(raw)
    need(value.get('head_sha')=='bfaca41e69344811cd0f1ee2fe9c747d469d0844','PARENT_IDENTITY_CHANGED')
    return value.get('status')=='completed'

def main():
    need(os.environ.get('GITHUB_REPOSITORY')=='teslaeco/WORLDIFACT' and os.environ.get('GITHUB_REF')=='refs/heads/main'
         and os.environ.get('GITHUB_EVENT_NAME')=='workflow_dispatch' and os.environ.get('GITHUB_RUN_ATTEMPT')=='1'
         and os.environ.get('REVIEWED_SHA')==os.environ.get('GITHUB_SHA'),'REVIEWED_MAIN_CONTEXT_REQUIRED')
    api=Provider(os.environ.get('RUNPOD_API_KEY',''));store=S3Store.from_env()
    report={'newProviderJobs':0,'endpointId':ENDPOINT}; attempted=False
    def patch(body):
        nonlocal attempted
        attempted=True
        req=urllib.request.Request(CONTROL+PATH,method='PATCH',data=json.dumps(body).encode(),headers={'Authorization':'Bearer '+api.key,'Content-Type':'application/json','Accept':'application/json'})
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as response:
            need(response.status in (200,204),'PATCH_ACK_UNCONFIRMED')
    try:
        report.update(reroute(api,store,patch));print(json.dumps(report),flush=True)
    except Exception as error:
        report['failure']=str(error) if type(error) is ValueError and re.fullmatch(r'[A-Z0-9_]+',str(error)) else 'CAPACITY_READ_OR_WRITE_UNCONFIRMED'
        print(json.dumps(report),flush=True)
    finally:
        if attempted:
            # Parent has a finite 2200s poll and its own cleanup. Wait for it;
            # never delete its endpoint while it still reads the task result.
            deadline=time.monotonic()+1900
            while time.monotonic()<deadline:
                if parent_done():break
                time.sleep(15)
            else: raise SystemExit('PARENT_NOT_FINISHED_MANUAL_CLEANUP_REQUIRED')
            live=api.request(CONTROL,'GET',PATH)
            if live is not None:
                owned(live)
                try: api.request(CONTROL,'DELETE',PATH)
                except Exception: pass
                for _ in range(12):
                    if api.request(CONTROL,'GET',PATH) is None:break
                    time.sleep(5)
                else:raise SystemExit('TARGETED_CLEANUP_UNCONFIRMED')
            report['endpointDeleted']=True
            print(json.dumps(report),flush=True)
    Path('dragon-v2-capacity-report.json').write_text(json.dumps(report)+'\n')
    if report.get('failure'):raise SystemExit(2)
if __name__=='__main__':main()
