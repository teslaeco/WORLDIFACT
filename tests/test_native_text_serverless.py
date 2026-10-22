import sys,time,unittest,uuid
from pathlib import Path
sys.path.insert(0,str(Path('tools/runpod_worker').resolve()))
from native_text_serverless import checked_owner_bind,handle
from native_text_shap_e import REVISION,Refused
SCOPE='a'*64
def task():
 return {'revision':REVISION,'jobId':str(uuid.uuid4()),'scope':SCOPE,
         'subject':'dragon','prompt':'A full body dragon with anatomically separate wings and claws.',
         'seed':7,'expiresAt':int(time.time()*1000)+900000}
class Security(unittest.TestCase):
 def test_binding_rejects_owner_mismatch_before_R2(self):
  v=task();scope={'WORLDIFACT_NATIVE_TEXT_ENABLED':'true',
   'WORLDIFACT_NATIVE_TEXT_JOB_ID':v['jobId'],'WORLDIFACT_NATIVE_TEXT_SCOPE':SCOPE}
  self.assertEqual(checked_owner_bind({'input':v},scope),v)
  self.assertEqual(handle({'input':{**v,'scope':'b'*64}},scope)['state'],'REFUSED')
  self.assertEqual(handle({'input':{**v,'scope':'b'*64}},scope)['error'],'NATIVE_TEXT_REQUEST_OWNER_SCOPE_MISMATCH')
  self.assertEqual(handle({'input':v},{})['state'],'REFUSED')
  self.assertEqual(handle({'input':v},{**scope,'WORLDIFACT_NATIVE_TEXT_JOB_ID':str(uuid.uuid4())})['state'],'REFUSED')
 def test_unexpected_worker_failure_is_sanitized_not_paid_retried(self):
  v=task();scope={'WORLDIFACT_NATIVE_TEXT_ENABLED':'true',
   'WORLDIFACT_NATIVE_TEXT_JOB_ID':v['jobId'],'WORLDIFACT_NATIVE_TEXT_SCOPE':SCOPE}
  class Broken:
   def create_json(self,*args):raise RuntimeError('Bearer PRIVATE-SECRET-RAW-DO-NOT-LEAK')
  answer=handle({'input':v},scope,store=Broken())
  self.assertEqual(answer,{'error':'NATIVE_TEXT_UNKNOWN_NO_PAID_RETRY','state':'RECONCILIATION_REQUIRED'})
  self.assertNotIn('PRIVATE-SECRET',str(answer))
if __name__=='__main__':unittest.main()
