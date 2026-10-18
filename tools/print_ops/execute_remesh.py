"""One owner-authorized overnight same-decoder GPU comparison with independent cleanup.

Uses the existing provider client and billing/readback constraints. No shared
endpoint mutation, credential export, automatic POST retry or production routing.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools/runpod_worker'))
from storage import S3Store, digest
from tools.runpod_owner_v3.execute import (
    Provider, CONTROL, RUNTIME, REGISTRY, PREVIOUS_ENDPOINT, require, safe_error,
    valid_id, rows, inspect, readback, local_json, read_final_result)
from tools.runpod_h100_print.execute import gpu_price
from four_view_worker import prefix

SPEC = ROOT / 'ops/OVERNIGHT_DECODER_REMESH_20261019.json'
NIGHT_PLAN = ROOT / 'ops/OVERNIGHT_FDM_PLAN_20261019.json'
RUN = ROOT / 'ops/OVERNIGHT_DECODER_REMESH_RUN_20261019.json'
NAME = 'WORLDIFACT-OVERNIGHT-DECODER-20261019'
OUT = ROOT / 'overnight-remesh-operator'


def read_json(store, key):
    raw = store.read(key, 262144)
    return None if raw is None else json.loads(raw)


def configuration(cleanup=False):
    from tools.print_generation.decoder_remesh import validate_spec
    require(os.environ.get('GITHUB_REPOSITORY') == 'teslaeco/WORLDIFACT'
            and os.environ.get('GITHUB_REF') == 'refs/heads/codex/robot-four-view-adapter'
            and (cleanup or os.environ.get('GITHUB_RUN_ATTEMPT') == '1'), 'TRUSTED_WORKFLOW_REQUIRED')
    spec,cfg=json.loads(SPEC.read_bytes()),json.loads(RUN.read_bytes())
    night=json.loads(NIGHT_PLAN.read_bytes());validate_spec(spec)
    require(cfg['specSha256']==digest(SPEC) and cfg['jobId']==spec['jobId'], 'ACTIVATION_SPEC_CHANGED')
    require(spec['jobId']==night['firstTrial']['jobId'] and spec['scope']==night['firstTrial']['scope']
            and night['maxPaidJobs']==3 and night['maxConcurrentGpuJobs']==1
            and night['maxTotalModeledMicroUsd']==12000000
            and night['deadlineUnix']==1792378800, 'OVERNIGHT_PLAN_CHANGED')
    require(spec['maxGpuMicroUsd']==4000000 and spec['wallSeconds']==2400
            and spec['executionSeconds']==1800, 'QUALIFICATION_LIMITS_CHANGED')
    require(re.fullmatch(r'ghcr.io/teslaeco/worldifact-runpod3d@sha256:[a-f0-9]{64}',cfg['image']), 'IMMUTABLE_IMAGE_REQUIRED')
    require(re.fullmatch(r'[1-9][0-9]{0,24}',os.environ.get('GITHUB_RUN_ID','')), 'WORKFLOW_ID_REQUIRED')
    if not cleanup:
        # Leave a full bounded execution and cleanup window before the owner deadline.
        require(time.time()+spec['wallSeconds']+300<=min(cfg['expiresAtUnix'],night['deadlineUnix']), 'INSUFFICIENT_OVERNIGHT_WINDOW')
        proof_path=ROOT/'overnight-image-proof/image-receipt.json'
        require(digest(proof_path)==cfg['imageReceiptSha256'],'IMAGE_RECEIPT_CHANGED')
        proof=json.loads(proof_path.read_bytes())
        require(proof['image']==cfg['image'] and proof['sourceCommit']==cfg['imageSourceCommit']
                and proof['githubRunId']==cfg['buildRunId'] and proof['baseLayersPreserved']
                and proof['bakedWeightHashesVerified'] and proof['cpuContractsVerified'],'IMAGE_PROVENANCE_CHANGED')
        for name,expected in proof['filesSha256'].items():
            require(digest(ROOT/name)==expected,'BAKED_CANDIDATE_SOURCE_CHANGED')
    return spec,cfg


def plan(spec, cfg, environment, run_id):
    storage = {k: environment.get(k, '') for k in ('ARTIFACT_S3_ENDPOINT', 'ARTIFACT_BUCKET',
               'ARTIFACT_REGION', 'ARTIFACT_ACCESS_KEY_ID', 'ARTIFACT_SECRET_ACCESS_KEY')}
    require(re.fullmatch(r'https://[a-f0-9]{32}\.r2\.cloudflarestorage\.com/?', storage['ARTIFACT_S3_ENDPOINT'])
            and all(storage[k] for k in ('ARTIFACT_BUCKET', 'ARTIFACT_ACCESS_KEY_ID', 'ARTIFACT_SECRET_ACCESS_KEY')),
            'PRIVATE_STORAGE_CONFIGURATION_REQUIRED')
    return {'name': NAME, 'image': cfg['image'], 'registry': REGISTRY, 'type': 'QUEUE',
            'gpu': {'pools': ['ADA_80_PRO'], 'count': 1, 'minCudaVersion': '12.4'}, 'disk': 100,
            'workers': {'min': 0, 'max': 1, 'idleTimeout': 5},
            'scaling': {'type': 'QUEUE_DELAY', 'queueDelay': 4}, 'timeout': 1800000,
            'flashboot': 'OFF', 'dataCenterIds': [], 'mounts': {'network': [], 'global': []},
            'env': {**storage, 'ENABLE_FOUR_VIEW_QUALIFICATION': 'true',
                    'FOUR_VIEW_JOB_ID': spec['jobId'], 'FOUR_VIEW_SCOPE': spec['scope'],
                    'FOUR_VIEW_IMAGE': cfg['image'], 'FOUR_VIEW_RUN_ID': run_id}}


def owned(endpoint, spec, cfg, run_id):
    env = endpoint.get('env', {}) if isinstance(endpoint, dict) else {}
    return (isinstance(endpoint, dict) and valid_id(endpoint.get('id'))
            and endpoint['id'] != PREVIOUS_ENDPOINT and endpoint.get('name') == NAME
            and endpoint.get('image') == cfg['image'] and endpoint.get('registry') == REGISTRY
            and env.get('FOUR_VIEW_JOB_ID') == spec['jobId'] and env.get('FOUR_VIEW_SCOPE') == spec['scope']
            and env.get('FOUR_VIEW_IMAGE') == cfg['image'] and env.get('FOUR_VIEW_RUN_ID') == run_id)


def reconcile(api, spec, cfg, run_id):
    items = rows(api.request(CONTROL, 'GET', '/v2/serverless'), 'endpoints')
    matches = [e for e in items if e.get('name') == NAME]
    require(len(matches) <= 1, 'AMBIGUOUS_QUALIFICATION_ENDPOINT')
    if not matches:
        return None
    require(owned(matches[0], spec, cfg, run_id), 'QUALIFICATION_OWNERSHIP_MISMATCH')
    return matches[0]


def cleanup(api, spec, cfg, run_id, sleep=time.sleep):
    reconcile_until = time.monotonic() + 120
    identity = {'jobId': spec['jobId'], 'scope': spec['scope'], 'githubRunId': run_id}
    ep = reconcile(api, spec, cfg, run_id)
    if ep is None:
        return {**identity, 'deleted': True, 'alreadyAbsent': True}
    path = '/v2/serverless/' + ep['id']
    error = None
    try:
        api.request(CONTROL, 'DELETE', path)
    except Exception as exc:
        error = safe_error(exc)
    # GET reconciliation only; an ambiguous DELETE never triggers another write.
    for _ in range(12):
        if time.monotonic() >= reconcile_until:
            break
        if api.request(CONTROL, 'GET', path) is None:
            return {**identity, 'deleted': True, 'endpointId': ep['id'], 'deleteResponseAmbiguous': error is not None}
        sleep(min(5, max(0, reconcile_until - time.monotonic())))
    return {**identity, 'deleted': False, 'endpointId': ep['id'], 'reason': error or 'DELETION_NOT_CONFIRMED'}


def validate_inputs(store,spec):
    from tools.print_generation.decoder_remesh import SOURCE,checked_read,validate_spec
    validate_spec(spec)
    old=f"jobs/{SOURCE['scope']}/{SOURCE['jobId']}/"
    prior_cleanup = read_json(store, old+'independent-cleanup.json')
    require(isinstance(prior_cleanup, dict) and prior_cleanup.get('deleted') is True,
            'PRIOR_GPU_CLEANUP_REQUIRED')
    for item in (SOURCE['decoder'],SOURCE['engine']):
        checked_read(store,item)


def execute(store, spec, cfg, api, environment, clock=time.monotonic, wall=time.time, sleep=time.sleep):
    run_id, p = environment['GITHUB_RUN_ID'], prefix(spec)
    validate_inputs(store, spec)
    account, price = inspect(api), gpu_price(api)
    require(price['modeledExposureMicroUsd']<=spec['maxGpuMicroUsd'],'PRICE_EXCEEDS_OVERNIGHT_JOB_LIMIT')
    require(wall()+spec['wallSeconds']+300<=min(cfg['expiresAtUnix'],1792378800),
            'INSUFFICIENT_OVERNIGHT_WINDOW')
    planned = plan(spec, cfg, environment, run_id)
    claim = {'jobId': spec['jobId'], 'scope': spec['scope'], 'image': cfg['image'],
             'githubRunId': run_id, 'automaticRetryAllowed': False}
    require(store.create_json(p + 'operator-run-claim.json', claim), 'PAID_RUN_ALREADY_CLAIMED_NO_RETRY')
    proof = {**claim, 'state': 'FAILED_RECONCILE', 'accountBefore': account, 'gpuPrice': price,
             'modeledGpuLimitMicroUsd': 4000000, 'providerInvoiceCapAbsolute': False,
             'productionEnabled': False, 'startedAtUnix': wall(), 'inferenceAttempts': 0,
             'purpose': 'SAME_DECODER_REMESH_QUALIFICATION', 'deadlineUnix': 1792378800}
    end, phase = clock() + 2400, 'ENDPOINT_CREATE'
    try:
        created = api.request(CONTROL, 'POST', '/v2/serverless', planned)
        require(owned(created, spec, cfg, run_id), 'CREATED_ENDPOINT_OWNERSHIP_MISMATCH')
        endpoint_id = created['id']
        proof['endpointId'] = endpoint_id
        local_json(OUT / 'state.json', {**claim, 'endpointId': endpoint_id})
        require(store.create_json(p + 'operator-endpoint.json', {**claim, 'endpointId': endpoint_id}),
                'ENDPOINT_RECEIPT_CONFLICT')
        readback(created, planned)
        actual = api.request(CONTROL, 'GET', '/v2/serverless/' + endpoint_id)
        readback(actual, planned)
        require(owned(actual, spec, cfg, run_id), 'ENDPOINT_CONTEXT_READBACK_CHANGED')
        require(end - clock() > 1800, 'INSUFFICIENT_EXECUTION_TIME')
        phase = 'SUBMIT'
        job = {'jobId': spec['jobId'], 'scope': spec['scope'], 'specSha256': cfg['specSha256'],
               'expiresAt': wall() + max(1, end - clock())}
        require(store.create_json(p + 'operator-dispatch-claim.json', {'job': job, 'endpointId': endpoint_id}),
                'DISPATCH_ALREADY_CLAIMED_NO_RETRY')
        submitted = api.request(RUNTIME, 'POST', '/v2/' + endpoint_id + '/run',
                                {'input': job, 'policy': {'executionTimeout': 1800000, 'ttl': 2400000}})
        require(type(submitted) is dict and valid_id(submitted.get('id')), 'SUBMISSION_UNKNOWN_NO_RETRY')
        proof['providerId'] = submitted['id']
        require(store.create_json(p + 'operator-provider-job.json',
                    {'endpointId': endpoint_id, 'providerId': submitted['id'], 'jobId': spec['jobId']}),
                'PROVIDER_JOB_RECEIPT_CONFLICT')
        phase = 'POLL'
        last = None
        while clock() < end:
            status = api.request(RUNTIME, 'GET', '/v2/' + endpoint_id + '/status/' + submitted['id'])
            require(type(status) is dict and status.get('status') in
                    ('IN_QUEUE', 'IN_PROGRESS', 'COMPLETED', 'FAILED', 'CANCELLED', 'TIMED_OUT'), 'JOB_STATUS_UNKNOWN')
            if status['status'] != last:
                print(json.dumps({'providerStatus': status['status'], 'jobId': spec['jobId']}), flush=True)
                last = status['status']
            if last in ('COMPLETED', 'FAILED', 'CANCELLED', 'TIMED_OUT'):
                proof['providerStatus'] = last
                proof['executionTimeMs'] = status.get('executionTime')
                proof['delayTimeMs'] = status.get('delayTime')
                require(last == 'COMPLETED', 'GPU_JOB_FAILED_RECONCILE')
                phase = 'DURABLE_RESULT'
                result = read_final_result(store, p + 'result.json', sleep)
                require(type(result) is dict and result == status.get('output')
                        and result.get('state') == 'QUALIFICATION_REVIEW_REQUIRED', 'RESULT_MISSING_RECONCILE_CHECKPOINTS')
                require(result.get('printReady') is False and result.get('productionEnabled') is False,
                        'UNEXPECTED_PRODUCTION_APPROVAL')
                require(result.get('jobId') == spec['jobId'] and result.get('scope') == spec['scope']
                        and result.get('purpose') == 'SAME_DECODER_REMESH_QUALIFICATION'
                        and result.get('inferenceAttempts') == 0, 'RESULT_IDENTITY_MISMATCH')
                proof['state'] = 'QUALIFICATION_REVIEW_REQUIRED'
                break
            sleep(min(15, max(0, end - clock())))
        else:
            require(False, 'QUALIFICATION_WALL_CLOCK_LIMIT')
    except Exception as exc:
        proof.update(failure=safe_error(exc), failurePhase=phase)
        error_type = type(exc).__name__
        proof['failureType'] = error_type if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,79}', error_type) else 'Exception'
    finally:
        try:
            proof['cleanup'] = cleanup(api, spec, cfg, run_id, sleep)
            store.create_json(p + 'operator-cleanup.json', proof['cleanup'])
        except Exception as exc:
            proof['cleanup'] = {'deleted': False, 'reason': safe_error(exc)}
        if proof['cleanup'].get('deleted') is not True:
            proof['state'] = 'FAILED_RECONCILE'
        proof['finishedAtUnix'] = wall()
        local_json(OUT / 'execution-receipt.json', proof)
        require(store.create_json(p + 'operator-execution.json', proof), 'EXECUTION_RECEIPT_CONFLICT')
    return proof


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--cleanup', action='store_true')
    args = parser.parse_args()
    spec, cfg = configuration(cleanup=args.cleanup)
    store, api = S3Store.from_env(), Provider(os.environ.get('RUNPOD_API_KEY'))
    if args.cleanup:
        result = cleanup(api, spec, cfg, os.environ['GITHUB_RUN_ID'])
        local_json(OUT / 'cleanup-receipt.json', result)
        require(store.create_json(prefix(spec) + 'independent-cleanup/' + os.environ['GITHUB_RUN_ID'] + '.json', result),
                'INDEPENDENT_CLEANUP_RECEIPT_CONFLICT')
        store.create_json(prefix(spec) + 'independent-cleanup.json', result)
        require(result.get('deleted') is True, 'INDEPENDENT_CLEANUP_UNCONFIRMED')
    else:
        result = execute(store, spec, cfg, api, os.environ)
    print(json.dumps(result))
    if not args.cleanup:
        require(result['state'] == 'QUALIFICATION_REVIEW_REQUIRED', 'QUALIFICATION_FAILED_RECONCILE')


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(json.dumps({'state': 'STOPPED', 'reason': safe_error(exc)}))
        raise SystemExit(1) from None
