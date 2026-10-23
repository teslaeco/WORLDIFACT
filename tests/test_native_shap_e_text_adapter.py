import hashlib,json,tempfile,time,unittest,uuid
from pathlib import Path
import numpy as np
import trimesh
from tools.runpod_worker.native_text_shap_e import (
 REVISION,MODEL,Refused,validate,fingerprint,run_once,CACHE_HASHES)

SCOPE='55055d5f79ce5573d5fb08fb0b0ca7295fe32385ba172872dc2843b51d5d7249'
def request():
 return {'revision':REVISION,'jobId':str(uuid.uuid4()),'scope':SCOPE,
  'subject':'dragon','prompt':'A full-body four-legged dragon with separate wings, horns and claws.',
  'seed':21,'expiresAt':int(time.time()*1000)+1800000}
class FakeR2:
 def __init__(self):self.data={};self.writes=[]
 def create_json(self,key,value):
  if key in self.data:return False
  self.data[key]=json.dumps(value,sort_keys=True).encode();self.writes.append(key)
  return True
 def read(self,key,limit):
  raw=self.data.get(key)
  return raw if raw and len(raw)<=limit else None
 def put_file(self,key,path,mime):
  if key in self.data:raise RuntimeError('overwrite')
  raw=Path(path).read_bytes();self.data[key]=raw;self.writes.append(key)
  return {'key':key,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'mime':mime}
class NativeTextTest(unittest.TestCase):
 def test_fake_neural_backend_checks_real_glb_and_never_regenerates_claimed_job(self):
  job=request();store=FakeR2();calls=[]
  def fake_model(input,out):
   calls.append(input['prompt'])
   mesh=trimesh.creation.icosphere(subdivisions=2,radius=.5)
   out.write_bytes(trimesh.Scene(mesh).export(file_type='glb'))
   return {'engine':MODEL,'realTextConditioning':True,'inputReferenceImages':0}
  result=run_once(job,store,infer=fake_model)
  self.assertEqual(result['state'],'GAME_EXPERIMENTAL_REVIEW_REQUIRED')
  self.assertTrue(result['realTextConditioning'])
  self.assertFalse(result['has8kTextures'])
  self.assertFalse(result['ownerGalleryRegistered'])
  self.assertFalse(result['printReady'])
  self.assertEqual(result['geometry']['triangleCount'],320)
  self.assertEqual(len(calls),1)
  repeated=run_once(job,store,infer=fake_model)
  self.assertEqual(repeated,result)
  self.assertEqual(len(calls),1)
  self.assertEqual(len(store.writes),7) # claim, 4 progress stages, GLB, final receipt
  phases=[key.split('/progress/')[1].split('.json')[0] for key in store.writes if '/progress/' in key]
  self.assertEqual(phases,['CLAIMED','GLB_EXPORTED','GLB_UPLOADED','RESULT_COMMITTED'])
  with self.assertRaisesRegex(Refused,'NATIVE_TEXT_JOB_CLAIM_CONFLICT'):
   run_once({**job,'seed':23},store,infer=fake_model)
 def test_failure_stores_safe_last_stage_and_never_resubmits(self):
  job=request();store=FakeR2()
  prefix=f"jobs/native-text-pilot-v1/{job['scope']}/{job['jobId']}/"
  calls=[]
  def raise_secret(_job,_path):
   calls.append(1)
   raise RuntimeError('Authorization Bearer private-secret-must-not-leak')
  with self.assertRaisesRegex(RuntimeError,'private-secret'):
   run_once(job,store,infer=raise_secret)
  safe=json.loads(store.data[prefix+'failure.json'])
  self.assertEqual(safe['lastDurablePhase'],'CLAIMED')
  self.assertEqual(safe['reason'],'NATIVE_TEXT_UNKNOWN_NO_PAID_RETRY')
  self.assertFalse(safe['automaticRetry'])
  self.assertNotIn('private-secret',str(safe))
  with self.assertRaisesRegex(Refused,'NATIVE_TEXT_INCOMPLETE_RECONCILE_NO_PAID_RETRY'):
   run_once(job,store,infer=raise_secret)
  self.assertEqual(len(calls),1)
 def test_first_checkpoint_write_failure_is_recoverably_recorded_without_inference(self):
  job=request();prefix=f"jobs/native-text-pilot-v1/{job['scope']}/{job['jobId']}/"
  class FailingFirstProgress(FakeR2):
   def create_json(self,key,value):
    if key==prefix+'progress/CLAIMED.json':
     raise RuntimeError('Private R2 transport error; do not log this text')
    return super().create_json(key,value)
  store=FailingFirstProgress()
  def forbid_infer(*_args):raise AssertionError('GPU inference must not begin')
  with self.assertRaisesRegex(RuntimeError,'Private R2 transport'):
   run_once(job,store,infer=forbid_infer)
  self.assertIn(prefix+'claim.json',store.data)
  self.assertNotIn(prefix+'progress/CLAIMED.json',store.data)
  receipt=json.loads(store.data[prefix+'failure.json'])
  self.assertEqual(receipt['reason'],'NATIVE_TEXT_UNKNOWN_NO_PAID_RETRY')
  self.assertEqual(receipt['lastDurablePhase'],'CLAIMED')
  self.assertFalse(receipt['automaticRetry'])
  self.assertNotIn('transport',str(receipt).lower())
  with self.assertRaisesRegex(Refused,'NATIVE_TEXT_INCOMPLETE_RECONCILE_NO_PAID_RETRY'):
   run_once(job,store,infer=forbid_infer)

 def test_unknown_ack_is_never_second_paid_infer(self):
  job=request();store=FakeR2();prefix=f"jobs/native-text-pilot-v1/{job['scope']}/{job['jobId']}/"
  store.create_json(prefix+'claim.json',{'revision':REVISION,'fingerprint':fingerprint(job),'subject':job['subject'],'engine':MODEL})
  def forbid(*args):raise AssertionError('must not retry')
  with self.assertRaisesRegex(Refused,'INCOMPLETE_RECONCILE_NO_PAID_RETRY'):
   run_once(job,store,infer=forbid)
 def test_text_only_fields_and_expiry(self):
  job=request()
  self.assertEqual(validate(job),job)
  for bad in ({**job,'reference':'fake.png'},{**job,'prompt':''},
              {**job,'subject':'unapproved'},{**job,'expiresAt':0},
              {**job,'seed':-1},{**job,'jobId':'123'}):
   with self.subTest(bad=bad):
    with self.assertRaises(Refused):validate(bad)
 def test_upstream_weights_integrity_pins(self):
  for name,hash_value in CACHE_HASHES.items():
   self.assertEqual(len(hash_value),64)
   self.assertTrue(all(x in '0123456789abcdef' for x in hash_value))
  self.assertEqual(len(CACHE_HASHES),6)
  self.assertEqual(CACHE_HASHES['ViT-L-14.pt'],'b8cca3fd41ae0c99ba7e8951adf17d267cdb84cd88be6f7c2e0eca1737a03836')
if __name__=='__main__':unittest.main()
