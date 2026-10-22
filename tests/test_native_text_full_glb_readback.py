import hashlib,io,json,unittest
import trimesh
from tools.general3d.native_text_result_readback import (
 verify_existing_result,QARefused,JOB_ID,SCOPE,PREFIX,MODEL,REV)

class Store:
 def __init__(self):
  raw=trimesh.Scene(trimesh.creation.icosphere(subdivisions=2)).export(file_type='glb')
  digest=hashlib.sha256(raw).hexdigest()
  self.payload=raw
  self.report={'revision':REV,'jobId':JOB_ID,'scope':SCOPE,'model':MODEL,
   'subject':'dragon','state':'GAME_EXPERIMENTAL_REVIEW_REQUIRED',
   'realTextConditioning':True,'referenceImages':0,'has8kTextures':False,
   'makeReady':False,'printReady':False,'ownerGalleryRegistered':False,
   'geometry':{'meshCount':1,'triangleCount':320},
   'artifact':{'key':PREFIX+'outputs/game.glb','bytes':len(raw),
     'sha256':digest,'mime':'model/gltf-binary'}}
  self.bucket='worldifact-artifacts';self.client=self
  self.calls=[]
 def read(self,key,limit):
  assert key==PREFIX+'result.json'
  return json.dumps(self.report).encode()
 def head_object(self,**kw):
  self.calls.append('HEAD')
  return {'ContentLength':len(self.payload),'Metadata':{'sha256':hashlib.sha256(self.payload).hexdigest()}}
 def get_object(self,**kw):
  self.calls.append('GET')
  return {'ContentLength':len(self.payload),'Body':io.BytesIO(self.payload)}

class TestFullReadback(unittest.TestCase):
 def test_exact_full_glb_bytes_and_geometry(self):
  f=Store();v=verify_existing_result(f)
  self.assertEqual(v['status'],'NEURAL_TEXT_3D_GAME_GLB_FULL_HASH_VERIFIED')
  self.assertEqual(v['triangles'],320)
  self.assertEqual(v['glbSha256'],f.report['artifact']['sha256'])
  self.assertEqual(f.calls,['HEAD','GET'])
  self.assertFalse(v['ownerGalleryRegistered'])
  self.assertFalse(v['printReady'])
 def test_rejects_bad_raw_source_or_misleading_print_status_before_read(self):
  for name,bad in [('printReady',True),('has8kTextures',True),('ownerGalleryRegistered',True),('realTextConditioning',False)]:
   f=Store();f.report[name]=bad
   with self.subTest(name=name),self.assertRaisesRegex(QARefused,'PROVENANCE'):
    verify_existing_result(f)
   self.assertEqual(f.calls,[])
 def test_full_bytes_corruption_and_unsupported_geometry(self):
  f=Store();f.payload=f.payload[:-1]+bytes([f.payload[-1]^255])
  with self.assertRaisesRegex(QARefused,'R2_HEAD_MISMATCH'):
   verify_existing_result(f)
  f=Store();f.report['geometry']['triangleCount']=123
  with self.assertRaisesRegex(QARefused,'TRIANGLES_MISMATCH'):
   verify_existing_result(f)
 def test_rejects_wrong_immutable_r2_model_key(self):
  f=Store();f.report['artifact']['key']='another-account/game.glb'
  with self.assertRaisesRegex(QARefused,'IDENTITY'):
   verify_existing_result(f)
if __name__=='__main__':unittest.main()
