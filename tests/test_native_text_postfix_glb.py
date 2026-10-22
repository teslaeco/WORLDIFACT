import unittest,hashlib
from tests.test_native_text_full_glb_readback import Store
from tools.general3d.native_text_result_readback import verify_existing_result,QARefused,SCOPE
from tools.general3d.native_text_postfix_readback import JOB
class PostfixTest(unittest.TestCase):
 def test_new_job_full_byte_sha_same_checks(self):
  store=Store()
  new_prefix=f'jobs/native-text-pilot-v1/{SCOPE}/{JOB}/'
  store.report['jobId']=JOB
  store.report['artifact']['key']=new_prefix+'outputs/game.glb'
  store.read=lambda key,limit:__import__('json').dumps(store.report).encode() if key==new_prefix+'result.json' else None
  result=verify_existing_result(store,job_id=JOB,scope=SCOPE,subject='dragon')
  self.assertEqual(result['jobId'],JOB)
  self.assertEqual(result['triangles'],320)
  self.assertEqual(store.calls,['HEAD','GET'])
 def test_rejects_old_uuid_and_wrong_owner_scope(self):
  store=Store()
  with self.assertRaisesRegex(QARefused,'NEURAL_RESULT_PROVENANCE_MISMATCH'):
   verify_existing_result(store,job_id=JOB,scope=SCOPE,subject='dragon')
if __name__=='__main__':unittest.main()
