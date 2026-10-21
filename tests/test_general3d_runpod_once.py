"""Inert provider/storage tests: no network, API tokens or GPU rental."""
import base64,hashlib,io,json,os,sys,tempfile,unittest
from contextlib import ExitStack,redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.general3d import runpod_once as runner
from tools.general3d.runpod_once import (CONFIRM,POOL,ident,inventory_and_price,
  endpoint_plan,cleanup_provider,read_prepared,Refused)

UUID='40ac0521-47bc-4106-88ba-133cb76069e2'
SHA='a'*64
IMAGE='ghcr.io/teslaeco/worldifact-runpod3d@sha256:'+'e'*64

def env():
 return {'GITHUB_REPOSITORY':'teslaeco/WORLDIFACT',
         'GITHUB_REF':'refs/heads/main','GITHUB_RUN_ATTEMPT':'1',
         'GITHUB_RUN_ID':'39371147486','GENERAL3D_CONFIRMATION':CONFIRM,
         'GENERAL3D_JOB_ID':UUID,'GENERAL3D_SCOPE':SHA,
         'GENERAL3D_APPROVED_IMAGE':IMAGE,
         'GENERAL3D_APPROVED_LICENSES':'true',
         'GENERAL3D_SM90_QUALIFIED':'true',
         'ARTIFACT_S3_ENDPOINT':'https://'+'b'*32+'.r2.cloudflarestorage.com',
         'ARTIFACT_BUCKET':'worldifact-artifacts','ARTIFACT_REGION':'auto',
         'ARTIFACT_ACCESS_KEY_ID':'mock-access-noncredential',
         'ARTIFACT_SECRET_ACCESS_KEY':'mock-secret-noncredential'}

class FakeProvider:
 def __init__(self):
  self.calls=[]
  self.foreign=False
 def request(self,origin,method,path,body=None):
  self.calls.append((method,path))
  if method=='POST':raise AssertionError('Mock tests must not spend funds')
  if path=='/v2/serverless':
   return {'endpoints':[{'id':'ownerworker0','name':'WORLDIFACT-3D-FLEX','workers':{'min':0}}],
           'pagination':{'hasNextPage':False}}
  if path=='/v2/pods':return {'pods':[],'pagination':{'hasNextPage':False}}
  if path=='/v2/network-volumes':
   return {'networkVolumes':[{'id':'existing-owner-volume','size':15}],
           'pagination':{'hasNextPage':False}}
  if path.startswith('/v2/catalog/'):
   return {'gpus':[{'name':'NVIDIA H100 SXM','memory':80,
                    'pool':POOL,'availability':'MEDIUM',
                    'price':{'serverless':4.79}}]}
  if path=='/v2/serverless/ownerworker9':
   if method=='DELETE':return None
   if self.foreign:return {'name':'ANOTHER-OWNER','image':IMAGE}
   return {'name':'WORLDIFACT-GENERAL3D-39371147486','image':IMAGE}
  return None

class FakeStore:
 def read(self,key,limit):
  return None

class GenericLaunchSafety(unittest.TestCase):
 def test_exact_owner_manual_first_attempt(self):
  self.assertEqual(ident(env())['jobId'],UUID)
  for key,value in [('GENERAL3D_CONFIRMATION','wrong'),
                    ('GITHUB_RUN_ATTEMPT','2'),
                    ('GENERAL3D_APPROVED_LICENSES','false'),
                    ('GITHUB_REF','refs/heads/untrusted')]:
   changed={**env(),key:value}
   with self.assertRaises(Refused):ident(changed)
 def test_provider_get_only_for_inventory_and_price(self):
  api=FakeProvider()
  gpu,volumes,endpoints=inventory_and_price(api)
  self.assertEqual(gpu['rateUsdPerHour'],4.79)
  self.assertEqual(volumes,1)
  self.assertEqual(len(endpoints),1)
  self.assertTrue(all(x[0]=='GET' for x in api.calls))
 def test_create_plan_never_rents_network_volume_or_24x7_worker(self):
  planned=endpoint_plan(ident(env()),env(),{'pool':POOL,'rateUsdPerHour':4.79})
  self.assertEqual(planned['workers']['min'],0)
  self.assertEqual(planned['workers']['max'],1)
  self.assertEqual(planned['mounts']['network'],[])
  self.assertEqual(planned['image'],IMAGE)
  self.assertEqual(planned['env']['WORLDIFACT_GENERAL3D_SCOPE'],SHA)
 def test_cleanup_refuses_another_owners_endpoint(self):
  api=FakeProvider();api.foreign=True
  state={'endpointId':'ownerworker9','name':'WORLDIFACT-GENERAL3D-39371147486','image':IMAGE}
  with self.assertRaisesRegex(Refused,'CLEANUP_OWNER_IDENTITY_MISMATCH'):
   cleanup_provider(api,state)
  self.assertTrue(all(method!='DELETE' for method,_ in api.calls))
 def test_no_private_source_blocks_before_gpu(self):
  with self.assertRaisesRegex(Refused,'PRIVATE_GENERIC3D_PREPARED_JOB_MISSING'):
   read_prepared(FakeStore(),ident(env()),2_000_000_000_000)

