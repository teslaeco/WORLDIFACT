"""Return only the owner's idle fixed endpoint to scale-to-zero before dispatch.

Runpod's official CLI uses REST v1 for worker updates because v2 also renames a
shared template: runpod/runpodctl@afbda964a842fb6bfa5ad394dc900949e08bc414,
internal/api/endpoints.go UpdateEndpoint. No existing job is canceled.
"""
import json, os, sys, urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tools/runpod_worker'))
from tools.runpod_owner_v3.execute import Provider, NoRedirect, CONTROL, RUNTIME
ENDPOINT='s461jvmhr256g3'
STABLE=('id','name','image','registry','type','gpu','disk','timeout','flashboot','mounts','env','scaling','modelReferences','templateId')
def require(ok,reason):
    if not ok: raise ValueError(reason)
def scale_zero(api, patch):
    path='/v2/serverless/'+ENDPOINT
    before=api.request(CONTROL,'GET',path)
    require(isinstance(before,dict) and before.get('id')==ENDPOINT and before.get('name')=='WORLDIFACT-3D-FLEX', 'FIXED_ENDPOINT_IDENTITY_REQUIRED')
    require(str(before.get('image','')).startswith('ghcr.io/teslaeco/worldifact-runpod3d@sha256:'), 'OWNED_RUNTIME_REQUIRED')
    limits=before.get('workers',{})
    require(limits.get('max')==1 and limits.get('idleTimeout')==5 and limits.get('min') in (0,1), 'EXISTING_LIMITS_CHANGED')
    if limits['min']==0: return {'endpointId':ENDPOINT,'minimumWorkers':0,'changed':False,'providerJobSubmitted':False}
    health=api.request(RUNTIME,'GET','/v2/'+ENDPOINT+'/health')
    require(isinstance(health,dict) and health.get('jobs',{}).get('inQueue')==0 and health.get('jobs',{}).get('inProgress')==0, 'EXISTING_JOBS_MUST_FINISH')
    try: patch()
    except Exception: pass # One PATCH only; uncertain acknowledgement is GET-reconciled.
    after=api.request(CONTROL,'GET',path)
    require(isinstance(after,dict) and all(after.get(k)==before.get(k) for k in STABLE), 'ENDPOINT_SETTINGS_CHANGED_RECONCILE')
    require(after.get('workers')=={**limits,'min':0}, 'SCALE_ZERO_READBACK_UNCONFIRMED')
    return {'endpointId':ENDPOINT,'minimumWorkersBefore':1,'minimumWorkers':0,'maximumWorkers':1,'changed':True,'providerJobSubmitted':False}
def main():
    require(os.environ.get('GITHUB_REPOSITORY')=='teslaeco/WORLDIFACT' and os.environ.get('GITHUB_REF')=='refs/heads/main'
      and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('GITHUB_RUN_ATTEMPT')=='1','TRUSTED_CONTEXT_REQUIRED')
    key=os.environ.get('RUNPOD_API_KEY',''); api=Provider(key)
    def patch():
        request=urllib.request.Request('https://rest.runpod.io/v1/endpoints/'+ENDPOINT,method='PATCH',data=b'{"workersMin":0}',
            headers={'Authorization':'Bearer '+key,'Content-Type':'application/json','Accept':'application/json'})
        with urllib.request.build_opener(NoRedirect()).open(request,timeout=20) as response:
            require(response.status in (200,204),'SCALE_ZERO_ACK_UNCONFIRMED')
    result=scale_zero(api,patch)
    Path('dragon-v2-autoscale.json').write_text(json.dumps(result)+'\n');print(json.dumps(result))
if __name__=='__main__':
    try:main()
    except Exception as e:
        reason=str(e) if type(e) is ValueError and str(e) in ('FIXED_ENDPOINT_IDENTITY_REQUIRED','OWNED_RUNTIME_REQUIRED','EXISTING_LIMITS_CHANGED','EXISTING_JOBS_MUST_FINISH','ENDPOINT_SETTINGS_CHANGED_RECONCILE','SCALE_ZERO_READBACK_UNCONFIRMED','TRUSTED_CONTEXT_REQUIRED') else 'SCALE_ZERO_UNCONFIRMED'
        print(json.dumps({'status':'STOPPED','reason':reason,'noGeneration':True}));raise SystemExit(2) from None
