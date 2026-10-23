import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.general3d.dragon_v2_paid import reviewed_quote,core
class API:
 def __init__(self):
  self.endpoints=[{'id':'s461jvmhr256g3','name':'WORLDIFACT-3D-FLEX','workers':{'min':1,'max':1}}]
  self.jobs={'inQueue':0,'inProgress':0};self.rate=4.79;self.calls=[]
 def request(self,origin,method,path):
  assert method=='GET';self.calls.append(path)
  if path.endswith('/health'):return {'jobs':self.jobs}
  if '/catalog/' in path:return {'gpus':[{'pool':core.POOL,'memory':80,'name':'NVIDIA H100','price':{'serverless':self.rate},'availability':'MEDIUM'}]}
  key='endpoints' if path.endswith('/serverless') else 'pods' if path.endswith('/pods') else 'networkVolumes'
  return {key:copy.deepcopy(self.endpoints) if key=='endpoints' else [],'pagination':{'hasNextPage':False}}
class Checks(unittest.TestCase):
 def test_known_idle_existing_worker_is_returned_truthfully_without_mutation(self):
  api=API();before=copy.deepcopy(api.endpoints);rate,endpoints,_=reviewed_quote(api)
  self.assertEqual(endpoints,before);self.assertEqual(api.endpoints,before);self.assertEqual(endpoints[0]['workers']['min'],1)
  self.assertLessEqual(rate['modeledGpuUsd'],6);self.assertEqual(rate['hourlyUsd'],4.79)
 def test_other_always_on_worker_or_work_or_high_price_refuses(self):
  for change in ('foreign','busy','price','max'):
   api=API()
   if change=='foreign':api.endpoints[0]['id']='other'
   if change=='busy':api.jobs['inProgress']=1
   if change=='price':api.rate=99
   if change=='max':api.endpoints[0]['workers']['max']=2
   with self.assertRaises(core.Refused):reviewed_quote(api)
if __name__=='__main__':unittest.main()