class MemoryStore:
 def __init__(self):
  self.data={};self.writes=[];self.failure=None
  p=f'jobs/{SHA}/{UUID}/'
  # Real 32x32 grayscale PNG: a white 16x16 square on a black background.
  raw=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAAAAABWESUoAAAAIUlEQVR4nGNgGAUMDAwMjDDGfxwSTIRMGFUwnBSMAggAAFQ1ASCdvxwXAAAAAElFTkSuQmCC')
  digest=hashlib.sha256(raw).hexdigest()
  for name in ('reference','mask'):self.data[p+name+'.png']=raw
  prepared={'revision':runner.GENERIC_REVISION,'jobId':UUID,'scope':SHA,
   'reference':{'key':p+'reference.png','sha256':digest},
   'mask':{'key':p+'mask.png','sha256':digest},
   'planner':{'model':'no-astra-image-conditioned','responseId':'not-requested','referenceSha256':digest},
   'plan':{'subject':'robot','description':'A compact original gardening robot',
    'preserve':['rounded silhouette'],'unseenSurfaces':'INFERRED_NOT_OBSERVED','makeStatus':'NOT_VALIDATED'},
   'settings':{'seed':42,'resolution':1536,'textureSize':8192,'targetFaces':1000000}}
  self.data[p+'prepared-general3d.json']=json.dumps(prepared).encode()
 def read(self,key,limit):
  if self.failure=='readback' and key.endswith('operator-accepted.json') and key in self.data:return None
  return self.data.get(key)
 def create_json(self,key,value):
  self.writes.append(key)
  if key.endswith('operator-accepted.json') and self.failure=='conflict':
   self.data[key]=b'{"existing":"preserve"}'
  if key in self.data:return False
  self.data[key]=json.dumps(value).encode()
  if key.endswith('operator-accepted.json') and self.failure=='lost-write-ack':
   raise OSError('Simulated committed storage write with lost acknowledgement')
  return True

class SequenceProvider(FakeProvider):
 def __init__(self,store,before_poll):
  super().__init__();self.store=store;self.before_poll=before_poll
  self.created=None;self.deleted=False;self.job=None
 def request(self,origin,method,path,body=None):
  if method=='POST' and path=='/v2/serverless':
   self.calls.append((method,path));self.created={**body,'id':'ownerworker9'}
   return self.created
  if method=='POST' and path=='/v2/ownerworker9/run':
   self.calls.append((method,path));self.job=body['input']
   return {'id':'acknowledged-job-123'}
  if path=='/v2/ownerworker9/status/acknowledged-job-123':
   self.calls.append((method,path));self.before_poll()
   p=f'jobs/{SHA}/{UUID}/'
   output={'state':'REVIEW_REQUIRED','fingerprint':runner.fingerprint(self.job),
    'inferenceAttempts':1,'artifacts':[{'key':p+'outputs/separate/'+name}
     for name in ('model.geometry.glb','manifest.json')]}
   self.store.data[p+'result.json']=json.dumps(output).encode()
   return {'status':'COMPLETED','output':output}
  if path=='/v2/serverless/ownerworker9':
   self.calls.append((method,path))
   if method=='DELETE':self.deleted=True
   return None if self.deleted else self.created
  return super().request(origin,method,path,body)

