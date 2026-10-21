"""Inert provider/storage tests: no network, API tokens or GPU rental."""
import base64,hashlib,io,json,os,sys,tempfile,unittest
from contextlib import ExitStack,redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.general3d import runpod_once as runner
from tools.general3d import prepare_owner_existing_r2 as preparation
from tools.general3d.runpod_once import (CONFIRM,POOL,ident,inventory_and_price,
  endpoint_plan,cleanup_provider,read_prepared,Refused)

UUID='40ac0521-47bc-4106-88ba-133cb76069e2'
SHA=preparation.OWNER_ACCOUNT_SHA256
IMAGE=preparation.IMAGE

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
 def test_provider_timing_numbers_are_bounded_and_unknown_values_are_not_zero(self):
  for value in (0,1,1234.5,86400000):
   self.assertEqual(runner.provider_timing_ms(value),value)
  for value in (None,True,False,'1234',{},[],float('nan'),float('inf'),-1,86400001,10**500):
   self.assertIsNone(runner.provider_timing_ms(value))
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
 def test_create_intent_lookup_never_deletes_same_name_different_image_or_same_image_different_name(self):
  api=FakeProvider();intent=runner.create_intent(ident(env()))
  inventory={'endpoints':[
   {'id':'foreignimage7','name':intent['name'],'image':'ghcr.io/teslaeco/worldifact-runpod3d@sha256:'+'f'*64},
   {'id':'foreignname7','name':intent['name']+'-OTHER','image':intent['image']}],
   'pagination':{'hasNextPage':False}}
  with patch.object(api,'request',return_value=inventory) as requested:
   self.assertEqual(cleanup_provider(api,intent),{'deleted':True,'alreadyAbsent':True,'identityLookup':True})
  requested.assert_called_once_with(runner.CONTROL,'GET','/v2/serverless')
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
  self.created=None;self.deleted=False;self.job=None;self.terminal_fields={}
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
   return {'status':'COMPLETED','output':output,**self.terminal_fields}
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
  # These historical acceptance fixtures begin with an already stored source.
  # Exercise its real readback and final envelope validation while keeping the
  # newly separate account reservation integration in its own inert suite.
  self.budget_request={'terms':{'fingerprint':'f'*64}}
  self.budget_receipt={'fixture':'inert-already-reserved-acceptance-test'}
  def admitted(store,identity,environment,rate):
   self.assertIs(store,self.store)
   prepared,prefix=runner.read_prepared(store,identity,int(runner.time.time()*1000))
   job={**prepared,'budget':{'maxGpuMicroUsd':6000000,
    'rateMicroUsdPerSecond':rate['rateMicroUsdPerSecond'],'executionSeconds':1800,
    'coldStartAllowanceSeconds':600,'idleSeconds':5,
    'expiresAt':int(runner.time.time()*1000)+3600000}}
   return runner.validate_job(job),prefix,self.budget_request,self.budget_receipt
  def verify_budget(receipt,request,environment):
   self.assertIs(receipt,self.budget_receipt);self.assertIs(request,self.budget_request)
   self.assertEqual(environment['GENERAL3D_JOB_ID'],UUID)
   return {'fixture':'authoritative-receipt-verified-by-isolated-suite'}
  self.stack.enter_context(patch.object(runner,'admit_prepared_job',side_effect=admitted))
  self.stack.enter_context(patch.object(runner.operator_budget,'validate_receipt',side_effect=verify_budget))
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
  self.api.terminal_fields={'delayTime':0,'executionTime':45001.5,'privateDebug':'not-for-receipts'}
  runner.main()
  dispatch=json.loads(self.store.data[self.prefix+'operator-dispatch-claim.json'])
  self.assertEqual(dispatch,{'fingerprint':runner.fingerprint(self.api.job),
   'endpointId':'ownerworker9','job':self.api.job})
  self.assertEqual(self.store.writes.count(self.prefix+'operator-accepted.json'),1)
  self.assertEqual(self.polls,1)
  receipt=json.loads(Path('general3d-gpu-receipt.json').read_text())
  durable=json.loads(self.store.data[self.prefix+'operator-completion.json'])
  self.assertEqual(receipt['status'],'MODEL_SAVED_REVIEW_REQUIRED')
  for evidence in (receipt,durable):
   self.assertEqual(evidence['providerTimingMs'],{'delayTime':0,'executionTime':45001.5})
   self.assertEqual(evidence['fingerprint'],runner.fingerprint(self.api.job))
   self.assertEqual(evidence['resultSha256'],hashlib.sha256(self.store.data[self.prefix+'result.json']).hexdigest())
   self.assertIs(type(evidence['finishTime']),int)
   self.assertGreaterEqual(evidence['finishTime'],evidence['startTime'])
   self.assertNotIn('privateDebug',evidence)
   self.assertNotIn('output',evidence)
 def test_failed_terminal_preserves_safe_timing_but_never_claims_verified_result(self):
  self.api.terminal_fields={'status':'FAILED','delayTime':2048,'executionTime':float('nan')}
  with self.assertRaises(SystemExit):runner.main()
  receipt=json.loads(Path('general3d-gpu-receipt.json').read_text())
  self.assertEqual(receipt['providerTimingMs'],{'delayTime':2048,'executionTime':None})
  self.assertIsNone(receipt['resultSha256'])
  self.assertEqual(receipt['failure'],'PROVIDER_FINISHED_WITHOUT_USABLE_MODEL')
  self.assertGreaterEqual(receipt['finishTime'],receipt['startTime'])
 def test_unconfirmed_result_readback_has_no_verified_hash_or_invented_timings(self):
  read=self.store.read
  def missing_result(key,limit):
   return None if key==self.prefix+'result.json' else read(key,limit)
  with patch.object(self.store,'read',side_effect=missing_result):
   with self.assertRaises(SystemExit):runner.main()
  receipt=json.loads(Path('general3d-gpu-receipt.json').read_text())
  self.assertEqual(receipt['providerTimingMs'],{'delayTime':None,'executionTime':None})
  self.assertIsNone(receipt['resultSha256'])
  self.assertEqual(receipt['failure'],'PRIVATE_R2_RESULT_NOT_DURABLE')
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
  replace=runner.os.replace
  def lose_acceptance(source,target):
   if str(source).endswith('.accepted'):raise OSError('Simulated local storage failure')
   return replace(source,target)
  with patch.object(runner.os,'replace',side_effect=lose_acceptance):
   with self.assertRaises(SystemExit):runner.main()
  self.assertEqual(self.polls,0)
  self.assertNotIn('providerId',json.loads(runner.LOCAL.read_text()))
  self.assertEqual(json.loads(Path(str(runner.LOCAL)+'.accepted').read_text())['providerId'],
   'acknowledged-job-123')
  completed=json.loads(self.store.data[self.prefix+'operator-completion.json'])
  self.assertEqual(completed['providerId'],'acknowledged-job-123')
  self.assertEqual(completed['stage'],'SAVE_ACCEPTANCE')
  self.assertTrue(self.api.deleted);self.assert_no_repeat()
 def test_malformed_create_ack_recovers_only_exact_owned_endpoint_and_never_submits_or_recreates(self):
  request=self.api.request
  def malformed_create(origin,method,path,body=None):
   value=request(origin,method,path,body)
   if method=='POST' and path=='/v2/serverless':
    # The provider created the resource but its acknowledgement omitted ID.
    return {'name':value['name'],'image':value['image']}
   if method=='GET' and path=='/v2/serverless' and self.api.created is not None:
    # Preserve both unrelated resources and a near-match owned by another job.
    unrelated={'id':'foreignworker7','name':self.api.created['name']+'-OTHER',
               'image':self.api.created['image'],'workers':{'min':0}}
    return {**value,'endpoints':[*value['endpoints'],unrelated,self.api.created]}
   return value
  with patch.object(self.api,'request',side_effect=malformed_create):
   with self.assertRaises(SystemExit) as stopped:runner.main()
  self.assertEqual(stopped.exception.code,2)
  self.assertEqual(self.polls,0);self.assertIsNone(self.api.job)
  self.assertTrue(self.api.deleted)
  self.assertEqual(json.loads(runner.LOCAL.read_text())['revision'],runner.CREATE_REVISION)
  paid=[call for call in self.api.calls if call[0]=='POST']
  self.assertEqual(paid,[('POST','/v2/serverless')])
  self.assertEqual([call for call in self.api.calls if call[0]=='DELETE'],
                   [('DELETE','/v2/serverless/ownerworker9')])
  completed=json.loads(self.store.data[self.prefix+'operator-completion.json'])
  self.assertEqual(completed['failure'],'ENDPOINT_ID_UNVERIFIED')
  self.assertTrue(completed['ambiguousCreateRecoveredByGet'])
  self.assertEqual(completed['cleanup'],{'deleted':True})
  self.assertNotIn(self.prefix+'operator-dispatch-claim.json',self.store.data)
  with self.assertRaisesRegex(Refused,'PREVIOUS_OPERATOR_STATE_REQUIRES_RECONCILIATION'):
   runner.main()
  runner.LOCAL.unlink()
  with self.assertRaisesRegex(Refused,'PREVIOUS_PROVIDER_OPERATION_RECONCILE_FIRST'):runner.main()
  self.assertEqual([call for call in self.api.calls if call[0]=='POST'],paid)
 def test_lost_create_ack_and_first_lookup_failure_are_recovered_by_independent_cleanup(self):
  request=self.api.request
  lookup_failed=False
  def lose_ack_then_lookup(origin,method,path,body=None):
   nonlocal lookup_failed
   value=request(origin,method,path,body)
   if method=='POST' and path=='/v2/serverless':
    intent=json.loads(runner.LOCAL.read_text())
    self.assertEqual(intent['revision'],runner.CREATE_REVISION)
    self.assertEqual(intent['name'],body['name'])
    self.assertEqual(intent['image'],body['image'])
    self.assertNotIn('endpointId',intent)
    raise Refused('PROVIDER_WRITE_RESULT_UNKNOWN')
   if method=='GET' and path=='/v2/serverless' and self.api.created is not None:
    if not lookup_failed:
     lookup_failed=True
     raise Refused('PROVIDER_READ_FAILED')
    foreign={'id':'foreignworker7','name':self.api.created['name']+'-OTHER',
             'image':self.api.created['image'],'workers':{'min':0}}
    return {**value,'endpoints':[*value['endpoints'],foreign,self.api.created]}
   return value
  with patch.object(self.api,'request',side_effect=lose_ack_then_lookup):
   with self.assertRaises(SystemExit):runner.main()
   self.assertFalse(self.api.deleted);self.assertIsNone(self.api.job)
   self.assertTrue(lookup_failed)
   self.assertEqual(json.loads(runner.LOCAL.read_text())['revision'],runner.CREATE_REVISION)
   # A separate runner has no original local files or R2 credentials. It
   # reconstructs the exact run identity and never attempts another CREATE.
   runner.LOCAL.unlink()
   with patch.object(sys,'argv',['runpod_once.py','--reconcile-cleanup']):
    with patch.object(runner.S3Store,'from_env',side_effect=AssertionError('Cleanup cannot use R2')):
     runner.main()
  self.assertTrue(self.api.deleted);self.assertEqual(self.polls,0)
  self.assertEqual([call for call in self.api.calls if call[0]=='POST'],[('POST','/v2/serverless')])
  self.assertEqual([call for call in self.api.calls if call[0]=='DELETE'],
                   [('DELETE','/v2/serverless/ownerworker9')])
  proof=json.loads(Path('general3d-gpu-cleanup.json').read_text())
  self.assertEqual(proof,{'jobId':UUID,'githubRunId':env()['GITHUB_RUN_ID'],'cleanup':{'deleted':True}})

if __name__=='__main__':unittest.main()
