import copy,importlib.util,unittest
from pathlib import Path
s=importlib.util.spec_from_file_location('flex',Path(__file__).resolve().parents[1]/'scripts/runpod-flex-autoscale.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class Fake:
 def __init__(self):
  self.value={'id':m.ENDPOINT,'name':'WORLDIFACT-3D-FLEX','image':'ghcr.io/teslaeco/worldifact-runpod3d@sha256:'+'a'*64,'workers':{'min':1,'max':1,'idleTimeout':5},'env':{'PRIVATE':'preserved'},'gpu':{'pools':['AMPERE_80']}}
  self.calls=[];self.jobs={'inQueue':0,'inProgress':0};self.lost=False;self.changeImage=False;self.remainsWarm=False
 def request(self,origin,method,path,body=None):
  self.calls.append((method,path,body))
  if path==m.HEALTH:return {'jobs':dict(self.jobs),'workers':{'running':0,'idle':int(self.value['workers']['min']==1 or self.remainsWarm),'initializing':0}}
  if path=='/v2/serverless':return {'endpoints':[copy.deepcopy(self.value)],'pagination':{'hasNextPage':False}}
  if method=='PATCH':
   self.value['workers']=copy.deepcopy(body['workers'])
   if self.changeImage:self.value['image']='ghcr.io/teslaeco/worldifact-runpod3d@sha256:'+'b'*64
   if self.lost:raise m.Refused('PROVIDER_PATCH_ACK_UNCONFIRMED')
  return copy.deepcopy(self.value)
class Tests(unittest.TestCase):
 def run_repair(self,api,**kw):return m.reconcile(api,True,sleep=lambda _:None,emit=lambda _:None,observations=3,**kw)
 def test_shutdown_confirmed_and_idempotent(self):
  api=Fake();r=self.run_repair(api);self.assertEqual(r['status'],'ZERO_WORKERS_OBSERVED');self.assertEqual(api.value['env'],{'PRIVATE':'preserved'})
  self.run_repair(api);self.assertEqual(len([c for c in api.calls if c[0]=='PATCH']),1)
 def test_active_or_queued_jobs_preserved(self):
  for key in ('inQueue','inProgress'):
   api=Fake();api.jobs[key]=1
   with self.assertRaisesRegex(m.Refused,'ACTIVE_OR_QUEUED'):self.run_repair(api)
   self.assertFalse(any(c[0]=='PATCH' for c in api.calls))
 def test_lost_ack_readback_never_repeats_patch(self):
  api=Fake();api.lost=True;self.assertEqual(self.run_repair(api)['status'],'ZERO_WORKERS_OBSERVED');self.assertEqual(len([c for c in api.calls if c[0]=='PATCH']),1)
 def test_saved_config_does_not_prove_idle_worker_stopped(self):
  api=Fake();api.remainsWarm=True;self.assertEqual(self.run_repair(api)['status'],'CONFIGURED_WORKER_SHUTDOWN_NOT_YET_OBSERVED')
 def test_identity_and_unrelated_changes_fail_closed(self):
  api=Fake();api.value['id']='other'
  with self.assertRaises(m.Refused):self.run_repair(api)
  api=Fake();api.changeImage=True
  with self.assertRaisesRegex(m.Refused,'OTHER_ENDPOINT_SETTINGS_CHANGED'):self.run_repair(api)
 def test_no_inference_or_endpoint_delete_capability(self):
  api=m.API('inert-test-credential')
  for method,path in [('POST','/v2/'+m.ENDPOINT+'/run'),('DELETE',m.DETAIL),('PATCH','/v2/serverless/another')]:
   with self.assertRaisesRegex(m.Refused,'OPERATION_NOT_ALLOWED'):api.request(m.CONTROL,method,path)
 def test_lifecycle_readback_excludes_environment_and_job_contents(self):
  class ReadAPI:
   def __init__(self):self.worker_ids=set()
   def request(self,origin,method,path,body=None):
    assert method=='GET' or (method=='POST' and path=='/graphql')
    if path==m.WORKERS:return {'workers':[{'id':'worker123','status':'IDLE','gpuCount':1,'env':{'TOKEN':'never-print-me'}}],'summary':{'total':1}}
    if path.startswith('/v2/pods/'):return {'id':'worker123','status':'EXITED','cost':0,'runtime':None,'env':{'TOKEN':'never-print-me'}}
    return {'records':[],'unexpectedSecret':'never-print-me'}
  import json
  result=m.lifecycle_evidence(ReadAPI());self.assertNotIn('never-print-me',json.dumps(result));self.assertEqual(result['workers'][0]['podLifecycle']['status'],'EXITED')
 def test_stopped_records_prove_release_only_with_zero_cost_and_no_runtime(self):
  evidence={'summary':{'total':1},'workers':[{'id':'worker123','status':'THROTTLED','podLifecycle':{'id':'worker123','status':'EXITED','costUsdPerHour':0,'runtimePresent':False}}]}
  self.assertTrue(m.compute_released(evidence))
  for field,value in [('status','RUNNING'),('costUsdPerHour',0.01),('runtimePresent',True),('id','another')]:
   modified=copy.deepcopy(evidence);modified['workers'][0]['podLifecycle'][field]=value
   self.assertFalse(m.compute_released(modified))
  self.assertFalse(m.compute_released({}))
  self.assertFalse(m.compute_released({'workers':[],'summary':{'total':1}}))
 def test_account_spend_disambiguates_a_retained_stopped_pod_rate(self):
  e={'summary':{'total':1},'accountCurrentSpendUsdPerHour':0,'workers':[{'id':'worker123','podLifecycle':{'id':'worker123','status':'EXITED','costUsdPerHour':1.79,'runtimePresent':False}}]}
  self.assertTrue(m.compute_released(e))
  e['accountCurrentSpendUsdPerHour']=1.79;self.assertFalse(m.compute_released(e))
 def test_graphql_mutations_cannot_use_read_permission(self):
  api=m.API('inert-test-credential')
  with self.assertRaisesRegex(m.Refused,'OPERATION_NOT_ALLOWED'):api.request(m.CONTROL,'POST','/graphql',{'query':'mutation { terminatePod }'})
if __name__=='__main__':unittest.main()
