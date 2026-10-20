"""Pure mock tests: no provider POST, no API tokens, no GPU rental."""
import os,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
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

if __name__=='__main__':unittest.main()
