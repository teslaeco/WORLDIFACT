"""One bounded GET-only observation of an already submitted paid remesh job.

No model bytes, private object keys, endpoint environment, credentials or raw
provider output leave this observer. Unknown evidence remains explicitly unknown.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools/runpod_worker'))
from storage import S3Store
from tools.print_ops.execute_remesh import SPEC, RUN, owned, prefix
from tools.runpod_owner_v3.execute import Provider, CONTROL, RUNTIME, valid_id
from tools.print_generation.decoder_remesh import SOURCE, PURPOSE, validate_spec
from tools.print_ops.collect_remesh import FILES, checked_checkpoint

EXPECTED_RUN = '39175914342'
EXPECTED_JOB = '7ad7715c-b67b-488d-a264-c6af91a7367d'
EXPECTED_SCOPE = '4839dd92e1aa49e8c2c2bd3a701ccdc7aa471fb6ddfed41bcf34afe6d587c045'
EXPECTED_SPEC_SHA = '4140e287beff0640f91a9a63f203dfa787a673884df7c640b32b59d89d411520'
EXPECTED_IMAGE = 'ghcr.io/teslaeco/worldifact-runpod3d@sha256:33b8bd8e2ef8c8e014d03b23e4c4729fd6e5f43001c13fea31004bce6f3b4822'
MARKER = ROOT / 'ops/OVERNIGHT_DECODER_STATUS_20261019.json'
MAX_JSON = 262144
DIRECT = ('operator-run-claim.json', 'operator-endpoint.json', 'operator-provider-job.json',
          'operator-dispatch-claim.json', 'claim.json', 'operator-cleanup.json',
          'independent-cleanup/' + EXPECTED_RUN + '.json',
          'operator-execution.json', 'result.json', 'failure.json')
SMALL_REPORTS = tuple(name for name in FILES if name.endswith('.json'))
ALLOWED_RELATIVE = frozenset(DIRECT) | frozenset('checkpoints/' + name + '.json' for name in FILES) | frozenset(SMALL_REPORTS)
STATUSES = ('IN_QUEUE', 'IN_PROGRESS', 'COMPLETED', 'FAILED', 'CANCELLED', 'TIMED_OUT')


class ObservationError(ValueError):
    pass


def require(value, code):
    if not value:
        raise ObservationError(code)


def activation_template():
    return {'id': 'overnight-decoder-status-20261019', 'expectedRunId': EXPECTED_RUN,
            'jobId': EXPECTED_JOB, 'scope': EXPECTED_SCOPE, 'specSha256': EXPECTED_SPEC_SHA,
            'image': EXPECTED_IMAGE, 'readOnly': True}


def validate_configuration(marker, spec_bytes, cfg, workflow=None):
    require(marker == activation_template(), 'EXACT_OBSERVER_ACTIVATION_REQUIRED')
    require(hashlib.sha256(spec_bytes).hexdigest() == EXPECTED_SPEC_SHA, 'OBSERVED_SPEC_CHANGED')
    spec = json.loads(spec_bytes); validate_spec(spec)
    require(spec['jobId'] == EXPECTED_JOB and spec['scope'] == EXPECTED_SCOPE
            and cfg.get('jobId') == EXPECTED_JOB and cfg.get('specSha256') == EXPECTED_SPEC_SHA
            and cfg.get('image') == EXPECTED_IMAGE, 'OBSERVED_JOB_OR_IMAGE_CHANGED')
    if workflow is not None:
        require(str(workflow.get('id')) == EXPECTED_RUN and workflow.get('run_attempt') == 1
                and workflow.get('repository', {}).get('full_name') == 'teslaeco/WORLDIFACT'
                and workflow.get('head_repository', {}).get('full_name') == 'teslaeco/WORLDIFACT'
                and workflow.get('head_branch') == 'codex/robot-four-view-adapter'
                and workflow.get('event') == 'push'
                and workflow.get('path') == '.github/workflows/overnight-decoder-readmitted.yml',
                'OBSERVED_WORKFLOW_IDENTITY_CHANGED')
    return spec


class ReadOnlyProvider:
    def __init__(self, api):
        self.api = api

    def request(self, origin, method, path, body=None):
        require(method == 'GET' and body is None, 'OBSERVER_PROVIDER_MUTATION_REJECTED')
        allowed = (origin == CONTROL and re.fullmatch(r'/v2/serverless/[A-Za-z0-9_-]{5,100}', path)) or (
            origin == RUNTIME and re.fullmatch(r'/v2/[A-Za-z0-9_-]{5,100}/(?:health|status/[A-Za-z0-9_-]{5,100})', path))
        require(allowed, 'OBSERVER_PROVIDER_RESOURCE_REJECTED')
        return self.api.request(origin, 'GET', path)


def bound_claim(value):
    return (type(value) is dict and value.get('jobId') == EXPECTED_JOB
            and value.get('scope') == EXPECTED_SCOPE and value.get('image') == EXPECTED_IMAGE
            and value.get('githubRunId') == EXPECTED_RUN and value.get('automaticRetryAllowed') is False)


def bound_cleanup(value):
    return (type(value) is dict and value.get('jobId') == EXPECTED_JOB
            and value.get('scope') == EXPECTED_SCOPE and value.get('githubRunId') == EXPECTED_RUN
            and type(value.get('deleted')) is bool)


def count(value):
    return value if type(value) is int and 0 <= value <= 1_000_000_000 else None


def observe(store, api, spec, cfg, workflow=None):
    report = {'jobId': EXPECTED_JOB, 'expectedRunId': EXPECTED_RUN, 'readOnly': True,
              'providerWrites': 0, 'storageWrites': 0, 'modelBytesRead': 0,
              'operatorClaim': 'UNKNOWN', 'workerClaim': 'UNKNOWN', 'source': 'UNKNOWN',
              'provider': {'status': 'UNKNOWN', 'endpointPresent': None},
              'cleanup': {'state': 'UNKNOWN', 'currentRunReceiptPresent': False},
              'terminal': {'resultState': 'UNKNOWN', 'failureState': 'UNKNOWN'},
              'checkpoints': {}, 'checkpointCountValid': 0, 'issues': [],
              'printReady': False, 'manufacturingReviewed': False}
    if workflow:
        report['workflow'] = {'status': workflow.get('status') if workflow.get('status') in
            ('queued', 'in_progress', 'completed', 'waiting', 'pending', 'requested') else 'UNKNOWN',
            'conclusion': workflow.get('conclusion') if workflow.get('conclusion') in
            (None, 'success', 'failure', 'cancelled', 'timed_out', 'neutral', 'skipped', 'action_required', 'stale') else 'UNKNOWN'}
    p = prefix(spec)
    cached = {}

    def read(name):
        require(name in ALLOWED_RELATIVE, 'OBSERVER_STORAGE_RESOURCE_REJECTED')
        if name in cached:
            return cached[name]
        try:
            raw = store.read(p + name, MAX_JSON)
            if raw is None:
                cached[name] = None
                return None
            require(type(raw) is bytes and 0 < len(raw) <= MAX_JSON, 'OBSERVATION_JSON_SIZE_INVALID')
            value = json.loads(raw)
            require(type(value) is dict, 'OBSERVATION_JSON_OBJECT_REQUIRED')
            cached[name] = (raw, value)
            return cached[name]
        except Exception:
            report['issues'].append('ONE_PRIVATE_READ_UNAVAILABLE_OR_INVALID')
            cached[name] = None
            return None

    def value(name):
        item = read(name)
        return item[1] if item else None

    claim = value('operator-run-claim.json')
    if not bound_claim(claim):
        report['issues'].append('OPERATOR_CLAIM_MISSING_OR_DIFFERENT_RUN')
        return report
    report['operatorClaim'] = 'BOUND_TO_EXPECTED_PAID_RUN'
    endpoint = value('operator-endpoint.json')
    provider = value('operator-provider-job.json')
    dispatch = value('operator-dispatch-claim.json')
    endpoint_ok = bound_claim(endpoint) and valid_id(endpoint.get('endpointId'))
    provider_ok = (type(provider) is dict and provider.get('jobId') == EXPECTED_JOB and endpoint_ok
                   and provider.get('endpointId') == endpoint['endpointId'] and valid_id(provider.get('providerId')))
    job = dispatch.get('job') if type(dispatch) is dict else None
    dispatch_ok = (type(job) is dict and set(job) == {'jobId', 'scope', 'specSha256', 'expiresAt'}
                   and job.get('jobId') == EXPECTED_JOB and job.get('scope') == EXPECTED_SCOPE
                   and job.get('specSha256') == EXPECTED_SPEC_SHA
                   and type(job.get('expiresAt')) in (int, float) and 0 < job['expiresAt'] < 1e11
                   and endpoint_ok and dispatch.get('endpointId') == endpoint['endpointId'])
    worker = value('claim.json')
    worker_ok = (type(worker) is dict and dispatch_ok and worker.get('job') == job
                 and worker.get('image') == EXPECTED_IMAGE and worker.get('purpose') == PURPOSE
                 and worker.get('automaticRetryAllowed') is False and worker.get('inferenceAttempts') == 0)
    if worker_ok:
        report['workerClaim'] = 'BOUND_TO_EXACT_DISPATCH_AND_IMAGE'
    elif worker is not None:
        report['issues'].append('WORKER_CLAIM_IDENTITY_MISMATCH')

    # The legacy independent-cleanup.json belongs to an earlier admission and
    # cannot establish cleanup of this paid run, even if its endpoint was absent.
    for name in ('independent-cleanup/' + EXPECTED_RUN + '.json', 'operator-cleanup.json'):
        cleanup = value(name)
        if bound_cleanup(cleanup):
            report['cleanup'] = {'state': 'RECEIPT_CONFIRMS_ABSENT' if cleanup['deleted'] else 'RECEIPT_NOT_CONFIRMED',
                                 'currentRunReceiptPresent': True, 'independent': name.startswith('independent-cleanup')}
            break
        if cleanup is not None:
            report['issues'].append('STALE_OR_UNBOUND_CLEANUP_RECEIPT_IGNORED')

    for name, field, expected in (('result.json', 'resultState', 'QUALIFICATION_REVIEW_REQUIRED'),
                                  ('failure.json', 'failureState', 'FAILED_RECONCILE_PARTIAL_OUTPUTS')):
        terminal = value(name)
        if terminal is None:
            continue
        valid = (worker_ok and terminal.get('jobId') == EXPECTED_JOB and terminal.get('scope') == EXPECTED_SCOPE
                 and terminal.get('state') == expected and terminal.get('inferenceAttempts') == 0
                 and terminal.get('printReady') is False and terminal.get('productionEnabled') is False)
        if name == 'result.json':
            valid = valid and terminal.get('source') == SOURCE and terminal.get('purpose') == PURPOSE
        if valid:
            report['terminal'][field] = expected
            stage = terminal.get('stage')
            if isinstance(stage, str) and re.fullmatch(r'[A-Z0-9_:-]{1,100}|project-0[3]?:[A-Z_]{1,60}', stage):
                report['terminal']['failureStage'] = stage
            stages = terminal.get('stages', [])
            if type(stages) is list:
                report['terminal']['savedStageCount'] = len(stages)
        else:
            report['issues'].append('TERMINAL_IDENTITY_OR_APPROVAL_MISMATCH')

    if worker_ok:
        for relative in sorted(FILES):
            alias = relative.replace('/', '.').replace('.json', '').replace('.npz', '').replace('.glb', '')
            checkpoint = value('checkpoints/' + relative + '.json')
            item = {'state': 'NOT_OBSERVED'}
            report['checkpoints'][alias] = item
            if checkpoint is None:
                continue
            try:
                artifact, _ = checked_checkpoint(spec, relative, checkpoint)
                item.update(state='CHECKPOINT_RECEIPT_VALID', recordedBytes=artifact['bytes'])
                report['checkpointCountValid'] += 1
                if relative not in SMALL_REPORTS:
                    continue
                fetched = read(relative)
                require(fetched and len(fetched[0]) == artifact['bytes']
                        and hashlib.sha256(fetched[0]).hexdigest() == artifact['sha256'], 'SMALL_REPORT_HASH_CHANGED')
                data = fetched[1]
                item['state'] = 'SMALL_REPORT_BYTES_VERIFIED'
                if relative == 'source-verified.json':
                    require(data.get('source') == SOURCE and data.get('actualHashVerified') is True
                            and data.get('sourceNamespaceUnchanged') is True and data.get('inferenceAttempts') == 0,
                            'SOURCE_VERIFICATION_IDENTITY_CHANGED')
                    report['source'] = 'WORKER_HASH_VERIFIED_ORIGINAL_DECODER_UNCHANGED'
                    item['rawTriangles'] = count(data.get('rawTriangles'))
                    item['nativeResolution'] = count(data.get('nativeResolution'))
                elif relative == 'gpu.json':
                    require(data.get('configuredImage') == EXPECTED_IMAGE and data.get('inferenceAttempts') == 0
                            and data.get('modelWeightsLoaded') is False, 'GPU_REPORT_IMAGE_CHANGED')
                    item['nativeKernelPreflight'] = 'PASS' if data.get('kernelPreflight', {}).get('status') == 'PASS' else 'UNKNOWN'
                elif relative.endswith('/geometry-report.json'):
                    variant = relative.split('/')[0]
                    require(data.get('sourceDecoderSha256') == SOURCE['decoder']['sha256']
                            and data.get('variant') == next(v for v in spec['variants'] if v['id'] == variant)
                            and data.get('printReady') is False and data.get('productionEnabled') is False,
                            'GEOMETRY_REPORT_SOURCE_CHANGED')
                    item['geometry'] = {k: count(data.get(k)) for k in ('vertices', 'faces', 'faceComponents', 'boundaryEdges', 'nonManifoldEdges')}
                    item['geometry']['watertight'] = data.get('watertight') if type(data.get('watertight')) is bool else None
                elif relative.endswith('/texture-report.json'):
                    allowed = ('BAKED_MATCHING_GEOMETRY', 'GEOMETRY_MISMATCH_REVIEW', 'SKIPPED_DISABLED_OR_DEADLINE', 'FAILED_GEOMETRY_PRESERVED', 'SKIPPED_AFTER_BAKE_FAILURE')
                    item['textureStatus'] = data.get('status') if data.get('status') in allowed else 'UNKNOWN'
            except Exception:
                item['state'] = 'UNKNOWN_CHECKPOINT_OR_REPORT_MISMATCH'
                report['issues'].append('CHECKPOINT_OR_SMALL_REPORT_INVALID')
    else:
        report['issues'].append('CHECKPOINTS_NOT_TRUSTED_WITHOUT_BOUND_WORKER_CLAIM')

    if endpoint_ok and provider_ok and dispatch_ok:
        reader = ReadOnlyProvider(api)
        try:
            actual = reader.request(CONTROL, 'GET', '/v2/serverless/' + endpoint['endpointId'])
            if actual is None:
                report['provider']['endpointPresent'] = False
            else:
                require(owned(actual, spec, cfg, EXPECTED_RUN), 'ENDPOINT_OWNERSHIP_MISMATCH')
                report['provider']['endpointPresent'] = True
                state = reader.request(RUNTIME, 'GET', '/v2/' + endpoint['endpointId'] + '/status/' + provider['providerId'])
                if type(state) is dict:
                    report['provider'].update(status=state.get('status') if state.get('status') in STATUSES else 'UNKNOWN',
                        delayTimeMs=count(state.get('delayTime')), executionTimeMs=count(state.get('executionTime')))
                health = reader.request(RUNTIME, 'GET', '/v2/' + endpoint['endpointId'] + '/health')
                if type(health) is dict:
                    report['provider']['workers'] = {key: count(health.get('workers', {}).get(key)) for key in ('idle', 'initializing', 'ready', 'running', 'throttled')}
                    report['provider']['jobs'] = {key: count(health.get('jobs', {}).get(key)) for key in ('completed', 'failed', 'inProgress', 'inQueue', 'retried')}
        except Exception:
            report['issues'].append('PROVIDER_READ_UNAVAILABLE_OR_OWNERSHIP_MISMATCH')
    else:
        report['issues'].append('PROVIDER_NOT_QUERIED_WITHOUT_EXACT_ENDPOINT_DISPATCH_AND_JOB_RECEIPTS')
    report['issues'] = sorted(set(report['issues']))
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--marker', default=str(MARKER))
    parser.add_argument('--workflow-run', required=True)
    parser.add_argument('--output', default='overnight-decoder-status.json')
    parser.add_argument('--validate-only', action='store_true')
    args = parser.parse_args()
    require(os.environ.get('GITHUB_REPOSITORY') == 'teslaeco/WORLDIFACT'
            and os.environ.get('GITHUB_REF') == 'refs/heads/codex/robot-four-view-adapter'
            and os.environ.get('GITHUB_RUN_ATTEMPT') == '1', 'TRUSTED_OBSERVER_CONTEXT_REQUIRED')
    workflow = json.loads(Path(args.workflow_run).read_text())
    cfg = json.loads(RUN.read_text())
    spec = validate_configuration(json.loads(Path(args.marker).read_text()), SPEC.read_bytes(), cfg, workflow)
    if args.validate_only:
        print('Exact existing paid job and source configuration validated; no storage or provider calls.')
        return
    report = observe(S3Store.from_env(), Provider(os.environ.get('RUNPOD_API_KEY')), spec, cfg, workflow)
    Path(args.output).write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        code = str(error) if isinstance(error, ObservationError) and re.fullmatch(r'[A-Z0-9_]{1,100}', str(error)) else 'OBSERVER_CONFIGURATION_OR_READ_UNAVAILABLE'
        print(json.dumps({'readOnly': True, 'state': 'UNKNOWN', 'reason': code, 'printReady': False}))
        raise SystemExit(1) from None
