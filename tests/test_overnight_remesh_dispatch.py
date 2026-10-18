"""Paid-task admission and ownership tests using an in-memory provider only."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools/runpod_worker'))
from tools.print_ops import execute_remesh as operator
from tools.runpod_owner_v3.execute import Refused


class MemoryStore:
    def __init__(self):
        self.values = {}
        self.writes = []

    def read(self, key, limit):
        value = self.values.get(key)
        return None if value is None else json.dumps(value).encode()

    def create_json(self, key, value):
        self.writes.append(key)
        if key in self.values:
            return False
        self.values[key] = copy.deepcopy(value)
        return True


class ProviderFixture:
    """Implement only the already-approved provider paths the operator uses."""
    def __init__(self, spec, cfg, store, mode=None):
        self.spec, self.cfg, self.store, self.mode = spec, cfg, store, mode
        self.calls = []
        self.endpoint = None
        self.unrelated = {'id': 'unrelated-12345', 'name': 'unrelated-personal-tool',
                          'workers': {'min': 0, 'max': 1}}
        self.result = {'state': 'QUALIFICATION_REVIEW_REQUIRED', 'jobId': spec['jobId'],
            'scope': spec['scope'], 'purpose': 'SAME_DECODER_REMESH_QUALIFICATION',
            'inferenceAttempts': 0, 'printReady': False, 'productionEnabled': False}

    @staticmethod
    def rows(name, values):
        return {name: values, 'pagination': {'hasNextPage': False}}

    def request(self, origin, method, path, body=None):
        self.calls.append((origin, method, path, copy.deepcopy(body)))
        if method == 'GET' and path == '/v2/serverless':
            return self.rows('endpoints', [self.unrelated] + ([self.endpoint] if self.endpoint else []))
        if method == 'GET' and path == '/v2/pods':
            return self.rows('pods', [])
        if method == 'GET' and path == '/v2/network-volumes':
            return self.rows('networkVolumes', [])
        if method == 'GET' and path.startswith('/v2/catalog/gpus?'):
            return {'gpus': [{'name': 'NVIDIA H100 80GB HBM3', 'memory': 80,
                'pool': 'ADA_80_PRO', 'price': {'serverless': 4.79}, 'availability': 'HIGH'}]}
        if method == 'POST' and path == '/v2/serverless':
            self.endpoint = {**copy.deepcopy(body), 'id': 'new-endpoint-12345'}
            if self.mode == 'unknown_create':
                raise Refused('PROVIDER_WRITE_RESULT_UNKNOWN')
            return copy.deepcopy(self.endpoint)
        if method == 'GET' and path == '/v2/serverless/new-endpoint-12345':
            return copy.deepcopy(self.endpoint)
        if method == 'POST' and path == '/v2/new-endpoint-12345/run':
            if self.mode == 'unknown_submit':
                raise Refused('PROVIDER_WRITE_RESULT_UNKNOWN')
            return {'id': 'provider-job-12345'}
        if method == 'GET' and path == '/v2/new-endpoint-12345/status/provider-job-12345':
            self.store.values[operator.prefix(self.spec) + 'result.json'] = copy.deepcopy(self.result)
            return {'status': 'COMPLETED', 'output': copy.deepcopy(self.result),
                    'executionTime': 2000, 'delayTime': 1000}
        if method == 'DELETE' and path == '/v2/serverless/new-endpoint-12345':
            self.endpoint = None
            if self.mode == 'unknown_delete':
                raise Refused('PROVIDER_WRITE_RESULT_UNKNOWN')
            return None
        raise AssertionError('Unexpected fixture operation: ' + method + ' ' + path)


class OvernightDispatchTests(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads(operator.SPEC.read_text())
        self.cfg = {'image': 'ghcr.io/teslaeco/worldifact-runpod3d@sha256:' + 'a' * 64,
            'jobId': self.spec['jobId'], 'specSha256': hashlib.sha256(operator.SPEC.read_bytes()).hexdigest(),
            'expiresAtUnix': 1792378800}
        self.env = {'GITHUB_RUN_ID': '39199999999',
            'ARTIFACT_S3_ENDPOINT': 'https://' + 'a' * 32 + '.r2.cloudflarestorage.com',
            'ARTIFACT_BUCKET': 'private-fixture', 'ARTIFACT_REGION': 'auto',
            'ARTIFACT_ACCESS_KEY_ID': 'fixture-access', 'ARTIFACT_SECRET_ACCESS_KEY': 'fixture-secret'}
        self.store = MemoryStore()
        self.wall = 1792360000

    def run_operator(self, api, wall=None):
        with patch.object(operator, 'validate_inputs'), patch.object(operator, 'local_json'):
            return operator.execute(self.store, self.spec, self.cfg, api, self.env,
                clock=lambda: 100, wall=lambda: self.wall if wall is None else wall,
                sleep=lambda seconds: None)

    def mutations(self, api):
        return [(method, path) for _, method, path, _ in api.calls if method != 'GET']

    def test_success_uses_one_worker_one_dispatch_and_only_owned_cleanup(self):
        api = ProviderFixture(self.spec, self.cfg, self.store)
        proof = self.run_operator(api)
        self.assertEqual(proof['state'], 'QUALIFICATION_REVIEW_REQUIRED')
        self.assertTrue(proof['cleanup']['deleted'])
        self.assertEqual(self.mutations(api), [
            ('POST', '/v2/serverless'), ('POST', '/v2/new-endpoint-12345/run'),
            ('DELETE', '/v2/serverless/new-endpoint-12345')])
        body = next(body for _, method, path, body in api.calls if method == 'POST' and path == '/v2/serverless')
        self.assertEqual(body['workers'], {'min': 0, 'max': 1, 'idleTimeout': 5})
        self.assertEqual(body['gpu']['count'], 1)
        self.assertEqual(body['mounts'], {'network': [], 'global': []})
        self.assertFalse(any('unrelated-12345' in path for method, path in self.mutations(api)))

    def test_repeated_claim_never_creates_endpoint_or_submits(self):
        self.store.values[operator.prefix(self.spec) + 'operator-run-claim.json'] = {'existing': True}
        api = ProviderFixture(self.spec, self.cfg, self.store)
        with self.assertRaisesRegex(Refused, 'PAID_RUN_ALREADY_CLAIMED_NO_RETRY'):
            self.run_operator(api)
        self.assertEqual(self.mutations(api), [])

    def test_transient_final_read_retries_reads_only_after_one_paid_request(self):
        original_read = self.store.read
        attempts = []
        def interrupted_read(key, limit):
            if key == operator.prefix(self.spec) + 'result.json':
                attempts.append(key)
                if len(attempts) == 1:
                    raise TimeoutError('private transport details must not be exposed')
            return original_read(key, limit)
        self.store.read = interrupted_read
        api = ProviderFixture(self.spec, self.cfg, self.store)
        proof = self.run_operator(api)
        self.assertEqual(proof['state'], 'QUALIFICATION_REVIEW_REQUIRED')
        self.assertEqual(len(attempts), 2)
        self.assertEqual(self.mutations(api), [
            ('POST', '/v2/serverless'), ('POST', '/v2/new-endpoint-12345/run'),
            ('DELETE', '/v2/serverless/new-endpoint-12345')])

    def test_persistent_final_read_failure_is_bounded_and_keeps_cleanup(self):
        original_read = self.store.read
        attempts = []
        def unavailable_read(key, limit):
            if key == operator.prefix(self.spec) + 'result.json':
                attempts.append(key)
                raise TimeoutError('private transport details must not be exposed')
            return original_read(key, limit)
        self.store.read = unavailable_read
        api = ProviderFixture(self.spec, self.cfg, self.store)
        proof = self.run_operator(api)
        self.assertEqual(len(attempts), 3)
        self.assertEqual(proof['state'], 'FAILED_RECONCILE')
        self.assertEqual(proof['failurePhase'], 'DURABLE_RESULT')
        self.assertEqual(proof['failure'], 'DURABLE_RESULT_READ_UNAVAILABLE')
        self.assertEqual(proof['failureType'], 'Refused')
        self.assertNotIn('private transport', json.dumps(proof))
        self.assertTrue(proof['cleanup']['deleted'])
        self.assertEqual(sum(method == 'POST' and path.endswith('/run')
                             for method, path in self.mutations(api)), 1)

    def test_unknown_create_is_reconciled_without_a_second_post(self):
        api = ProviderFixture(self.spec, self.cfg, self.store, mode='unknown_create')
        proof = self.run_operator(api)
        self.assertEqual(proof['failure'], 'PROVIDER_WRITE_RESULT_UNKNOWN')
        self.assertTrue(proof['cleanup']['deleted'])
        self.assertEqual(self.mutations(api), [
            ('POST', '/v2/serverless'), ('DELETE', '/v2/serverless/new-endpoint-12345')])

    def test_unknown_paid_submit_is_not_retried(self):
        api = ProviderFixture(self.spec, self.cfg, self.store, mode='unknown_submit')
        proof = self.run_operator(api)
        self.assertEqual(proof['failurePhase'], 'SUBMIT')
        self.assertTrue(proof['cleanup']['deleted'])
        self.assertEqual(sum(method == 'POST' and path.endswith('/run')
                             for method, path in self.mutations(api)), 1)

    def test_ambiguous_delete_uses_reads_only_after_single_delete(self):
        api = ProviderFixture(self.spec, self.cfg, self.store, mode='unknown_delete')
        proof = self.run_operator(api)
        self.assertTrue(proof['cleanup']['deleted'])
        self.assertTrue(proof['cleanup']['deleteResponseAmbiguous'])
        self.assertEqual(sum(method == 'DELETE' for method, _ in self.mutations(api)), 1)

    def test_deadline_reserves_five_minutes_for_cleanup_before_any_mutation(self):
        api = ProviderFixture(self.spec, self.cfg, self.store)
        with self.assertRaisesRegex(Refused, 'INSUFFICIENT_OVERNIGHT_WINDOW'):
            self.run_operator(api, wall=1792378800 - self.spec['wallSeconds'] - 299)
        self.assertEqual(self.mutations(api), [])

    def test_earlier_activation_expiry_is_respected_after_source_reads(self):
        self.cfg['expiresAtUnix'] = self.wall + self.spec['wallSeconds'] + 299
        api = ProviderFixture(self.spec, self.cfg, self.store)
        with self.assertRaisesRegex(Refused, 'INSUFFICIENT_OVERNIGHT_WINDOW'):
            self.run_operator(api)
        self.assertEqual(self.mutations(api), [])

    def test_over_budget_price_never_creates_resource(self):
        api = ProviderFixture(self.spec, self.cfg, self.store)
        with patch.object(operator, 'gpu_price', return_value={'modeledExposureMicroUsd': 4000001}), \
                self.assertRaisesRegex(Refused, 'PRICE_EXCEEDS_OVERNIGHT_JOB_LIMIT'):
            self.run_operator(api)
        self.assertEqual(self.mutations(api), [])

    def test_cleanup_refuses_same_name_with_wrong_run_or_source_identity(self):
        for key, value in [('FOUR_VIEW_RUN_ID', 'some-other-run'),
                           ('FOUR_VIEW_JOB_ID', 'different-job'),
                           ('FOUR_VIEW_SCOPE', 'b' * 64)]:
            with self.subTest(key=key):
                api = ProviderFixture(self.spec, self.cfg, self.store)
                ep = operator.plan(self.spec, self.cfg, self.env, self.env['GITHUB_RUN_ID'])
                ep['id'] = 'new-endpoint-12345'; ep['env'][key] = value
                api.endpoint = ep
                with self.assertRaisesRegex(Refused, 'QUALIFICATION_OWNERSHIP_MISMATCH'):
                    operator.cleanup(api, self.spec, self.cfg, self.env['GITHUB_RUN_ID'], sleep=lambda s: None)
                self.assertEqual(self.mutations(api), [])

    def test_slow_deletion_reconciliation_is_bounded_and_never_redeletes(self):
        elapsed = [0]
        class SlowDeletion(ProviderFixture):
            def request(self, origin, method, path, body=None):
                elapsed[0] += 20
                if method == 'DELETE':
                    self.calls.append((origin, method, path, copy.deepcopy(body)))
                    return None  # Provider acknowledged, disappearance is delayed.
                return super().request(origin, method, path, body)
        api = SlowDeletion(self.spec, self.cfg, self.store)
        api.endpoint = {**operator.plan(self.spec, self.cfg, self.env, self.env['GITHUB_RUN_ID']),
                        'id': 'new-endpoint-12345'}
        def sleep(seconds):
            elapsed[0] += seconds
        with patch.object(operator.time, 'monotonic', side_effect=lambda: elapsed[0]):
            result = operator.cleanup(api, self.spec, self.cfg, self.env['GITHUB_RUN_ID'], sleep=sleep)
        self.assertFalse(result['deleted'])
        self.assertLessEqual(elapsed[0], 180)
        self.assertEqual(sum(method == 'DELETE' for method, _ in self.mutations(api)), 1)

    def test_missing_prior_cleanup_is_controlled_failure_before_reading_decoder(self):
        with patch('tools.print_generation.decoder_remesh.checked_read') as checked, \
                self.assertRaisesRegex(Refused, 'PRIOR_GPU_CLEANUP_REQUIRED'):
            operator.validate_inputs(self.store, self.spec)
        checked.assert_not_called()

    def test_wrong_completed_result_identity_never_becomes_qualified(self):
        for key, value in [('jobId', 'wrong-job'), ('scope', 'b' * 64),
                           ('purpose', 'NEW_MODEL_INFERENCE'), ('inferenceAttempts', 1)]:
            with self.subTest(key=key):
                self.store = MemoryStore()
                api = ProviderFixture(self.spec, self.cfg, self.store)
                api.result[key] = value
                proof = self.run_operator(api)
                self.assertEqual(proof['state'], 'FAILED_RECONCILE')
                self.assertTrue(proof['cleanup']['deleted'])


if __name__ == '__main__':
    unittest.main()
