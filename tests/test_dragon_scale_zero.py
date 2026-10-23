import copy, importlib.util, unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('scale',Path(__file__).resolve().parents[1]/'scripts/dragon-v2-scale-zero.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class Checks(unittest.TestCase):
 def fixture(self,queued=0,active=0):
  endpoint={'id':m.ENDPOINT,'name':'WORLDIFACT-3D-FLEX','image':'ghcr.io/teslaeco/worldifact-runpod3d@sha256:'+'a'*64,'env':{'PRIVATE':'unchanged'},'workers':{'min':1,'max':1,'idleTimeout':5}}
  patches=[]
  class API:
   def request(self,origin,method,path):
    self_method=method
    assert self_method=='GET'
    return {'jobs':{'inQueue':queued,'inProgress':active}} if path.endswith('/health') else copy.deepcopy(endpoint)
  def patch():patches.append(True);endpoint['workers']['min']=0
  return endpoint,API(),patch,patches
 def test_idle_only_min_changes_and_second_call_is_read_only(self):
  e,a,p,c=self.fixture();r=m.scale_zero(a,p);self.assertTrue(r['changed']);self.assertEqual(e['env'],{'PRIVATE':'unchanged'})
  self.assertFalse(m.scale_zero(a,p)['changed']);self.assertEqual(len(c),1)
 def test_active_or_queued_work_prevents_patch(self):
  for q,r in [(1,0),(0,1)]:
   e,a,p,c=self.fixture(q,r)
   with self.assertRaisesRegex(ValueError,'EXISTING_JOBS_MUST_FINISH'):m.scale_zero(a,p)
   self.assertEqual(c,[])
 def test_ack_loss_is_read_back_without_second_patch(self):
  e,a,p,c=self.fixture()
  def lost():p();raise RuntimeError('private HTTP detail')
  self.assertTrue(m.scale_zero(a,lost)['changed']);self.assertEqual(len(c),1)
 def test_identity_or_other_setting_changes_refused(self):
  e,a,p,c=self.fixture();e['name']='another endpoint'
  with self.assertRaises(ValueError):m.scale_zero(a,p)
  self.assertEqual(c,[])
  e,a,p,c=self.fixture()
  def mutate():p();e['image']='changed'
  with self.assertRaisesRegex(ValueError,'ENDPOINT_SETTINGS_CHANGED_RECONCILE'):m.scale_zero(a,mutate)
if __name__=='__main__':unittest.main()
