"""No real private SSH secret, Oracle VM, R2 client or paid GPU in these tests."""
import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.general3d.stage_rapper_oracle_to_r2 import (
 SHA,BYTES,BUCKET,KEY,REMOTE,Blocked,run,verify_source,
 verify_ssh_settings,remote_object
)

ENV={'GITHUB_REPOSITORY':'teslaeco/WORLDIFACT',
     'GITHUB_REF':'refs/heads/main','GITHUB_RUN_ATTEMPT':'1'}

class MissingError(Exception):
 response={'ResponseMetadata':{'HTTPStatusCode':404},
           'Error':{'Code':'NotFound'}}
class ForbiddenError(Exception):
 response={'ResponseMetadata':{'HTTPStatusCode':403},
           'Error':{'Code':'AccessDenied'}}

class Client:
 def __init__(self,error=None):self.error=error;self.methods=[]
 def head_object(self,**kwargs):
  self.methods.append('HEAD')
  if self.error:raise self.error()
  return {'ContentLength':BYTES}
 def put_object(self,**kwargs):
  self.methods.append('PUT')
  raise AssertionError('No real source write in tests')
class Store:
 bucket=BUCKET
 def __init__(self,error):self.client=Client(error)

class StageTests(unittest.TestCase):
 def test_correct_exact_owner_scope_is_pinned(self):
  self.assertEqual(len(SHA),64)
  self.assertEqual(BYTES,7956749)
  self.assertIn(SHA,KEY)
  self.assertTrue(REMOTE.endswith('WORLDIFACT_ULTRA_Rapper_References_20261019.zip'))
 def test_missing_or_broken_oracle_source_never_writes_r2(self):
  store=Store(MissingError)
  with self.assertRaisesRegex(Blocked,'OWNER_ORACLE_ZIP_SHA_SIZE_MISMATCH'):
   run(ENV,store,read_oracle=lambda env:b'not a real owner archive')
  self.assertEqual(store.client.methods,['HEAD'])
 def test_forbidden_head_never_becomes_missing_target(self):
  store=Store(ForbiddenError)
  with self.assertRaisesRegex(Blocked,'R2_EXACT_OBJECT_HEAD_UNKNOWN'):
   run(ENV,store,read_oracle=lambda env:None)
  self.assertEqual(store.client.methods,['HEAD'])
 def test_main_only_and_no_second_attempt(self):
  with self.assertRaisesRegex(Blocked,'PRODUCTION_MAIN_FIRST_ATTEMPT_REQUIRED'):
   run({**ENV,'GITHUB_RUN_ATTEMPT':'2'},Store(MissingError),
       read_oracle=lambda env:b'')
 def test_wrong_ssh_host_not_allowed(self):
  with self.assertRaisesRegex(Blocked,'ORACLE_HOST_NOT_PUBLIC_IP'):
   verify_ssh_settings({'ORACLE_MAINTENANCE_HOST':'127.0.0.1'})
 def test_unmatched_archive_never_accepted(self):
  with self.assertRaisesRegex(Blocked,'OWNER_ORACLE_ZIP_SHA_SIZE_MISMATCH'):
   verify_source(b'fake')

if __name__=='__main__':unittest.main()
