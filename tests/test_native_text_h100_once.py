import copy,json,time,unittest,uuid,hashlib
import trimesh
from tools.general3d.native_text_h100_once import (
 run,identity,quote,Refused,POOL,CONTROL,RUNTIME,CONFIRM)
from tools.runpod_worker.native_text_shap_e import fingerprint,REVISION
SCOPE='55055d5f79ce5573d5fb08fb0b0ca7295fe32385ba172872dc2843b51d5d7249'
IMG='ghcr.io/teslaeco/worldifact-runpod3d@sha256:'+'b'*64
EPOCH=1792620000
def env():
 return {
  'GITHUB_REPOSITORY':'teslaeco/WORLDIFACT','GITHUB_EVENT_NAME':'push',
  'GITHUB_REF':'refs/heads/main','GITHUB_RUN_ATTEMPT':'1','GITHUB_RUN_ID':'39799999999',
  'NATIVE_TEXT_CONFIRMATION':CONFIRM,'NATIVE_TEXT_JOB_ID':str(uuid.uuid4()),
  'NATIVE_TEXT_SCOPE':SCOPE,'NATIVE_TEXT_APPROVED_IMAGE':IMG,
  'NATIVE_TEXT_REVIEWED_LICENSE':'true','NATIVE_TEXT_CPU_CONTRACT_PASS':'true',
  'NATIVE_TEXT_IMAGE_CPU_VALIDATED':'true','ARTIFACT_BUCKET':'worldifact-artifacts',
  'ARTIFACT_S3_ENDPOINT':'https://test.r2.cloudflarestorage.com',
  'ARTIFACT_ACCESS_KEY_ID':'private-test-key','ARTIFACT_SECRET_ACCESS_KEY':'private-test-secret'
 }
class Store:
 def __init__(self):self.blobs={};self.writes=[]
 def read(self,key,maxlen):
  raw=self.blobs.get(key)
  return raw if raw is not None and len(raw)<=maxlen else None
 def create_json(self,key,value):
  if key in self.blobs:return False
  self.blobs[key]=json.dumps(value,sort_keys=True).encode()
  self.writes.append(key)
  return True
class Provider:
 def __init__(self,store,env,fail_submit=False,rate=4.79,unusable_output=False):
  self.store,self.env,self.fail_submit,self.rate=store,env,fail_submit,rate
  self.unusable_output=unusable_output
  self.entries=[];self.calls=[];self.endpoint=None
 def request(self,origin,method,path,body=None):
  self.calls.append((origin,method,path))
  if origin==CONTROL and method=='GET' and path=='/v2/serverless':
   return {'endpoints':self.entries,'pagination':{'hasNextPage':False}}
  if origin==CONTROL and method=='GET' and path=='/v2/pods':
   return {'pods':[],'pagination':{'hasNextPage':False}}
  if origin==CONTROL and method=='GET' and path=='/v2/network-volumes':
   return {'networkVolumes':[],'pagination':{'hasNextPage':False}}
  if origin==CONTROL and method=='GET' and path.startswith('/v2/catalog/gpus'):
   return {'gpus':[{'pool':POOL,'memory':80,'name':'NVIDIA H100','availability':'MEDIUM',
                    'price':{'serverless':self.rate}}]}
  if origin==CONTROL and method=='POST' and path=='/v2/serverless':
   assert not self.entries
   self.endpoint={**copy.deepcopy(body),'id':'newEndpoint12345'}
   self.entries=[self.endpoint]
   return self.endpoint
  if origin==CONTROL and method=='GET' and path=='/v2/serverless/newEndpoint12345':
   return self.endpoint
  if origin==CONTROL and method=='DELETE' and path=='/v2/serverless/newEndpoint12345':
   self.entries=[];self.endpoint=None;return None
  if origin==RUNTIME and method=='POST':
   if self.fail_submit:raise Refused('PROVIDER_WRITE_RESULT_UNKNOWN')
   input=body['input']
   self.job=input
   prefix=f"jobs/native-text-pilot-v1/{input['scope']}/{input['jobId']}/"
   glb=trimesh.Scene(trimesh.creation.icosphere(subdivisions=2)).export(file_type='glb')
   key=prefix+'outputs/game.glb'
   self.store.blobs[key]=glb
   self.result={'revision':REVISION,'jobId':input['jobId'],'scope':input['scope'],
    'fingerprint':fingerprint(input),'model':'openai/shap-e:text300M',
    'subject':input['subject'],'state':'GAME_EXPERIMENTAL_REVIEW_REQUIRED',
    'realTextConditioning':True,'referenceImages':0,
    'has8kTextures':False,'makeReady':False,'printReady':False,
    'ownerGalleryRegistered':False,'geometry':{'triangleCount':320,'meshCount':1},
    'artifact':{'key':key,'sha256':hashlib.sha256(glb).hexdigest(),
                'bytes':len(glb),'mime':'model/gltf-binary'}}
   self.store.create_json(prefix+'result.json',self.result)
   return {'id':'testTask1234567'}
  if origin==RUNTIME and method=='GET':
   return {'status':'COMPLETED','output':{'error':'NATIVE_TEXT_UNKNOWN_NO_PAID_RETRY','state':'RECONCILIATION_REQUIRED'} if self.unusable_output else {'state':'COMPLETED','result':self.result}}
  raise AssertionError('unexpected mock provider request '+str((origin,method,path)))
