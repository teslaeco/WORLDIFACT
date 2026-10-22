import unittest,hashlib,json,io
import trimesh
from tools.general3d.native_text_result_readback import verify_existing_result,QARefused,SCOPE,REV,MODEL
from tools.general3d.native_text_postfix_readback import JOB
class Fixture:
 def __init__(self):
  self.blob=trimesh.Scene(trimesh.creation.icosphere(subdivisions=2)).export(file_type='glb')
  self.prefix=f'jobs/native-text-pilot-v1/{SCOPE}/{JOB}/'
  self.bucket='worldifact-artifacts';self.client=self;self.calls=[]
  self.payload={'revision':REV,'jobId':JOB,'scope':SCOPE,'model':MODEL,'subject':'dragon',
   'state':'GAME_EXPERIMENTAL_REVIEW_REQUIRED','realTextConditioning':True,'referenceImages':0,
   'has8kTextures':False,'makeReady':False,'printReady':False,'ownerGalleryRegistered':False,
   'geometry':{'meshCount':1,'triangleCount':320},
   'artifact':{'key':self.prefix+'outputs/game.glb','bytes':len(self.blob),
   'sha256':hashlib.sha256(self.blob).hexdigest(),'mime':'model/gltf-binary'}}
 def read(self,key,limit):
  assert key==self.prefix+'result.json'
  return json.dumps(self.payload).encode()
 def head_object(self,**kw):
  self.calls.append('HEAD')
  return {'ContentLength':len(self.blob),'Metadata':{'sha256':hashlib.sha256(self.blob).hexdigest()}}
 def get_object(self,**kw):
  self.calls.append('GET')
  return {'ContentLength':len(self.blob),'Body':io.BytesIO(self.blob)}
class PostfixTest(unittest.TestCase):
 def test_new_job_full_byte_sha_and_geometry(self):
  store=Fixture()
  result=verify_existing_result(store,job_id=JOB,scope=SCOPE,subject='dragon')
  self.assertEqual(result['jobId'],JOB)
  self.assertEqual(result['triangles'],320)
  self.assertEqual(store.calls,['HEAD','GET'])
 def test_reject_old_uuid_without_r2_download(self):
  store=Fixture()
  store.read=lambda key,limit:json.dumps(store.payload).encode()
  with self.assertRaisesRegex(QARefused,'NEURAL_RESULT_PROVENANCE_MISMATCH'):
   verify_existing_result(store,job_id='f9ff09f3-e395-4bc4-ba53-76c26230f830',scope=SCOPE,subject='dragon')
  self.assertEqual(store.calls,[])
if __name__=='__main__':unittest.main()
