"""New generic job is honest about image-only conditioning and does not relax legacy receipts."""
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'/'runpod_worker'))
import contracts
import engine

NOW=2_000_000_000_000
JOB_ID='40ac0521-47bc-4106-88ba-133cb76069e2'
SCOPE='a'*64
IMAGE='ghcr.io/teslaeco/worldifact-runpod3d@sha256:'+'e'*64

def sample(subject='building'):
 p=f'jobs/{SCOPE}/{JOB_ID}/'
 return {'revision':contracts.GENERIC_REVISION,'jobId':JOB_ID,'scope':SCOPE,
     'reference':{'key':p+'reference.png','sha256':'b'*64},
     'mask':{'key':p+'mask.png','sha256':'c'*64},
     'planner':{'model':'no-astra-image-conditioned','responseId':'not-requested','referenceSha256':'b'*64},
     'plan':{'subject':subject,'description':'Image-conditioned independent 3D asset',
             'preserve':['outer silhouette','functional components'],'unseenSurfaces':'INFERRED_NOT_OBSERVED',
             'makeStatus':'NOT_VALIDATED'},
     'settings':{'seed':42,'resolution':1536,'textureSize':8192,'targetFaces':1000000},
     'budget':{'maxGpuMicroUsd':6000000,'rateMicroUsdPerSecond':1350,
               'executionSeconds':1800,'coldStartAllowanceSeconds':600,'idleSeconds':5,
               'expiresAt':NOW+3_000_000}}

class General3DContract(unittest.TestCase):
 def test_generic_subjects_and_8k(self):
  for subject in ('person','robot','prop','vehicle','building'):
   j=contracts.validate_job(sample(subject),NOW)
   self.assertEqual(j['settings']['textureSize'],8192)
   self.assertEqual(len(contracts.fingerprint(j)),64)
   self.assertEqual(engine.inference_options(j)['pipeline_type'],'1536_cascade')
 def test_no_fake_astra_or_cross_subject_receipt(self):
  j=sample()
  j['planner']['model']='gpt-6-astra'
  with self.assertRaisesRegex(contracts.Rejected,'GENERIC_PLANNER_PROVENANCE_INVALID'):
   contracts.validate_job(j,NOW)
  j=sample();j['plan']['subject']='alien-weapon'
  with self.assertRaisesRegex(contracts.Rejected,'INVALID_CHARACTER_PLAN'):
   contracts.validate_job(j,NOW)
 def test_budget_and_quality_cannot_be_weakened(self):
  j=sample();j['settings']['textureSize']=4096
  with self.assertRaises(contracts.Rejected):contracts.validate_job(j,NOW)
  j=sample();j['budget']['maxGpuMicroUsd']=6000001
  with self.assertRaises(contracts.Rejected):contracts.validate_job(j,NOW)
  j=sample();j['budget']['rateMicroUsdPerSecond']=1667
  j['budget']['maxGpuMicroUsd']=2000000
  with self.assertRaisesRegex(contracts.Rejected,'GPU_BUDGET_EXCEEDED'):
   contracts.validate_job(j,NOW)
 def test_only_exact_owner_bound_h100_environment_admitted(self):
  env={'ENABLE_GENERAL3D_EXPERIMENT':'true','WORLDIFACT_GENERAL3D_JOB_ID':JOB_ID,
       'WORLDIFACT_GENERAL3D_SCOPE':SCOPE,'WORLDIFACT_GENERAL3D_IMAGE':IMAGE}
  self.assertEqual(engine.require_h100_context(sample(),env),IMAGE)
  for k in tuple(env):
   broken={**env,k:'wrong'}
   with self.assertRaises(contracts.Rejected):
    engine.require_h100_context(sample(),broken)
 def test_old_job_still_requires_real_astra_evidence(self):
  old=sample('robot')
  old['revision']=contracts.REVISION
  old['settings']={'seed':1,'resolution':512,'textureSize':2048,'targetFaces':200000}
  old['budget']['executionSeconds']=600
  old['planner']['model']='gpt-6-astra';old['planner']['responseId']='resp_actual'
  self.assertEqual(contracts.validate_job(old,NOW)['revision'],contracts.REVISION)
  old['planner']['responseId']='not-requested'
  with self.assertRaisesRegex(contracts.Rejected,'PLANNER_PROVENANCE_MISMATCH'):
   contracts.validate_job(old,NOW)

if __name__=='__main__':unittest.main()
