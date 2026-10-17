"""Offline GPU-only continuation with synthetic receipts and mocked provider I/O.

No real GPU, planner API, source pixels, provider credentials or billing occurs.
The prior fixed byte hashes are patched only within isolated test fixtures.
"""
from contextlib import ExitStack
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests'))
from tools.runpod_h100_print import prepare as prep, resume_planner as planner, resume_gpu as gpu, execute as worker
from test_h100_print_planner_resume import PlannerResumeFixture
from test_h100_print_execution import NOW, Provider, Clock


class GPUResumeFixture:
    """Actual CPU chain validation for collector/publisher; all input is synthetic."""
    def __init__(self):
        self.stack=ExitStack();self.planner=self.stack.enter_context(PlannerResumeFixture())
        self.planner.environment['GITHUB_RUN_ID']=gpu.PRIOR_RUN
        self.planner.complete()
        self.cfg=self.planner.cfg;self.store=self.planner.store;self.root=self.planner.root
        self.original={name:self.store.values[prep.prefix()+name] for name in gpu.RECORD_NAMES}
        self.marker=json.loads((ROOT/gpu.MARKER).read_bytes())
        self.marker['plannerResumeActivationSha256']=planner.resume_config(self.cfg,self.root)['activationSha256']
        for name,field in gpu.HASH_FIELDS.items():
            self.marker[field]=hashlib.sha256(self.original[name]).hexdigest()
        self.stack.enter_context(patch.multiple(gpu,
            PLANNER_ACTIVATION_SHA256=self.marker['plannerResumeActivationSha256'],
            PRIOR_REPAIR_CLAIM_SHA256=self.marker['priorRepairDispatchClaimSha256'],
            PRIOR_REPAIR_RESPONSE_SHA256=self.marker['priorRepairResponseSha256'],
            PRIOR_ASTRA_REVIEW_SHA256=self.marker['priorAstraReviewSha256'],
            PRIOR_PREPARED_JOB_SHA256=self.marker['priorPreparedJobSha256']))
        self.git('init','--quiet');self.git('config','user.name','Offline Fixture')
        self.git('config','user.email','fixture@example.invalid')
        self.git('add','.');self.git('commit','--quiet','-m','Offline preserved completed plan')
        self.before=self.git('rev-parse','HEAD')
        self.marker_path=self.root/gpu.MARKER;self.marker_path.write_text(json.dumps(self.marker))
        self.git('add',gpu.MARKER);self.git('commit','--quiet','-m','Offline GPU-only activation')
        self.after=self.git('rev-parse','HEAD')
        self.event_path=self.root/'event.json'
        self.event_path.write_text(json.dumps({'before':self.before,'after':self.after}))
        self.environment={**self.planner.environment,'GITHUB_RUN_ID':'111222333',
            'GITHUB_SHA':self.after,'GITHUB_EVENT_PATH':str(self.event_path)}
        self.env=self.environment
        self.prior_run={'id':int(gpu.PRIOR_RUN),'head_sha':gpu.PRIOR_SOURCE,'head_branch':'main',
            'event':'push','run_attempt':1,'status':'completed','conclusion':'failure',
            'path':'.github/workflows/h100-print-resume-once.yml',
            'repository':{'full_name':'teslaeco/WORLDIFACT'},'head_repository':{'full_name':'teslaeco/WORLDIFACT'}}

    def __enter__(self):return self
    def __exit__(self,*args):return self.stack.__exit__(*args)
    def close(self):self.stack.close()
    def git(self,*args):return subprocess.check_output(['git',*args],cwd=self.root,text=True,stderr=subprocess.DEVNULL).strip()
    def records(self):return gpu.read_records(self.store)
    def chain(self):return gpu.validate_gpu_resume_receipts(self.records(),self.cfg,root=self.root)
    def planner_chain(self):return self.planner.chain()
    def authorize(self,environment=None,prior_run=None):
        return gpu.authorize_gpu_resume(self.store,self.cfg,environment or self.environment,
            self.prior_run if prior_run is None else prior_run,root=self.root,wall=lambda:NOW)
    def run(self,api=None,environment=None,prior_run=None):
        api=api or Provider(self.store,self.cfg);clock=Clock()
        return worker.execute(self.store,self.cfg,api,environment or self.environment,root=self.root,
            gpu_resume_prior_run=self.prior_run if prior_run is None else prior_run,
            clock=clock,wall=lambda:NOW,sleep=clock.sleep,state_path=self.root/'state.json')


