"""Offline terminal-result recovery; synthetic bytes, no paid or provider API.

No real model output, encrypted reasoning or customer source pixels are fixtures.
The real fixed hashes are replaced only inside each isolated synthetic test.
"""
from contextlib import ExitStack
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests'))
from tools.runpod_h100_print import prepare as prep, resume_planner as resume, execute as worker, collect
from test_h100_print_execution import configuration, ENV, NOW, Provider, Clock
from test_h100_print_collect import ReadOnlyClient


class PlannerResumeFixture:
    """Reusable real CPU validator fixture for publisher/collector regressions."""
    def __init__(self):
        self.stack=ExitStack();self.root=Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.cfg,self.store=configuration()
        self.cfg.update(image=resume.FIXED_IMAGE,imageReceiptSha256=resume.FIXED_IMAGE_PROOF)
        self.environment=dict(ENV);self.calls=[];self.response_timeouts=[];self.tokens=2000;self.output_tokens=1200
        self.ambiguous=False;self.status='completed';self.mutate=None
        self.plan={'subject':'robot','description':'OFFLINE armored robot fixture.',
            'preserve':['OFFLINE asymmetric armor','OFFLINE closed structural joints'],
            'unseenSurfaces':'OFFLINE unobserved details remain uncertain.','makeStatus':'NOT_VALIDATED'}
        def original_api(path,body):
            if path.endswith('input_tokens'):return {'input_tokens':4284}
            return {'id':'resp_OFFLINE_TERMINAL_ORIGINAL','model':'gpt-6-astra','status':'incomplete',
                'incomplete_details':{'reason':'max_output_tokens'},'max_output_tokens':body['max_output_tokens'],
                'usage':{'input_tokens':4284,'output_tokens':6000,'total_tokens':10284},
                'output':[{'type':'reasoning','encrypted_content':'OFFLINE_NEVER_RESUBMIT_SENTINEL'},
                    {'type':'message','status':'incomplete','content':[{'type':'output_text','text':'{"preserve":["OFFLINE_TRUNCATED'}]}]}
        try:
            prep.prepare(self.store,self.cfg,{**ENV,'GITHUB_RUN_ID':resume.PRIOR_RUN},wall=lambda:NOW,api=original_api)
        except prep.Refused as error:
            if str(error)!='PLANNER_FAILED_NO_RETRY':raise
        else:raise AssertionError('Synthetic original did not stop before GPU admission')
        self.original={name:self.store.values[prep.prefix()+name] for name in ('astra-dispatch-claim.json','astra-response.json')}
        marker=json.loads((ROOT/resume.MARKER).read_bytes())
        marker.update(priorDispatchClaimSha256=resume.digest(self.original['astra-dispatch-claim.json']),
            priorResponseSha256=resume.digest(self.original['astra-response.json']),priorResponseId='resp_OFFLINE_TERMINAL_ORIGINAL')
        self.stack.enter_context(patch.multiple(resume,PRIOR_CLAIM_SHA256=marker['priorDispatchClaimSha256'],
            PRIOR_RESPONSE_SHA256=marker['priorResponseSha256'],PRIOR_RESPONSE_ID=marker['priorResponseId']))
        marker_path=self.root/resume.MARKER;marker_path.parent.mkdir(parents=True)
        marker_path.write_text(json.dumps(marker))
        prompt_path=self.root/resume.PROMPT;prompt_path.parent.mkdir(parents=True)
        prompt_path.write_bytes((ROOT/resume.PROMPT).read_bytes())

    def __enter__(self):return self
    def __exit__(self,*args):return self.stack.__exit__(*args)
    def close(self):self.stack.close()
    def records(self):return resume.read_records(self.store)
    def api(self,path,body,*,response_timeout_seconds=300):
        self.calls.append((path,copy.deepcopy(body)))
        if path.endswith('input_tokens'):return {'input_tokens':self.tokens}
        self.response_timeouts.append(response_timeout_seconds)
        if self.ambiguous:raise OSError('OFFLINE_AMBIGUOUS_NO_SECRET_EXPOSURE')
        value={'id':'resp_OFFLINE_REPAIR_COMPLETION','model':'gpt-6-astra','status':self.status,
            'max_output_tokens':body['max_output_tokens'],'service_tier':'ultrafast',
            'usage':{'input_tokens':self.tokens,'output_tokens':self.output_tokens,'total_tokens':self.tokens+self.output_tokens},
            'output':[{'type':'message','status':self.status,'content':[{'type':'output_text','text':json.dumps(self.plan)}]}]}
        if self.status=='incomplete':value['incomplete_details']={'reason':'max_output_tokens'}
        if self.mutate:self.mutate(value)
        return value
    def complete(self):
        return resume.prepare_resume(self.store,self.cfg,self.environment,root=self.root,wall=lambda:NOW,api=self.api)
    def chain(self,**kwargs):return resume.validate_resume_receipts(self.records(),self.cfg,root=self.root,**kwargs)


