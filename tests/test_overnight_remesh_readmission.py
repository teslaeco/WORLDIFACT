"""A proved pre-provider setup failure may proceed once; unknown paid states may not."""
import copy,json,tempfile,unittest
from pathlib import Path
from tools.print_ops import readmit_remesh as r
from tools.print_ops import collect_remesh as c
from tools.runpod_owner_v3.execute import Refused
class Store:
    def __init__(self,values):self.values=values
    def read(self,key,limit):
        value=self.values.get(key)
        return None if value is None else json.dumps(value).encode()
class Readmission(unittest.TestCase):
    def setUp(self):
        self.spec=json.loads(r.SPEC.read_bytes());self.p=r.prefix(self.spec)
        self.run={'id':r.FAILED_RUN,'head_sha':r.FAILED_COMMIT,'conclusion':'failure','status':'completed',
            'run_attempt':1,'event':'push','path':'.github/workflows/overnight-decoder-execute.yml',
            'head_branch':'codex/robot-four-view-adapter','repository':{'full_name':'teslaeco/WORLDIFACT'},
            'head_repository':{'full_name':'teslaeco/WORLDIFACT'}}
        self.jobs={'jobs':[{'id':r.FAILED_JOB,'name':'execute','conclusion':'failure','steps':[
            {'name':'Require new activation and test paid lifecycle before accessing provider','conclusion':'failure'},
            {'name':'Verify successful source-bound CPU build and input admission','conclusion':'skipped'},
            {'name':'Execute one bounded request and remove the task endpoint','conclusion':'skipped'}]},
            {'name':'cleanup','conclusion':'success'}]}
        self.values={self.p+'independent-cleanup.json':{'deleted':True,'alreadyAbsent':True,'jobId':self.spec['jobId']}}
    def test_only_confirmed_pre_provider_failure_can_proceed(self):
        r.validate_github(self.run,self.jobs);r.validate_storage(Store(self.values),self.spec)
    def test_started_or_unknown_provider_step_blocks_readmission(self):
        for state in ('success','failure','cancelled',None):
            with self.subTest(state=state):
                value=copy.deepcopy(self.jobs);value['jobs'][0]['steps'][2]['conclusion']=state
                with self.assertRaisesRegex(Refused,'PAID_EXECUTION_MUST_HAVE_BEEN_SKIPPED'):r.validate_github(self.run,value)
    def test_changed_run_identity_cannot_supply_skip_proof(self):
        for field,value in [('id',r.FAILED_RUN+1),('head_sha','0'*40),('status','in_progress'),('run_attempt',2)]:
            with self.subTest(field=field),self.assertRaises(Refused):r.validate_github({**self.run,field:value},self.jobs)
    def test_any_attempt_checkpoint_blocks_second_paid_submission(self):
        for name in ('operator-run-claim.json','operator-dispatch-claim.json','operator-provider-job.json','claim.json','result.json'):
            with self.subTest(name=name),self.assertRaisesRegex(Refused,'EXISTING_ATTEMPT_NO_READMISSION'):
                r.validate_storage(Store({**self.values,self.p+name:{'existing':True}}),self.spec)
    def test_absence_proof_cannot_be_a_deleted_previously_running_endpoint(self):
        self.values[self.p+'independent-cleanup.json'].pop('alreadyAbsent')
        with self.assertRaisesRegex(Refused,'PRE_PROVIDER_RESOURCE_ABSENCE_REQUIRED'):r.validate_storage(Store(self.values),self.spec)
    def test_stale_cleanup_cannot_qualify_current_collection(self):
        with tempfile.TemporaryDirectory() as temp,self.assertRaisesRegex(c.CollectionError,'CURRENT_RUN_INDEPENDENT_CLEANUP_REQUIRED'):
            c.collect(Store(self.values),self.spec,'unused',Path(temp)/'output',expected_run_id='39175599999')
if __name__=='__main__':unittest.main()