class AcceptancePersistence(unittest.TestCase):
 def setUp(self):
  self.stack=ExitStack();self.addCleanup(self.stack.close)
  directory=self.stack.enter_context(tempfile.TemporaryDirectory())
  previous=Path.cwd();os.chdir(directory);self.stack.callback(os.chdir,previous)
  self.store=MemoryStore();self.polls=0;self.interrupt=False
  self.api=SequenceProvider(self.store,self.before_poll)
  self.prefix=f'jobs/{SHA}/{UUID}/'
  self.stack.enter_context(patch.dict(os.environ,env(),clear=True))
  self.stack.enter_context(patch.object(sys,'argv',['runpod_once.py']))
  self.stack.enter_context(patch.object(runner,'Provider',return_value=self.api))
  self.stack.enter_context(patch.object(runner.S3Store,'from_env',return_value=self.store))
  # Only PNG decoding is inert; actual source hashes, immutable claims and
  # the complete submit/checkpoint/poll flow run without third-party packages.
  decoded=MagicMock(format='PNG',width=32,height=32,size=(32,32))
  decoded.__enter__.return_value=decoded;decoded.convert.return_value=decoded
  decoded.histogram.return_value=[768]+[0]*254+[256]
  self.stack.enter_context(patch.dict(sys.modules,{'PIL':SimpleNamespace(
   Image=SimpleNamespace(open=lambda source:decoded))}))
  self.stack.enter_context(patch('socket.create_connection',side_effect=AssertionError('No network allowed')))
  self.stack.enter_context(redirect_stdout(io.StringIO()))
 def before_poll(self):
  self.polls+=1
  saved=json.loads(runner.LOCAL.read_text())
  remote=json.loads(self.store.data[self.prefix+'operator-accepted.json'])
  self.assertEqual(saved,remote)
  self.assertEqual(saved['providerId'],'acknowledged-job-123')
  self.assertEqual(saved['jobId'],UUID);self.assertEqual(saved['scope'],SHA)
  self.assertEqual(saved['endpointId'],'ownerworker9');self.assertEqual(saved['image'],IMAGE)
  self.assertEqual(saved['fingerprint'],runner.fingerprint(self.api.job))
  self.assertEqual(runner.LOCAL.stat().st_mode & 0o777,0o600)
  self.assertNotIn(self.prefix+'operator-completion.json',self.store.data)
  if self.interrupt:raise KeyboardInterrupt('Simulated interruption before first poll response')
 def assert_no_repeat(self):
  paid=[call for call in self.api.calls if call[0]=='POST']
  self.assertEqual(paid,[('POST','/v2/serverless'),('POST','/v2/ownerworker9/run')])
  with self.assertRaisesRegex(Refused,'PREVIOUS_OPERATOR_STATE_REQUIRES_RECONCILIATION'):
   runner.main()
  runner.LOCAL.unlink()
  with self.assertRaisesRegex(Refused,'PREVIOUS_PROVIDER_OPERATION_RECONCILE_FIRST'):
   runner.main()
  self.assertEqual([call for call in self.api.calls if call[0]=='POST'],paid)
 def test_accepted_identity_is_durable_before_poll_and_survives_interruption(self):
  self.interrupt=True
  with self.assertRaises(KeyboardInterrupt):runner.main()
  self.assertEqual(self.polls,1)
  self.assertTrue(self.api.deleted)
  self.assert_no_repeat()
 def test_success_preserves_dispatch_claim_and_only_writes_one_acceptance(self):
  runner.main()
  dispatch=json.loads(self.store.data[self.prefix+'operator-dispatch-claim.json'])
  self.assertEqual(dispatch,{'fingerprint':runner.fingerprint(self.api.job),
   'endpointId':'ownerworker9','job':self.api.job})
  self.assertEqual(self.store.writes.count(self.prefix+'operator-accepted.json'),1)
  self.assertEqual(self.polls,1)
  self.assertEqual(json.loads(Path('general3d-gpu-receipt.json').read_text())['status'],
   'MODEL_SAVED_REVIEW_REQUIRED')
 def test_ambiguous_storage_ack_stops_before_poll_preserving_both_copies(self):
  self.store.failure='lost-write-ack'
  with self.assertRaises(SystemExit) as stopped:runner.main()
  self.assertEqual(stopped.exception.code,2);self.assertEqual(self.polls,0)
  self.assertEqual(json.loads(runner.LOCAL.read_text()),
   json.loads(self.store.data[self.prefix+'operator-accepted.json']))
  self.assertEqual(self.store.writes.count(self.prefix+'operator-accepted.json'),1)
  self.assertTrue(self.api.deleted);self.assert_no_repeat()
 def test_conflicting_acceptance_is_never_overwritten_or_polled(self):
  self.store.failure='conflict'
  with self.assertRaises(SystemExit):runner.main()
  self.assertEqual(self.polls,0)
  self.assertEqual(self.store.data[self.prefix+'operator-accepted.json'],b'{"existing":"preserve"}')
  self.assertEqual(json.loads(runner.LOCAL.read_text())['providerId'],'acknowledged-job-123')
  self.assert_no_repeat()
 def test_unconfirmed_readback_stops_without_rewriting_acceptance(self):
  self.store.failure='readback'
  with self.assertRaises(SystemExit):runner.main()
  self.assertEqual(self.polls,0)
  self.assertEqual(self.store.writes.count(self.prefix+'operator-accepted.json'),1)
  self.assertEqual(json.loads(runner.LOCAL.read_text())['providerId'],'acknowledged-job-123')
  self.assert_no_repeat()
 def test_local_atomic_replace_failure_preserves_checkpoint_and_cleanup_receipt(self):
  with patch.object(runner.os,'replace',side_effect=OSError('Simulated local storage failure')):
   with self.assertRaises(SystemExit):runner.main()
  self.assertEqual(self.polls,0)
  self.assertNotIn('providerId',json.loads(runner.LOCAL.read_text()))
  self.assertEqual(json.loads(Path(str(runner.LOCAL)+'.accepted').read_text())['providerId'],
   'acknowledged-job-123')
  completed=json.loads(self.store.data[self.prefix+'operator-completion.json'])
  self.assertEqual(completed['providerId'],'acknowledged-job-123')
  self.assertEqual(completed['stage'],'SAVE_ACCEPTANCE')
  self.assertTrue(self.api.deleted);self.assert_no_repeat()

if __name__=='__main__':unittest.main()