class PlannerResumeTests(unittest.TestCase):
    def setUp(self):
        self.f=PlannerResumeFixture();self.addCleanup(self.f.close)
    def assert_original_unchanged(self):
        for name,raw in self.f.original.items():self.assertEqual(self.f.store.values[prep.prefix()+name],raw)
    def test_one_compact_source_only_completion_fits_remaining_combined_budget(self):
        job=self.f.complete();calls=self.f.calls
        self.assertEqual([path for path,_ in calls],['/responses/input_tokens','/responses'])
        counted,paid=(body for _,body in calls)
        self.assertEqual(counted['input'],paid['input']);self.assertEqual(counted['text'],paid['text'])
        self.assertEqual(counted['instructions'],paid['instructions'])
        content=paid['input'][0]['content']
        self.assertEqual([item['type'] for item in content],['input_text','input_image'])
        self.assertEqual(paid['reasoning'],{'effort':'high'});self.assertFalse(paid['store'])
        self.assertEqual(paid['service_tier'],'ultrafast');self.assertEqual(self.f.response_timeouts,[600])
        self.assertNotIn('previous_response_id',paid)
        self.assertNotIn('OFFLINE_NEVER_RESUBMIT_SENTINEL',json.dumps(paid))
        self.assertNotIn('OFFLINE_TRUNCATED',json.dumps(paid))
        self.assertEqual(paid['text']['format']['schema']['properties']['preserve']['maxItems'],4)
        self.assertEqual(paid['text']['format']['schema']['properties']['preserve']['items']['maxLength'],120)
        self.assertEqual(paid['max_output_tokens'],12000)
        chain=self.f.chain();self.assertEqual(chain['priorConservativeMicroUsd'],535680)
        self.assertEqual(chain['combinedConservativeMicroUsd'],1045680)
        self.assertEqual(chain['combinedModeledMaximumMicroUsd'],4295280)
        self.assertEqual(chain['astraSpeedPolicy'],resume.SPEED_POLICY)
        self.assertEqual(chain['requestedServiceTier'],'ultrafast')
        self.assertEqual(chain['observedServiceTier'],'ultrafast');self.assertTrue(chain['ultrafastObserved'])
        self.assertEqual(len(chain['attempts']),2)
        self.assertEqual([item['modeledInputMicroUsdPerToken'] for item in chain['attempts']],[20,75])
        self.assertEqual([item['modeledOutputMicroUsdPerToken'] for item in chain['attempts']],[75,300])
        self.assertEqual(job['planner']['responseId'],chain['repairResponseId'])
        self.assertEqual(set(job),{'revision','jobId','scope','reference','mask','planner','plan','settings','budget','printProfile'})
        self.assertEqual(set(job['planner']),{'model','responseId','referenceSha256'})
        review=prep.read_json(self.f.store,prep.prefix()+'astra-review-receipt.json')
        self.assertEqual(review['plannerResume'],chain);self.assertEqual(review['githubRunId'],ENV['GITHUB_RUN_ID'])
        self.assert_original_unchanged()
    def test_successful_saved_completion_is_recovered_without_another_api_call(self):
        first=self.f.complete();before=copy.deepcopy(self.f.store.values)
        self.assertEqual(self.f.complete(),first);self.assertEqual(len(self.f.calls),2)
        self.assertEqual(self.f.store.values,before);self.assert_original_unchanged()
    def test_ambiguous_paid_call_keeps_claim_and_cannot_count_or_pay_again(self):
        self.f.ambiguous=True
        with self.assertRaises(OSError):self.f.complete()
        self.assertIn(prep.prefix()+resume.REPAIR_CLAIM,self.f.store.values)
        self.assertNotIn(prep.prefix()+resume.REPAIR_RESPONSE,self.f.store.values)
        with self.assertRaisesRegex(prep.Refused,'ASTRA_REPAIR_RESULT_UNKNOWN_NO_PAID_RETRY'):self.f.complete()
        self.assertEqual(len(self.f.calls),2)
        chain=self.f.chain(allow_incomplete=True)
        self.assertEqual(chain['repairStatus'],'UNKNOWN_NO_PAID_RETRY')
        self.assertIsNone(chain['combinedConservativeMicroUsd']);self.assert_original_unchanged()
    def test_second_incomplete_is_saved_and_refused_without_repeat_or_prepared_job(self):
        self.f.status='incomplete'
        for _ in range(2):
            with self.assertRaisesRegex(prep.Refused,'ASTRA_REPAIR_NOT_COMPLETED_NO_RETRY'):self.f.complete()
        self.assertEqual(len(self.f.calls),2)
        self.assertEqual(self.f.chain(allow_incomplete=True)['repairStatus'],'incomplete')
        self.assertNotIn(prep.prefix()+'prepared-job.json',self.f.store.values)
        self.assertNotIn(prep.prefix()+'astra-review-receipt.json',self.f.store.values)
        self.assert_original_unchanged()
    def test_any_original_receipt_byte_change_refuses_before_api(self):
        for name in self.f.original:
            self.f.store.values[prep.prefix()+name]+=b'\n'
            with self.subTest(name=name),self.assertRaisesRegex(prep.Refused,'ASTRA_RESUME_ORIGINAL_BYTES_CHANGED'):
                self.f.complete()
            self.f.store.values[prep.prefix()+name]=self.f.original[name]
        self.assertEqual(self.f.calls,[])
    def test_changed_image_source_profile_or_marker_refuses_before_api(self):
        key=prep.prefix()+'mask.png';raw=self.f.store.values[key];self.f.store.values[key]+=b'changed'
        with self.assertRaisesRegex(prep.Refused,'SOURCE_BYTES_CHANGED'):self.f.complete()
        self.f.store.values[key]=raw
        self.f.cfg['printProfile']['minWallMm']=1.8
        with self.assertRaisesRegex(prep.Refused,'H100_REVIEWED_PRINT_PROFILE_REQUIRED'):self.f.complete()
        self.f.cfg['printProfile']['minWallMm']=2.5
        marker=self.f.root/resume.MARKER;value=json.loads(marker.read_bytes());value['imageReceiptSha256']='0'*64
        marker.write_text(json.dumps(value))
        with self.assertRaisesRegex(prep.Refused,'ASTRA_RESUME_SOURCE_IMAGE_CHANGED'):self.f.complete()
        self.assertEqual(self.f.calls,[])
    def test_every_gpu_claim_prevents_another_planner_or_dispatch_attempt(self):
        for name in resume.GPU_CLAIMS:
            self.f.store.values[prep.prefix()+name]=b'{}'
            with self.subTest(name=name),self.assertRaisesRegex(prep.Refused,'ASTRA_REPAIR_GPU_ALREADY_CLAIMED'):
                self.f.complete()
            self.f.store.values.pop(prep.prefix()+name)
        self.assertEqual(self.f.calls,[])
    def test_invalid_or_excessive_input_count_never_creates_repair_claim(self):
        for tokens in (0,True,4097,2000.0,None):
            self.f.tokens=tokens
            with self.subTest(tokens=tokens),self.assertRaisesRegex(prep.Refused,'ASTRA_REPAIR_INPUT_TOKEN_LIMIT'):
                self.f.complete()
        self.assertTrue(all(path.endswith('input_tokens') for path,_ in self.f.calls))
        self.assertNotIn(prep.prefix()+resume.REPAIR_CLAIM,self.f.store.values)
        self.assertEqual(resume.repair_budget(4096,535680)['maxOutputTokens'],12000)
        self.assertEqual(resume.repair_budget(4096,535680)['reservedInputTokens'],4224)
        self.assertEqual(resume.repair_budget(4096,535680)['combinedModeledMaximumMicroUsd'],4452480)
        with self.assertRaisesRegex(prep.Refused,'ASTRA_REPAIR_REMAINING_BUDGET_INSUFFICIENT'):
            resume.repair_budget(4096,4999999)
    def test_speed_policy_and_claim_cannot_silently_change_price_or_authorization(self):
        path=self.f.root/resume.MARKER;raw=path.read_bytes()
        for key,value in (('serviceTier','default'),('maxOutputTokens',12001),('totalModeledMicroUsd',5000001),
                ('inputMicroUsdPerToken',20),('outputMicroUsdPerToken',75),('responseTimeoutSeconds',601),
                ('approvedAt','2026-10-17T00:00:00Z')):
            marker=json.loads(raw);marker['astraSpeedPolicy'][key]=value;path.write_text(json.dumps(marker))
            with self.subTest(key=key),self.assertRaisesRegex(prep.Refused,'ASTRA_SPEED_POLICY_CHANGED'):
                self.f.complete()
        self.assertEqual(self.f.calls,[]);path.write_bytes(raw)
        self.f.complete();key=prep.prefix()+resume.REPAIR_CLAIM
        claim=json.loads(self.f.store.values[key]);claim['requestedServiceTier']='default'
        self.f.store.values[key]=json.dumps(claim).encode()
        with self.assertRaisesRegex(prep.Refused,'ASTRA_REPAIR_CLAIM_BINDING_CHANGED'):self.f.chain()
    def test_observed_downgrade_or_missing_tier_is_recorded_without_false_ultrafast_claim(self):
        self.f.complete();key=prep.prefix()+resume.REPAIR_RESPONSE;raw=self.f.store.values[key]
        for observed in ('default','priority',None,'UNRECOGNIZED_PROVIDER_VALUE'):
            response=json.loads(raw)
            if observed is None:response.pop('service_tier')
            else:response['service_tier']=observed
            self.f.store.values[key]=json.dumps(response).encode()
            chain=self.f.chain()
            self.assertEqual(chain['requestedServiceTier'],'ultrafast')
            self.assertEqual(chain['observedServiceTier'],observed if observed in resume.SERVICE_TIERS else 'unknown')
            self.assertFalse(chain['ultrafastObserved'])
            self.assertEqual(chain['combinedConservativeMicroUsd'],1045680)
        self.f.store.values[key]=raw
    def test_http_response_timeout_is_opt_in_bounded_and_does_not_change_token_counter(self):
        opener=Mock()
        opener.open.side_effect=lambda request,timeout:io.BytesIO(b'{"offline":true}')
        with patch.dict(os.environ,{'OPENAI_API_KEY':'OFFLINE_TEST_NOT_A_CREDENTIAL'}),\
                patch.object(prep.urllib.request,'build_opener',return_value=opener):
            prep.openai('/responses',{})
            prep.openai('/responses',{},response_timeout_seconds=600)
            prep.openai('/responses/input_tokens',{},response_timeout_seconds=600)
            self.assertEqual([call.kwargs['timeout'] for call in opener.open.call_args_list],[300,600,60])
            for timeout in (0,601,True,600.0):
                with self.subTest(timeout=timeout),self.assertRaisesRegex(prep.Refused,'ASTRA_RESPONSE_TIMEOUT_LIMIT'):
                    prep.openai('/responses',{},response_timeout_seconds=timeout)
            self.assertEqual(opener.open.call_count,3)
    def test_actual_usage_above_reserved_input_cannot_reach_gpu(self):
        self.f.mutate=lambda value:value.update(usage={'input_tokens':2129,'output_tokens':1200,'total_tokens':3329})
        for _ in range(2):
            with self.assertRaisesRegex(prep.Refused,'ASTRA_RESUME_PROVIDER_USAGE_INVALID'):self.f.complete()
        self.assertEqual(len(self.f.calls),2)
        self.assertIn(prep.prefix()+resume.REPAIR_RESPONSE,self.f.store.values)
        self.assertNotIn(prep.prefix()+'prepared-job.json',self.f.store.values)
    def test_compact_schema_limits_are_checked_on_saved_complete_response(self):
        self.f.complete();key=prep.prefix()+resume.REPAIR_RESPONSE;raw=self.f.store.values[key]
        for field,value in (('description','x'*401),('unseenSurfaces','x'*241),
                ('preserve',['x']*5),('preserve',['x'*121])):
            response=json.loads(raw);plan={**self.f.plan,field:value}
            response['output'][0]['content'][0]['text']=json.dumps(plan)
            self.f.store.values[key]=json.dumps(response).encode()
            with self.subTest(field=field),self.assertRaisesRegex(prep.Refused,'ASTRA_REPAIR_COMPACT_OUTPUT_REQUIRED'):
                self.f.chain()
        self.f.store.values[key]=raw
    def test_selector_dispatches_exact_prepared_response_once_and_records_both_attempts(self):
        self.f.complete();api=Provider(self.f.store,self.f.cfg);clock=Clock()
        with patch.object(worker,'select_planner_response',lambda store,cfg:prep.select_planner_response(store,cfg,root=self.f.root)):
            with self.assertRaisesRegex(prep.Refused,'ASTRA_REPAIR_WORKFLOW_RUN_CHANGED'):
                worker.execute(self.f.store,self.f.cfg,api,{**ENV,'GITHUB_RUN_ID':'111222333'},
                    clock=clock,wall=lambda:NOW,sleep=clock.sleep,state_path=self.f.root/'state.json')
            self.assertEqual(api.calls,[])
            result=worker.execute(self.f.store,self.f.cfg,api,ENV,clock=clock,wall=lambda:NOW,sleep=clock.sleep,
                state_path=self.f.root/'state.json')
        self.assertEqual(result['status'],'EXPORTED_REVIEW_REQUIRED')
        self.assertEqual(api.count('POST','/run'),1);self.assertTrue(result['cleanup']['deleted'])
        self.assertEqual(api.submission['input']['planner']['responseId'],'resp_OFFLINE_REPAIR_COMPLETION')
        self.assertEqual(result['plannerResume'],self.f.chain())
        claim=prep.read_json(self.f.store,prep.prefix()+'operator-run-claim.json')
        self.assertEqual(claim['plannerResume'],result['plannerResume']);self.assert_original_unchanged()
    def test_collector_preserves_second_incomplete_receipts_with_real_chain_validation(self):
        self.f.status='incomplete'
        with self.assertRaises(prep.Refused):self.f.complete()
        objects={key[len(prep.prefix()):]:(raw,'application/json',{}) for key,raw in self.f.store.values.items()}
        inspection=collect.inspect_receipts(ReadOnlyClient(objects),collect.STORAGE_BUCKET,self.f.cfg,root=self.f.root)
        self.assertEqual(inspection['state'],'NOT_DISPATCHED')
        self.assertEqual(inspection['plannerResume']['repairStatus'],'incomplete')
        for name in resume.RECORD_NAMES:
            self.assertEqual(inspection['privateReceipts']['receipts/'+name],self.f.store.values[prep.prefix()+name])
    def test_prior_github_run_requires_known_first_failed_main_push(self):
        marker=resume.resume_config(self.f.cfg,self.f.root)
        run={'id':int(resume.PRIOR_RUN),'head_sha':resume.PRIOR_SOURCE,'head_branch':'main','event':'push','run_attempt':1,
            'status':'completed','conclusion':'failure','path':'.github/workflows/h100-print-execute-once.yml',
            'repository':{'full_name':'teslaeco/WORLDIFACT'},'head_repository':{'full_name':'teslaeco/WORLDIFACT'}}
        resume.verify_prior_run(run,marker)
        for key,value in (('conclusion','success'),('head_sha','0'*40),('run_attempt',2),
                ('event','workflow_dispatch'),('head_repository',{'full_name':'other/repo'})):
            with self.subTest(key=key),self.assertRaisesRegex(prep.Refused,'ASTRA_RESUME_PRIOR_FAILED_RUN_REQUIRED'):
                resume.verify_prior_run({**run,key:value},marker)
    def test_resume_gate_requires_new_marker_and_exact_checkout(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            def git(*args):return subprocess.check_output(['git',*args],cwd=root,text=True,stderr=subprocess.DEVNULL).strip()
            git('init');git('config','user.name','Offline Test');git('config','user.email','offline@example.invalid')
            (root/'base.txt').write_text('OFFLINE\n');git('add','base.txt');git('commit','-m','base')
            before=git('rev-parse','HEAD');marker=root/resume.MARKER;marker.parent.mkdir();marker.write_text('{}')
            git('add',resume.MARKER);git('commit','-m','activate');after=git('rev-parse','HEAD')
            event=root/'event.json';event.write_text(json.dumps({'before':before,'after':after}))
            env={**ENV,'GITHUB_SHA':after,'GITHUB_EVENT_PATH':str(event)}
            resume.new_resume_push(env,root)
            marker.write_text('{"changed":true}');git('add',resume.MARKER);git('commit','-m','change')
            with self.assertRaisesRegex(prep.Refused,'ASTRA_RESUME_CHECKOUT_CHANGED'):resume.new_resume_push(env,root)
            env['GITHUB_SHA']=git('rev-parse','HEAD');event.write_text(json.dumps({'before':after,'after':env['GITHUB_SHA']}))
            with self.assertRaisesRegex(prep.Refused,'ASTRA_RESUME_ACTIVATION_ALREADY_EXISTED'):resume.new_resume_push(env,root)


if __name__=='__main__':unittest.main()
