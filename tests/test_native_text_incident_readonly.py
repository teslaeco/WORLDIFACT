import subprocess,sys,unittest
from tools.general3d.native_text_incident_readonly import (
 summarize,head_present,provider_output_evidence,JOB,RUN,SCOPE,PREFIX,IMAGE,TARGET,EvidenceRefused)
from tools.runpod_owner_v3.execute import CONTROL
class Missing(Exception):
 def __init__(self):self.response={'ResponseMetadata':{'HTTPStatusCode':404},'Error':{'Code':'404'}}
class FakeR2:
 bucket='worldifact-artifacts'
 def __init__(self,available=()):
  self.client=self;self.available=set(available);self.calls=[]
 def read(self,key,maximum):
  self.calls.append('GET '+key)
  return None
 def head_object(self,**kwargs):
  self.calls.append(kwargs['Key'])
  if kwargs['Key'] not in self.available:raise Missing()
  return {'ContentLength':100,'Metadata':{'sha256':'a'*64}}
class Provider:
 def __init__(self,present=False,image=IMAGE,pods=False):
  self.calls=[];self.present=present;self.image=image;self.pods=pods
 def request(self,origin,method,path,body=None):
  self.calls.append((method,path))
  assert origin==CONTROL and method=='GET' and body is None
  pages={'pagination':{'hasNextPage':False}}
  if path=='/v2/serverless':
   old={'name':'WORLDIFACT-3D-FLEX','workers':{'min':0}}
   target={'name':TARGET,'image':self.image,'workers':{'min':0}}
   return {**pages,'endpoints':[old]+([target] if self.present else [])}
  if path=='/v2/pods':return {**pages,'pods':[{'status':'RUNNING'}] if self.pods else []}
  if path=='/v2/network-volumes':return {**pages,'networkVolumes':[]}
  raise AssertionError('unexpected')
class Readonly(unittest.TestCase):
 def test_exact_no_orphan_and_metadata_only_without_provider_writes(self):
  api=Provider();r2=FakeR2([PREFIX+'operator-completion.json',PREFIX+'operator-create-intent.json'])
  r=summarize(api,r2)
  self.assertTrue(r['targetEndpointAbsent']);self.assertEqual(r['accountRunningPodsCount'],0)
  self.assertEqual(r['accountEndpointCount'],1)
  self.assertTrue(r['privateR2KnownObjectMetadata']['operator-create-intent.json']['present'])
  self.assertFalse(r['privateR2KnownObjectMetadata']['result.json']['present'])
  self.assertTrue(all(method=='GET' for method,path in api.calls))
  self.assertEqual(r['runpodSubmissions'],0);self.assertEqual(r['runpodDeletes'],0)
 def test_orphaned_endpoint_detected_and_no_mutation(self):
  api=Provider(present=True);r=summarize(api,FakeR2())
  self.assertFalse(r['targetEndpointAbsent'])
  self.assertTrue(all(method=='GET' for method,path in api.calls))
 def test_wrong_target_image_refused_before_any_r2(self):
  r2=FakeR2()
  with self.assertRaisesRegex(EvidenceRefused,'IMAGE_UNEXPECTED'):
   summarize(Provider(present=True,image='not-owned'),r2)
  self.assertEqual(r2.calls,[])
 def test_cleanup_module_imports_without_optional_numpy_or_trimesh(self):
  result=subprocess.run([sys.executable,'-S','-c',
    'import tools.general3d.native_text_h100_once as x; print(x.CONFIRM)'],
    capture_output=True,text=True,timeout=15)
  self.assertEqual(result.returncode,0,result.stderr[-800:])
  self.assertIn('ONE-NATIVE-TEXT-H100-MAX-6USD',result.stdout)
 def test_original_provider_output_is_strictly_sanitized_and_read_only(self):
  import json
  class OneStore(FakeR2):
   def read(self,key,maximum):
    self.calls.append('GET '+key)
    assert key==PREFIX+'operator-dispatch-claim.json'
    return json.dumps({'job':{'jobId':JOB,'scope':SCOPE},'endpointId':'tempEndpointABCDE'}).encode()
  class OneProvider(Provider):
   def request(self,origin,method,path,body=None):
    if origin=='https://api.runpod.ai':
     self.calls.append((method,path))
     self.extra='Bearer PRIVATE-SECRET-SHOULD-NEVER-APPEAR'
     return {'status':'COMPLETED','output':{'state':'RECONCILIATION_REQUIRED',
       'reason':'NATIVE_TEXT_UNKNOWN_NO_PAID_RETRY','private':self.extra}}
    return super().request(origin,method,path,body)
  s=OneStore();p=OneProvider()
  evidence=provider_output_evidence(p,s)
  self.assertEqual(evidence['workerReason'],'NATIVE_TEXT_UNKNOWN_NO_PAID_RETRY')
  self.assertTrue(all(method=='GET' for method,path in p.calls))
  self.assertNotIn('PRIVATE-SECRET',json.dumps(evidence))
if __name__=='__main__':unittest.main()
