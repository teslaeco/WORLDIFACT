"""Observe/restore scale-to-zero for the owner's existing FLEX endpoint only.

No job submission, worker deletion, or endpoint recreation. The provider starts
workers from the queue and releases them after idle timeout when minimum is zero.
The previous REST v1 attempt did not confirm a change; use current control v2,
only with a sole-endpoint inventory, and verify every non-scaling setting.
"""
import json, math, os, re, time, urllib.error, urllib.request
from pathlib import Path
ENDPOINT='s461jvmhr256g3'
CONTROL='https://api.runpod.io'
RUNTIME='https://api.runpod.ai'
DETAIL='/v2/serverless/'+ENDPOINT
HEALTH='/v2/'+ENDPOINT+'/health'
WORKERS=DETAIL+'/workers'
BILLING='/v2/billing/serverless?serverlessId='+ENDPOINT+'&bucketSize=hour&lastN=2'
ACCOUNT_QUERY='query WorldifactIdleSpendRead { myself { currentSpendPerHr } }'
STABLE=('id','name','image','registry','type','gpu','disk','timeout','flashboot','mounts','env','scaling','modelReferences','templateId','args','cmd','ports','dataCenterIds')
class Refused(ValueError):pass
def need(value,code):
    if not value:raise Refused(code)
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise Refused('REDIRECT_REFUSED')
class API:
    def __init__(self,key):
        need(isinstance(key,str) and len(key)>=12 and not re.search(r'\s',key),'PROVIDER_CREDENTIAL_MISSING')
        self.key=key;self.worker_ids=set();self.opener=urllib.request.build_opener(NoRedirect())
    def request(self,origin,method,path,body=None):
        need((origin==CONTROL and method=='GET' and path in (DETAIL,'/v2/serverless',WORKERS,BILLING))
             or (origin==CONTROL and method=='GET' and path.startswith('/v2/pods/') and path[9:] in self.worker_ids)
             or (origin==RUNTIME and method=='GET' and path==HEALTH)
             or (origin==CONTROL and method=='POST' and path=='/graphql' and body=={'query':ACCOUNT_QUERY})
             or (origin==CONTROL and method=='PATCH' and path==DETAIL and type(body) is dict and set(body)=={'workers'}),'OPERATION_NOT_ALLOWED')
        need((method in ('PATCH','POST'))==(body is not None),'INVALID_BODY')
        req=urllib.request.Request(origin+path,method=method,data=None if body is None else json.dumps(body).encode(),
            headers={'Authorization':'Bearer '+self.key,'Accept':'application/json','Content-Type':'application/json'})
        try:
            with self.opener.open(req,timeout=20) as response:
                if response.status==204:return None
                raw=response.read(500001);need(len(raw)<=500000,'RESPONSE_TOO_LARGE')
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            if method=='GET' and e.code==404:return None
            raise Refused('PROVIDER_'+method+'_HTTP_'+str(e.code)) from None
        except Refused:raise
        except Exception:raise Refused('PROVIDER_READ_UNCONFIRMED' if method!='PATCH' else 'PROVIDER_PATCH_ACK_UNCONFIRMED') from None

def owned(value):
    need(isinstance(value,dict) and value.get('id')==ENDPOINT and value.get('name')=='WORLDIFACT-3D-FLEX','EXACT_ENDPOINT_REQUIRED')
    need(isinstance(value.get('image'),str) and re.fullmatch(r'ghcr\.io/teslaeco/worldifact-runpod3d@sha256:[0-9a-f]{64}',value['image']),'OWNED_IMAGE_REQUIRED')
    w=value.get('workers',{})
    need(type(w.get('min')) is int and 0<=w['min']<=1 and type(w.get('max')) is int and 1<=w['max']<=10
         and type(w.get('idleTimeout')) is int and 0<=w['idleTimeout']<=3600,'WORKER_LIMITS_UNRECOGNIZED')
    return value

def counters(health):
    need(isinstance(health,dict) and isinstance(health.get('jobs'),dict) and isinstance(health.get('workers'),dict),'HEALTH_UNVERIFIED')
    jobs={k:health['jobs'].get(k) for k in ('inQueue','inProgress')}
    workers={k:health['workers'].get(k,0) for k in ('running','idle','ready','initializing','throttled','unhealthy')}
    need(all(type(v) is int and v>=0 for v in [*jobs.values(),*workers.values()]) and 'running' in health['workers'],'HEALTH_COUNTS_UNVERIFIED')
    return {'jobs':jobs,'workers':workers}

