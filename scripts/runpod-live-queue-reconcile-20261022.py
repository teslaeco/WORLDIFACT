"""Read-only live Runpod serverless account state, no provider POST/DELETE.
Designed to reconcile the user's screenshot (queued native-text endpoint) and
previously successful cleanup for exact job run 39767834512.
"""
from __future__ import annotations
import json,os,sys,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'tools/runpod_worker'))
from tools.runpod_owner_v3.execute import Provider,CONTROL,RUNTIME,rows,Refused

OLD='WORLDIFACT-NATIVE-TEXT-39767834512'
KNOWN='WORLDIFACT-3D-FLEX'
def analyze(api):
 endpoints=rows(api.request(CONTROL,'GET','/v2/serverless'),'endpoints')
 pods=rows(api.request(CONTROL,'GET','/v2/pods'),'pods')
 volumes=rows(api.request(CONTROL,'GET','/v2/network-volumes'),'networkVolumes')
 ret={'revision':'worldifact-live-runpod-screenshot-reconcile-20261022-v1',
      'apiAuthenticated':True,'totalEndpoints':len(endpoints),
      'pods':len(pods),'networkVolumes':len(volumes),
      'alwaysOnEndpoints':sum(x.get('workers',{}).get('min',0)>0 for x in endpoints),
      'nativeOldEndpointPresent':False,'nativeOldEndpointHealth':'ABSENT',
      'running':None,'queued':None,'inProgress':None,
      'providerWrites':0,'paidSubmissions':0,'gpuAllocated':0}
 for item in endpoints:
  if not isinstance(item,dict):raise ValueError('INVALID_ENDPOINT_RECORD')
  if item.get('name')!=OLD:continue
  ret['nativeOldEndpointPresent']=True
  if item.get('workers',{}).get('min')!=0:ret['nativeOldEndpointHealth']='HAS_ALWAYS_ON_WORKERS'
  ep=item.get('id')
  if not isinstance(ep,str) or not re.fullmatch(r'[A-Za-z0-9_-]{5,100}',ep):
   ret['nativeOldEndpointHealth']='ENDPOINT_ID_UNCONFIRMED'
   continue
  try:
   health=api.request(RUNTIME,'GET',f'/v2/{ep}/health')
   jobs=health.get('jobs') if isinstance(health,dict) else None
   if not isinstance(jobs,dict):ret['nativeOldEndpointHealth']='HEALTH_NOT_VERIFIED';continue
   q=jobs.get('inQueue');p=jobs.get('inProgress')
   if type(q) is not int or type(p) is not int or q<0 or p<0:
    ret['nativeOldEndpointHealth']='INVALID_QUEUE_METRICS';continue
   ret.update(nativeOldEndpointHealth='LIVE',queued=q,inProgress=p)
  except Exception:ret['nativeOldEndpointHealth']='READ_UNAVAILABLE'
 return ret
if __name__=='__main__':
 assert os.getenv('GITHUB_REPOSITORY')=='teslaeco/WORLDIFACT'
 assert os.getenv('GITHUB_EVENT_NAME')=='push'
 assert os.getenv('GITHUB_REF')=='refs/heads/main'
 assert os.getenv('GITHUB_RUN_ATTEMPT')=='1'
 assert os.getenv('WORLDIFACT_RUNPOD_LIVE_RECHECK')=='READONLY-20261022-ONE'
 try:result=analyze(Provider(os.environ['RUNPOD_API_KEY']))
 except Exception:
  result={'revision':'worldifact-live-runpod-screenshot-reconcile-20261022-v1',
          'apiAuthenticated':False,'status':'UNKNOWN_NO_PROVIDER_MUTATIONS',
          'providerWrites':0,'paidSubmissions':0}
 print(json.dumps(result,sort_keys=True))
 if not result.get('apiAuthenticated'):raise SystemExit(2)
