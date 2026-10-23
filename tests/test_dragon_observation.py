import importlib.util,json,unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('observation',Path(__file__).resolve().parents[1]/'scripts/dragon-v2-preflight-readonly.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class Checks(unittest.TestCase):
 def test_write_operations_never_reach_provider(self):
  class API:
   def request(self,*args):raise AssertionError('must never run')
  for method in ('POST','PATCH','DELETE'):
   with self.assertRaises(ValueError):m.ReadOnly(API()).request(m.CONTROL,method,'/v2/serverless')
 def test_live_projection_excludes_provider_messages_and_secrets(self):
  class API:
   def request(self,origin,method,path,body=None):
    assert method=='GET'
    if '/status/' in path:return {'status':'IN_QUEUE','error':'PRIVATE_SECRET','output':{'password':'PRIVATE_SECRET'}}
    if path.endswith('/health'):return {'workers':{'initializing':1,'message':'PRIVATE_SECRET'},'jobs':{}}
    if '/catalog/' in path:return {'gpus':[]}
    key='endpoints' if path.endswith('/serverless') else 'pods' if path.endswith('/pods') else 'networkVolumes'
    return {key:[],'pagination':{'hasNextPage':False}}
  class Store:
   def read(self,key,limit):
    if key.endswith('operator-provider-accepted.json'):return json.dumps({'endpointId':'endpoint123','providerId':'job12345','fingerprint':'f'*64}).encode()
    if key.endswith('/CLAIMED.json'):return json.dumps({'phase':'CLAIMED','fingerprint':'f'*64}).encode()
    return None
  report=m.diagnose(m.ReadOnly(API()),Store())
  self.assertEqual(report['provider']['status'],'IN_QUEUE');self.assertEqual(report['lastDurableWorkerPhase'],'CLAIMED')
  self.assertNotIn('PRIVATE_SECRET',json.dumps(report));self.assertEqual(report['providerWrites'],0)
if __name__=='__main__':unittest.main()