def reconcile(api,repair=False,*,sleep=time.sleep,emit=lambda value:print(json.dumps(value),flush=True),observations=19):
    before=owned(api.request(CONTROL,'GET',DETAIL));state=counters(api.request(RUNTIME,'GET',HEALTH))
    report={'endpointId':ENDPOINT,'configurationBefore':before['workers'],'before':state,'paidSubmissions':0,'endpointDeleted':False,'patchAttempted':False}
    emit({'phase':'OBSERVATION',**report})
    if not repair:return report
    expected={**before['workers'],'min':0,'idleTimeout':5}
    if before['workers']!=expected:
        inventory=api.request(CONTROL,'GET','/v2/serverless')
        # v2 PATCH may rename its attached template. Restrict to the account's
        # sole endpoint, avoiding shared-template effects on other endpoints.
        need(isinstance(inventory,dict) and inventory.get('pagination',{}).get('hasNextPage') is False
             and isinstance(inventory.get('endpoints'),list) and len(inventory['endpoints'])==1
             and inventory['endpoints'][0].get('id')==ENDPOINT,'SOLE_ENDPOINT_INVENTORY_REQUIRED')
        need(state['jobs']=={'inQueue':0,'inProgress':0},'ACTIVE_OR_QUEUED_WORK_PRESERVED')
        report['patchAttempted']=True
        try:api.request(CONTROL,'PATCH',DETAIL,{'workers':expected})
        except Refused as e:report['patchAcknowledgement']=str(e)
        after=owned(api.request(CONTROL,'GET',DETAIL))
        need(all(before.get(k)==after.get(k) for k in STABLE),'OTHER_ENDPOINT_SETTINGS_CHANGED')
        need(after.get('workers')==expected,'SCALE_ZERO_CONFIGURATION_UNCONFIRMED')
    else:after=before
    report['configurationAfter']=after['workers'];report['scaleToZeroConfigured']=True
    emit({'phase':'CONFIGURATION_VERIFIED',**report})
    zeros=0
    for attempt in range(observations):
        state=counters(api.request(RUNTIME,'GET',HEALTH));report['after']=state
        emit({'phase':'WORKER_OBSERVATION','sample':attempt,**state})
        if state['jobs']!={'inQueue':0,'inProgress':0}:
            report['status']='CONFIGURED_NEW_WORK_ACTIVE';return report
        zeros=zeros+1 if all(v==0 for v in state['workers'].values()) else 0
        if zeros>=2:
            live=owned(api.request(CONTROL,'GET',DETAIL))
            need(live.get('workers')==expected,'SCALE_CONFIGURATION_DRIFTED')
            report['status']='ZERO_WORKERS_OBSERVED';return report
        if attempt+1<observations:sleep(10)
    report['status']='CONFIGURED_WORKER_SHUTDOWN_NOT_YET_OBSERVED';return report