class GPUResumeTests(unittest.TestCase):
    def setUp(self):self.f=GPUResumeFixture();self.addCleanup(self.f.close)
    def assert_saved_planner_unchanged(self):
        for name,raw in self.f.original.items():self.assertEqual(self.f.store.values[prep.prefix()+name],raw)

    def test_one_gpu_only_continuation_reuses_completed_plan_and_keeps_exact_worker_contract(self):
        api=Provider(self.f.store,self.f.cfg);before_writes=list(self.f.store.writes)
        with patch.object(prep,'openai',side_effect=AssertionError('GPU-only lane attempted OpenAI')):
            result=self.f.run(api)
        self.assertEqual(result['status'],'EXPORTED_REVIEW_REQUIRED')
        self.assertEqual(api.count('POST','/serverless'),1);self.assertEqual(api.count('POST','/run'),1)
        self.assertTrue(result['cleanup']['deleted']);self.assertEqual(api.count('DELETE','h100_owned_fixture'),1)
        self.assertEqual(api.created['gpu']['pools'],['ADA_80_PRO'])
        self.assertNotIn('OPENAI_API_KEY',api.created['env'])
        job=api.submission['input'];saved=json.loads(self.f.original['prepared-job.json'])
        self.assertEqual(set(job),{'revision','jobId','scope','reference','mask','planner','plan','settings','printProfile','budget'})
        self.assertEqual({k:v for k,v in job.items() if k!='budget'},{k:v for k,v in saved.items() if k!='budget'})
        self.assertEqual(result['gpuResume'],self.f.chain());self.assertEqual(result['plannerResume'],self.f.planner_chain())
        self.assertEqual(result['gpuResume']['astraCallsAdded'],0)
        claim=prep.read_json(self.f.store,prep.prefix()+'operator-run-claim.json')
        self.assertEqual(claim['gpuResume'],result['gpuResume']);self.assertEqual(claim['githubRunId'],self.f.env['GITHUB_RUN_ID'])
        self.assertEqual(result['gpuResume']['priorExecutionRunId'],gpu.PRIOR_RUN)
        self.assertEqual(result['gpu']['rateMicroUsdPerSecond'],1331)
        self.assertLessEqual(result['gpu']['modeledExposureMicroUsd'],4000000)
        self.assert_saved_planner_unchanged()
        self.assertTrue(all('astra' not in name and not name.endswith('prepared-job.json')
            for name in self.f.store.writes[len(before_writes):]))
        calls=list(api.calls)
        with self.assertRaisesRegex(prep.Refused,'H100_JOB_ALREADY_CONSUMED_RECONCILE_ONLY'):self.f.run(api)
        self.assertEqual(api.calls,calls)

    def test_different_planner_run_without_explicit_gpu_mode_still_refuses(self):
        api=Provider(self.f.store,self.f.cfg)
        with patch.object(worker,'select_planner_response',lambda store,cfg:prep.select_planner_response(store,cfg,root=self.f.root)):
            with self.assertRaisesRegex(prep.Refused,'ASTRA_REPAIR_WORKFLOW_RUN_CHANGED'):
                worker.execute(self.f.store,self.f.cfg,api,self.f.env,wall=lambda:NOW)
        self.assertEqual(api.calls,[])

    def test_every_raw_planner_receipt_is_bound_before_any_provider_call(self):
        for name in gpu.RECORD_NAMES:
            key=prep.prefix()+name;raw=self.f.store.values[key];self.f.store.values[key]=raw+b' '
            api=Provider(self.f.store,self.f.cfg)
            with self.subTest(name=name),self.assertRaises(prep.Refused):self.f.run(api)
            self.assertEqual(api.calls,[]);self.f.store.values[key]=raw
        self.assert_saved_planner_unchanged()

    def test_marker_cannot_substitute_prior_run_source_image_pool_or_receipt(self):
        mutations={'priorExecutionRunId':planner.PRIOR_RUN,'priorExecutionSourceCommit':'f'*40,
            'sourceManifestSha256':'f'*64,'reviewManifestSha256':'f'*64,
            'image':'ghcr.io/teslaeco/worldifact-runpod3d@sha256:'+'f'*64,
            'imageReceiptSha256':'f'*64,'plannerResumeActivationSha256':'f'*64,
            'priorRepairDispatchClaimSha256':'f'*64,'priorRepairResponseSha256':'f'*64,
            'priorAstraReviewSha256':'f'*64,'priorPreparedJobSha256':'f'*64,
            'gpuPool':'HOPPER_80','enabled':False,'schemaVersion':True}
        original=self.f.marker_path.read_bytes()
        for field,value in mutations.items():
            marker={**self.f.marker,field:value};self.f.marker_path.write_text(json.dumps(marker))
            with self.subTest(field=field),self.assertRaises(prep.Refused):self.f.chain()
        self.f.marker_path.write_bytes(original)

    def test_all_gpu_claims_proofs_and_result_even_null_bytes_refuse_admission(self):
        for name in gpu.GPU_CLAIMS:
            key=prep.prefix()+name;self.f.store.values[key]=b'null';api=Provider(self.f.store,self.f.cfg)
            with self.subTest(name=name),self.assertRaisesRegex(prep.Refused,'H100_JOB_ALREADY_CONSUMED_RECONCILE_ONLY'):
                self.f.run(api)
            self.assertEqual(api.calls,[]);del self.f.store.values[key]
        self.assert_saved_planner_unchanged()

    def test_pure_receipt_validation_remains_available_after_gpu_claims_exist(self):
        before=self.f.chain()
        for name in gpu.GPU_CLAIMS:self.f.store.values[prep.prefix()+name]=b'{"fixture":"already executed"}'
        self.assertEqual(self.f.chain(),before)
        effective=copy.deepcopy(self.f.cfg);effective['image']=None;effective.pop('imageReceiptSha256')
        self.assertEqual(gpu.validate_gpu_resume_receipts(self.f.records(),effective,root=self.f.root),before)

    def test_prior_workflow_metadata_requires_exact_terminal_first_main_push(self):
        mutations={'id':int(planner.PRIOR_RUN),'head_sha':'f'*40,'head_branch':'feature','event':'workflow_dispatch',
            'run_attempt':2,'status':'in_progress','conclusion':'success','path':'.github/workflows/h100-print-execute-once.yml',
            'repository':{'full_name':'other/WORLDIFACT'},'head_repository':{'full_name':'other/WORLDIFACT'}}
        for field,value in mutations.items():
            api=Provider(self.f.store,self.f.cfg)
            with self.subTest(field=field),self.assertRaisesRegex(prep.Refused,'GPU_RESUME_PRIOR_FAILED_RUN_REQUIRED'):
                self.f.run(api,prior_run={**self.f.prior_run,field:value})
            self.assertEqual(api.calls,[])

    def test_new_marker_gate_rejects_rerun_changed_checkout_and_existing_activation(self):
        self.f.authorize()
        for field,value in (('GITHUB_RUN_ATTEMPT','2'),('GITHUB_RUN_ID',gpu.PRIOR_RUN),
                ('GITHUB_EVENT_NAME','workflow_dispatch'),('GITHUB_SHA','f'*40)):
            with self.subTest(field=field),self.assertRaises(prep.Refused):
                self.f.authorize(environment={**self.f.env,field:value})
        self.f.event_path.write_text(json.dumps({'before':self.f.after,'after':self.f.after}))
        with self.assertRaisesRegex(prep.Refused,'GPU_RESUME_ACTIVATION_ALREADY_EXISTED'):self.f.authorize()

    def test_known_bad_pool_and_excessive_fresh_price_cannot_create_endpoint(self):
        for field,value in (('pool','HOPPER_80'),('price',6),('memory',48),('name','NVIDIA H200')):
            api=Provider(self.f.store,self.f.cfg);setattr(api,field,value)
            with self.subTest(field=field),self.assertRaisesRegex(prep.Refused,'H100_80GB_POOL_PRICE_OR_AVAILABILITY_NOT_CONFIRMED'):
                self.f.run(api)
            self.assertEqual(api.count('POST','/serverless'),0)
            self.assertNotIn(prep.prefix()+'operator-run-claim.json',self.f.store.values)
        self.assert_saved_planner_unchanged()

    def test_changed_source_or_profile_refuses_before_provider_or_planner_io(self):
        api=Provider(self.f.store,self.f.cfg);key=prep.prefix()+'reference.png';raw=self.f.store.values[key]
        self.f.store.values[key]=raw+b'changed'
        with self.assertRaisesRegex(prep.Refused,'SOURCE_BYTES_CHANGED'):self.f.run(api)
        self.f.store.values[key]=raw;self.f.cfg['printProfile']['minWallMm']=1.8
        with self.assertRaises(prep.Refused):self.f.run(api)
        self.assertEqual(api.calls,[])

    def test_missing_or_ambiguous_saved_completed_response_can_never_request_astra(self):
        key=prep.prefix()+planner.REPAIR_RESPONSE;del self.f.store.values[key]
        api=Provider(self.f.store,self.f.cfg)
        with patch.object(prep,'openai',side_effect=AssertionError('Astra must not be called')):
            with self.assertRaises(prep.Refused):self.f.run(api)
        self.assertEqual(api.calls,[])


if __name__=='__main__':unittest.main(verbosity=2)
