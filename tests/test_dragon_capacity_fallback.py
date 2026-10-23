import importlib.util,unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('capacity',Path(__file__).resolve().parents[1]/'scripts/dragon-v2-capacity-fallback.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class CapacityTests(unittest.TestCase):
 def test_pool_rejects_under_memory_or_over_budget_members(self):
  base={'name':'NVIDIA RTX 4090','memory':24,'availability':'HIGH','pool':'ADA_24','price':{'serverless':1.10}}
  self.assertEqual(m.choose({'gpus':[base]}),('ADA_24',1.10))
  for other in ({**base,'memory':16},{**base,'price':{'serverless':9}}):
   with self.assertRaises(ValueError):m.choose({'gpus':[base,other]})
 def test_unavailable_gpu_cannot_be_selected(self):
  with self.assertRaises(ValueError):m.choose({'gpus':[{'name':'RTX 4090','memory':24,'availability':'NONE','pool':'ADA_24','price':{'serverless':1}}]})
 def test_owner_original_endpoint_cannot_be_mutated(self):
  with self.assertRaises(ValueError):m.owned({'id':'s461jvmhr256g3','name':'WORLDIFACT-3D-FLEX'})
 def test_started_worker_stops_before_patch(self):
  before={'id':m.ENDPOINT,'name':'WORLDIFACT-NATIVE-TEXT-'+str(m.PARENT),'image':m.IMAGE,'type':'QUEUE','disk':100,'workers':{'min':0,'max':1,'idleTimeout':5},'env':{'WORLDIFACT_NATIVE_TEXT_JOB_ID':m.JOB,'WORLDIFACT_NATIVE_TEXT_SCOPE':m.SCOPE},'gpu':{'count':1,'pools':['ADA_80_PRO']}}
  class API:
   def request(self,*args):return before
  class Store:
   def read(self,key,limit):
    if key.endswith('operator-provider-accepted.json'):return ('{"endpointId":"'+m.ENDPOINT+'","providerId":"'+m.TASK+'"}').encode()
    return b'{}'
  patches=[]
  with self.assertRaisesRegex(ValueError,'WORKER_ALREADY_STARTED'):m.reroute(API(),Store(),patches.append)
  self.assertEqual(patches,[])
if __name__=='__main__':unittest.main()