def lifecycle_evidence(api):
    report={}
    try:
        value=api.request(CONTROL,'GET',WORKERS)
        need(isinstance(value,dict) and isinstance(value.get('workers'),list) and len(value['workers'])<=10,'WORKER_LIST_UNVERIFIED')
        report['workers']=[]
        for row in value['workers']:
            need(isinstance(row,dict) and isinstance(row.get('id'),str) and re.fullmatch(r'[A-Za-z0-9_-]{5,100}',row['id']),'WORKER_ID_UNVERIFIED')
            item={k:row.get(k) for k in ('id','status','isStale','version','gpuCount','uptimeSeconds','startedAt')}
            api.worker_ids.add(row['id'])
            try:
                pod=api.request(CONTROL,'GET','/v2/pods/'+row['id'])
                item['podLifecycle']=None if pod is None else {'id':pod.get('id'),'status':pod.get('status'),
                    'costUsdPerHour':pod.get('cost'),'runtimePresent':pod.get('runtime') is not None}
            except Refused as e:item['podReadReason']=str(e)
            report['workers'].append(item)
        report['endpointVersion']=value.get('endpointVersion')
        report['summary']={k:value.get('summary',{}).get(k) for k in ('running','idle','initializing','throttled','unhealthy','total')}
    except Refused as e:report['workersReadReason']=str(e)
    try:
        value=api.request(CONTROL,'GET',BILLING)
        need(isinstance(value,dict) and isinstance(value.get('records'),list) and len(value['records'])<=3,'BILLING_RESPONSE_UNVERIFIED')
        need(all(row.get('serverlessId')==ENDPOINT for row in value['records']),'BILLING_ENDPOINT_MISMATCH')
        report['billingHours']=[{k:row.get(k) for k in ('startTime','endTime','gpuAmount','cpuAmount','diskAmount','feeAmount','totalAmount')} for row in value['records']]
        report['billingInterpretation']='Current hourly aggregates can lag; an unchanged value alone is not proof that billing has stopped.'
    except Refused as e:report['billingReadReason']=str(e)
    try:
        value=api.request(CONTROL,'POST','/graphql',{'query':ACCOUNT_QUERY})
        rate=value.get('data',{}).get('myself',{}).get('currentSpendPerHr') if isinstance(value,dict) else None
        need(isinstance(value,dict) and not value.get('errors') and type(rate) in (int,float) and math.isfinite(rate) and 0<=rate<=100000,'CURRENT_ACCOUNT_SPEND_UNVERIFIED')
        report['accountCurrentSpendUsdPerHour']=rate
    except Refused as e:report['accountSpendReadReason']=str(e)
    return report

def compute_released(evidence):
    # Runpod retains stopped serverless worker records. Runtime /health can
    # still say idle/ready, and /workers can call an EXITED pod THROTTLED.
    # Require stopped lifecycle plus zero direct cost or zero account spend.
    # Some stopped pods retain their historical configured hourly rate.
    workers=evidence.get('workers')
    if not isinstance(workers,list) or evidence.get('summary',{}).get('total')!=len(workers):return False
    for worker in workers:
        pod=worker.get('podLifecycle')
        if not (isinstance(pod,dict) and pod.get('id')==worker.get('id') and pod.get('status') in ('EXITED','TERMINATED')
                and ((type(pod.get('costUsdPerHour')) in (int,float) and pod['costUsdPerHour']==0)
                     or (type(evidence.get('accountCurrentSpendUsdPerHour')) in (int,float) and evidence['accountCurrentSpendUsdPerHour']==0))
                and pod.get('runtimePresent') is False):return False
    return True

def main():
    need(os.environ.get('GITHUB_REPOSITORY')=='teslaeco/WORLDIFACT' and os.environ.get('GITHUB_REF')=='refs/heads/main'
         and os.environ.get('GITHUB_EVENT_NAME')=='workflow_dispatch' and os.environ.get('GITHUB_RUN_ATTEMPT')=='1'
         and os.environ.get('REVIEWED_SHA')==os.environ.get('GITHUB_SHA'),'REVIEWED_MAIN_CONTEXT_REQUIRED')
    mode=os.environ.get('FLEX_MODE');need(mode in ('observe','repair'),'MODE_REQUIRED')
    try:
        api=API(os.environ.get('RUNPOD_API_KEY',''))
        report=reconcile(api,mode=='repair')
        report['lifecycleEvidence']=lifecycle_evidence(api)
        live=owned(api.request(CONTROL,'GET',DETAIL))
        report['configurationFinal']=live['workers']
        report['scaleToZeroConfigured']=live['workers']['min']==0 and live['workers']['idleTimeout']==5
        report['computeReleased']=compute_released(report['lifecycleEvidence'])
        if report['scaleToZeroConfigured'] and report['computeReleased']:
            report['status']='COMPUTE_RELEASE_CONFIRMED'
        elif report.get('status')=='ZERO_WORKERS_OBSERVED':
            report['status']='CONFIGURED_WORKER_SHUTDOWN_NOT_YET_OBSERVED'
    except Exception as e:
        report={'status':'UNCONFIRMED','reason':str(e) if isinstance(e,Refused) else 'UNEXPECTED_READ_OR_RECONCILIATION_FAILURE','paidSubmissions':0}
    Path('flex-autoscale-report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report),flush=True)
    if report.get('status') in ('UNCONFIRMED','CONFIGURED_WORKER_SHUTDOWN_NOT_YET_OBSERVED'):raise SystemExit(2)
if __name__=='__main__':main()