class Checks(unittest.TestCase):
 def test_one_paid_post_result_and_cleanup_then_same_request_replay_refused(self):
  e=env();s=Store();p=Provider(s,e)
  out=run(e,api=p,store=s,clock=lambda:EPOCH,sleep=lambda _:None)
  self.assertEqual(out['status'],'GAME_EXPERIMENTAL_REVIEW_REQUIRED')
  self.assertTrue(out['endpointCleanup']['deleted'])
  self.assertEqual(len([x for x in p.calls if x[0]==RUNTIME and x[1]=='POST']),1)
  self.assertEqual(len([x for x in p.calls if x[0]==CONTROL and x[1]=='POST']),1)
  self.assertLess(out['modeledGpuUsd'],6)
  before=len(p.calls)
  with self.assertRaisesRegex(Refused,'PREEXISTING_NATIVE_TEXT_PAID_JOB_RECONCILE'):
   run(e,api=p,store=s,clock=lambda:EPOCH,sleep=lambda _:None)
  self.assertEqual(len([x for x in p.calls[before:] if x[1]=='POST']),0)
 def test_lost_paid_post_ack_never_repeated_and_endpoint_removed(self):
  e=env();s=Store();p=Provider(s,e,fail_submit=True)
  out=run(e,api=p,store=s,clock=lambda:EPOCH,sleep=lambda _:None)
  self.assertEqual(out['status'],'RECONCILIATION_REQUIRED')
  self.assertEqual(out['failure'],'PROVIDER_WRITE_RESULT_UNKNOWN')
  self.assertEqual(out['endpointCleanup'],{'deleted':True})
  self.assertEqual(len([x for x in p.calls if x[0]==RUNTIME and x[1]=='POST']),1)
  self.assertTrue(any('operator-dispatch-claim.json' in v for v in s.writes))
  self.assertTrue(any('operator-completion.json' in v for v in s.writes))
 def test_current_rate_above_allowance_refuses_before_resource_create(self):
  e=env();s=Store();p=Provider(s,e,rate=5.26)
  with self.assertRaisesRegex(Refused,'H100_80GB_COST_OR_SUPPLY_UNAVAILABLE'):
   run(e,api=p,store=s,clock=lambda:EPOCH,sleep=lambda _:None)
  self.assertEqual([x for x in p.calls if x[1]=='POST'],[])
 def test_completed_paid_provider_wrapper_mismatch_does_not_erase_verified_game(self):
  e=env();store=Store();provider=Provider(store,e,unusable_output=True)
  result=run(e,api=provider,store=store,clock=lambda:EPOCH,sleep=lambda _:None)
  self.assertEqual(result['status'],'GAME_EXPERIMENTAL_REVIEW_REQUIRED')
  self.assertFalse(result['providerResultMatchesR2'])
  self.assertEqual(result['endpointCleanup'],{'deleted':True})
  self.assertEqual(len([x for x in provider.calls if x[0]==RUNTIME and x[1]=='POST']),1)
  self.assertTrue(result['modelGlbSha256'])
 def test_bad_or_missing_private_glb_refuses_success_even_when_provider_says_completed(self):
  e=env();store=Store();provider=Provider(store,e)
  saved=provider.request
  def sabotaged(origin,method,path,body=None):
   value=saved(origin,method,path,body)
   if origin==RUNTIME and method=='POST':
    key=f"jobs/native-text-pilot-v1/{body['input']['scope']}/{body['input']['jobId']}/outputs/game.glb"
    store.blobs[key]=b'not-a-valid-glb'
   return value
  provider.request=sabotaged
  result=run(e,api=provider,store=store,clock=lambda:EPOCH,sleep=lambda _:None)
  self.assertEqual(result['status'],'RECONCILIATION_REQUIRED')
  self.assertEqual(result['failure'],'PRIVATE_GAME_ASSET_FULL_SHA_UNVERIFIED')
  self.assertTrue(result['endpointCleanup']['deleted'])
 def test_trusted_main_and_license_guards(self):
  e=env()
  identity(e)
  for key,value in [('GITHUB_RUN_ATTEMPT','2'),('GITHUB_REF','refs/heads/evil'),
    ('NATIVE_TEXT_REVIEWED_LICENSE','false'),('NATIVE_TEXT_APPROVED_IMAGE','evil'),
    ('ARTIFACT_BUCKET','cube-chess-512-ai')]:
   with self.subTest(key=key):
    with self.assertRaises(Refused):identity({**e,key:value})
if __name__=='__main__':unittest.main()
