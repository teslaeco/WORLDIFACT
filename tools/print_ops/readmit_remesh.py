"""Admit a dependency-fixed first paid submission only after proven pre-provider failure."""
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tools/runpod_worker'))
from storage import S3Store,digest
from tools.print_ops.execute_remesh import SPEC,RUN,prefix,read_json,require
MARKER=ROOT/'ops/OVERNIGHT_DECODER_REMESH_ADMISSION_FIX_20261019.json'
FAILED_RUN=39175580032
FAILED_COMMIT='31d61fd357670ec212eebf1845ecb4adf520b1c1'
FAILED_JOB=117817435366

def validate_github(run,jobs):
    require(run.get('id')==FAILED_RUN and run.get('head_sha')==FAILED_COMMIT
        and run.get('conclusion')=='failure' and run.get('status')=='completed'
        and run.get('run_attempt')==1 and run.get('event')=='push'
        and run.get('path')=='.github/workflows/overnight-decoder-execute.yml'
        and run.get('head_branch')=='codex/robot-four-view-adapter'
        and run.get('repository',{}).get('full_name')=='teslaeco/WORLDIFACT'
        and run.get('head_repository',{}).get('full_name')=='teslaeco/WORLDIFACT',
        'PRE_PROVIDER_FAILURE_IDENTITY_REQUIRED')
    execute=[j for j in jobs.get('jobs',[]) if j.get('id')==FAILED_JOB and j.get('name')=='execute']
    require(len(execute)==1 and execute[0].get('conclusion')=='failure','FAILED_ADMISSION_JOB_REQUIRED')
    steps={s['name']:s for s in execute[0]['steps']}
    require(steps.get('Require new activation and test paid lifecycle before accessing provider',{}).get('conclusion')=='failure'
        and steps.get('Verify successful source-bound CPU build and input admission',{}).get('conclusion')=='skipped'
        and steps.get('Execute one bounded request and remove the task endpoint',{}).get('conclusion')=='skipped',
        'PAID_EXECUTION_MUST_HAVE_BEEN_SKIPPED')
    cleanup=[j for j in jobs['jobs'] if j.get('name')=='cleanup']
    require(len(cleanup)==1 and cleanup[0].get('conclusion')=='success','PRIOR_ADMISSION_CLEANUP_REQUIRED')

def validate_storage(store,spec):
    p=prefix(spec)
    for name in ('operator-run-claim.json','operator-dispatch-claim.json','operator-endpoint.json',
                 'operator-provider-job.json','operator-execution.json','operator-cleanup.json',
                 'claim.json','result.json','failure.json'):
        require(read_json(store,p+name) is None,'EXISTING_ATTEMPT_NO_READMISSION')
    cleanup=read_json(store,p+'independent-cleanup.json')
    require(isinstance(cleanup,dict) and cleanup.get('deleted') is True
        and cleanup.get('alreadyAbsent') is True and cleanup.get('jobId')==spec['jobId'],
        'PRE_PROVIDER_RESOURCE_ABSENCE_REQUIRED')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);parser.add_argument('--jobs',required=True)
    args=parser.parse_args()
    marker=json.loads(MARKER.read_bytes())
    require(marker=={'id':'overnight-remesh-dependency-admission-v1','failedRunId':FAILED_RUN,
        'failedCommit':FAILED_COMMIT,'failedExecutionJobId':FAILED_JOB,'originalActivationSha256':digest(RUN),
        'reason':'CPU_GRAPH_ENGINE_DEPENDENCY_MISSING_BEFORE_PROVIDER_STEP','automaticPaidRetryAllowed':False},
        'EXACT_DEPENDENCY_READMISSION_REQUIRED')
    validate_github(json.loads(Path(args.run).read_bytes()),json.loads(Path(args.jobs).read_bytes()))
    validate_storage(S3Store.from_env(),json.loads(SPEC.read_bytes()))
    print('PRE_PROVIDER_FAILURE_CONFIRMED_NO_PRIOR_PAID_CLAIM')
