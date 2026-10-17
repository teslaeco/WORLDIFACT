"""One GPU-only continuation of the completed, immutable Astra review.

The previous H100 admission stopped before a creation claim. This module has
no OpenAI request path and never changes any planner receipt or worker job.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from tools.runpod_h100_print import prepare as prep, resume_planner as planner

Refused=prep.Refused
require=prep.require
MARKER='ops/RUNPOD_H100_PRINT_GPU_RESUME_20261017.json'
PRIOR_RUN='39067658200'
PRIOR_SOURCE='4f2f9781994b319a3284f40695001a546fad381f'
PLANNER_ACTIVATION_SHA256='2f4428929b1fce7620ec48f71b655cd0950c25ee7b44f94f64ad3d14e1b9efc8'
PRIOR_REPAIR_CLAIM_SHA256='b8838070c9d3aa77acd9b0d0d7ef5a13528dc70d3d987af059971a9d6405dedc'
PRIOR_REPAIR_RESPONSE_SHA256='522e12d1c28ac88c83e123d7e4719bbbfe720ad9213217015f523c7b94984a5d'
PRIOR_ASTRA_REVIEW_SHA256='96f5ee91661861b352e8b1b6952d5fdb8d5a58ed4830a7e8995ffeb832a33089'
PRIOR_PREPARED_JOB_SHA256='66f10320725a2822ba6571814d01cdd10355ffa8f761f41180b2ec52d7629dd3'
GPU_POOL='ADA_80_PRO'
RECORD_NAMES=planner.RECORD_NAMES+('astra-review-receipt.json','prepared-job.json')
GPU_CLAIMS=planner.GPU_CLAIMS+('operator-cleanup.json',)
HASH_FIELDS={
    planner.REPAIR_CLAIM:'priorRepairDispatchClaimSha256',
    planner.REPAIR_RESPONSE:'priorRepairResponseSha256',
    'astra-review-receipt.json':'priorAstraReviewSha256',
    'prepared-job.json':'priorPreparedJobSha256',
}


def gpu_resume_config(cfg,root=ROOT):
    root=Path(root);path=root/MARKER
    require(path.is_file() and not path.is_symlink()
        and not any(parent.is_symlink() for parent in path.parents)
        and 1<=path.stat().st_size<=16384,'GPU_RESUME_MARKER_REQUIRED')
    raw=path.read_bytes();marker,_=planner.record({'marker':raw},'marker')
    fields={'schemaVersion','id','enabled','sourceManifestSha256','reviewManifestSha256','image',
        'imageReceiptSha256','plannerResumeActivationSha256','priorExecutionRunId',
        'priorExecutionSourceCommit','priorRepairDispatchClaimSha256','priorRepairResponseSha256',
        'priorAstraReviewSha256','priorPreparedJobSha256','gpuPool'}
    require(set(marker)==fields and type(marker['schemaVersion']) is int and marker['schemaVersion']==1
        and marker['id']==prep.BATCH and marker['enabled'] is True,'GPU_RESUME_MARKER_INVALID')
    previous=planner.resume_config(cfg,root)
    require(marker['sourceManifestSha256']==cfg['sourceManifestSha256']
        and marker['reviewManifestSha256']==cfg['reviewManifestSha256']
        and marker['image']==previous['image'] and marker['imageReceiptSha256']==previous['imageReceiptSha256']
        and marker['plannerResumeActivationSha256']==previous['activationSha256']
        and marker['plannerResumeActivationSha256']==PLANNER_ACTIVATION_SHA256,
        'GPU_RESUME_SOURCE_IMAGE_OR_PLANNER_ACTIVATION_CHANGED')
    require(marker['priorExecutionRunId']==PRIOR_RUN and marker['priorExecutionSourceCommit']==PRIOR_SOURCE
        and marker['priorRepairDispatchClaimSha256']==PRIOR_REPAIR_CLAIM_SHA256
        and marker['priorRepairResponseSha256']==PRIOR_REPAIR_RESPONSE_SHA256
        and marker['priorAstraReviewSha256']==PRIOR_ASTRA_REVIEW_SHA256
        and marker['priorPreparedJobSha256']==PRIOR_PREPARED_JOB_SHA256
        and marker['gpuPool']==GPU_POOL,'GPU_RESUME_KNOWN_ADMISSION_FAILURE_CHANGED')
    return {**marker,'activationSha256':hashlib.sha256(raw).hexdigest()}


def verify_prior_run(run,marker):
    require(type(run) is dict and type(run.get('id')) is int and str(run['id'])==marker['priorExecutionRunId']
        and run.get('head_sha')==marker['priorExecutionSourceCommit'] and run.get('head_branch')=='main'
        and run.get('event')=='push' and type(run.get('run_attempt')) is int and run['run_attempt']==1
        and run.get('status')=='completed' and run.get('conclusion')=='failure'
        and run.get('path')=='.github/workflows/h100-print-resume-once.yml'
        and type(run.get('repository')) is dict and run['repository'].get('full_name')=='teslaeco/WORLDIFACT'
        and type(run.get('head_repository')) is dict and run['head_repository'].get('full_name')=='teslaeco/WORLDIFACT',
        'GPU_RESUME_PRIOR_FAILED_RUN_REQUIRED')


def read_prior_run(path):
    require(path is not None,'GPU_RESUME_PRIOR_RUN_METADATA_REQUIRED')
    path=Path(path)
    require(path.is_file() and not path.is_symlink() and 1<=path.stat().st_size<=262144,
        'GPU_RESUME_PRIOR_RUN_METADATA_REQUIRED')
    run,_=planner.record({'prior-run':path.read_bytes()},'prior-run')
    return run


def new_gpu_resume_push(environment,root=ROOT):
    prep.trusted_context(environment)
    event=json.loads(Path(environment['GITHUB_EVENT_PATH']).read_bytes())
    before=event.get('before');after=event.get('after')
    require(type(before) is str and prep.COMMIT.fullmatch(before) is not None and before!='0'*40
        and after==environment['GITHUB_SHA'],'GPU_RESUME_PUSH_HISTORY_REQUIRED')
    require(subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()==after,
        'GPU_RESUME_CHECKOUT_CHANGED')
    subprocess.run(['git','cat-file','-e',before+'^{commit}'],cwd=root,check=True,
        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    previous=subprocess.run(['git','cat-file','-e',before+':'+MARKER],cwd=root,
        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    require(previous.returncode!=0,'GPU_RESUME_ACTIVATION_ALREADY_EXISTED')
    changed=subprocess.check_output(['git','diff','--name-status',before,after,'--',MARKER],cwd=root,text=True).strip()
    require(changed=='A\t'+MARKER,'GPU_RESUME_ACTIVATION_MUST_BE_ADDED_ONCE')


def validate_gpu_resume_receipts(records,cfg,*,root=ROOT):
    """Pure validation usable after execution; it does not require absent GPU claims."""
    marker=gpu_resume_config(cfg,root)
    values={}
    for name,field in HASH_FIELDS.items():
        value,raw=planner.record(records,name)
        require(hashlib.sha256(raw).hexdigest()==marker[field],'GPU_RESUME_SAVED_RECEIPT_BYTES_CHANGED')
        values[name]=value
    bound_cfg={**cfg,'image':marker['image'],'imageReceiptSha256':marker['imageReceiptSha256']}
    chain=planner.validate_resume_receipts(records,bound_cfg,root=root)
    claim=values[planner.REPAIR_CLAIM];response=values[planner.REPAIR_RESPONSE]
    review=values['astra-review-receipt.json'];prepared=values['prepared-job.json']
    require(claim.get('githubRunId')==marker['priorExecutionRunId']
        and review.get('githubRunId')==marker['priorExecutionRunId']
        and review.get('responseId')==response['id'] and review.get('model')=='gpt-6-astra'
        and review.get('status')=='REVIEW_PLAN_PREPARED' and review.get('plannerResume')==chain
        and review.get('providerUsage')==chain['attempts'][1]['usage']
        and all(review.get(key)==chain[key] for key in
            ('astraSpeedPolicy','requestedServiceTier','observedServiceTier','ultrafastObserved'))
        and review.get('printReady') is False and review.get('supplierAccepted') is False,
        'GPU_RESUME_COMPLETED_PLANNER_REVIEW_CHANGED')
    prep.validate_planner_claim(bound_cfg,review,chain['repairPromptSha256'])
    expected=prep.job_from_response(bound_cfg,response,0)
    require({key:value for key,value in prepared.items() if key!='budget'}==
        {key:value for key,value in expected.items() if key!='budget'},'GPU_RESUME_PREPARED_JOB_CHANGED')
    return {key:copy.deepcopy(value) for key,value in marker.items() if key not in ('schemaVersion','id','enabled')} | {
        'plannerResponseId':response['id'],'astraCallsAdded':0}


def read_records(store):
    return {name:store.read(prep.prefix()+name,262144) for name in RECORD_NAMES}


def require_unclaimed_gpu(store):
    # Raw existence rejects even malformed/null receipts, not only parsed objects.
    for name in GPU_CLAIMS:
        require(store.read(prep.prefix()+name,262144) is None,'H100_JOB_ALREADY_CONSUMED_RECONCILE_ONLY')


def authorize_gpu_resume(store,cfg,environment,prior_run,*,root=ROOT,wall=time.time):
    run_id=prep.trusted_context(environment);prep.checked_config(cfg,wall())
    marker=gpu_resume_config(cfg,root)
    require(cfg.get('imageReceiptSha256')==marker['imageReceiptSha256'],
        'VERIFIED_H100_IMAGE_RECEIPT_REQUIRED')
    require(run_id!=marker['priorExecutionRunId'],'GPU_RESUME_NEW_WORKFLOW_RUN_REQUIRED')
    verify_prior_run(prior_run,marker);new_gpu_resume_push(environment,root)
    require_unclaimed_gpu(store)
    binding=validate_gpu_resume_receipts(read_records(store),cfg,root=root)
    for name in prep.IMAGE_NAMES:prep.image_bytes(store,cfg,name)
    return binding


def main():
    parser=argparse.ArgumentParser();parser.add_argument('operation',choices=('gate','verify'))
    parser.add_argument('--prior-run',type=Path);args=parser.parse_args()
    try:
        prep.trusted_context(os.environ);cfg=prep.config();marker=gpu_resume_config(cfg)
        prior=read_prior_run(args.prior_run)
        verify_prior_run(prior,marker);new_gpu_resume_push(os.environ)
        if args.operation=='gate':
            if os.environ.get('GITHUB_OUTPUT'):
                with open(os.environ['GITHUB_OUTPUT'],'a') as stream:
                    stream.write('build_run_id='+cfg['imageBuildRunId']+'\nsource_commit='+cfg['imageSourceCommit']+'\n')
            print(json.dumps({'status':'GPU_RESUME_ACTIVATION_VERIFIED','activationSha256':marker['activationSha256'],
                'astraCallsAdded':0}));return 0
        cfg['imageReceiptSha256']=prep.verify_image_proof(cfg)
        binding=authorize_gpu_resume(prep.S3Store.from_env(),cfg,os.environ,prior)
        print(json.dumps({'status':'GPU_RESUME_SAVED_PLAN_VERIFIED','gpuResume':binding}));return 0
    except Exception as error:
        print(json.dumps({'status':'GPU_RESUME_REFUSED','reason':prep.safe_error(error)}));return 2


if __name__=='__main__':sys.exit(main())
