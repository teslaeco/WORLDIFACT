"""Exercise paid mutation ambiguity, durable claims and owned-resource cleanup."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.runpod_h100_print import execute_front_print as op
from tools.runpod_owner_v3.execute import Refused


class Store:
    def __init__(self): self.data = {}
    def create_json(self, key, value):
        if key in self.data: return False
        self.data[key] = copy.deepcopy(value); return True
    def read(self, key, limit):
        return json.dumps(self.data[key]).encode() if key in self.data else None


class Provider:
    def __init__(self, mode='complete'):
        self.mode, self.endpoint, self.posts, self.deletes = mode, None, [], []
        self.result = {'state': 'QUALIFICATION_REVIEW_REQUIRED', 'printReady': False, 'productionEnabled': False}
    def request(self, origin, method, path, body=None):
        if method == 'POST':
            self.posts.append(path)
            if path == '/v2/serverless':
                self.endpoint = {**copy.deepcopy(body), 'id': 'candidate0001'}
                if self.mode == 'create_response_lost': raise Refused('PROVIDER_WRITE_RESULT_UNKNOWN')
                return self.endpoint
            if self.mode == 'submit_response_lost': raise Refused('PROVIDER_WRITE_RESULT_UNKNOWN')
            return {'id': 'providerjob0001'}
        if method == 'DELETE':
            self.deletes.append(path); self.endpoint = None
            if self.mode == 'delete_response_lost': raise Refused('PROVIDER_WRITE_RESULT_UNKNOWN')
            return None
        if path == '/v2/serverless':
            return {'endpoints': [self.endpoint] if self.endpoint else [], 'pagination': {'hasNextPage': False}}
        if '/status/' in path:
            return {'status': 'COMPLETED', 'output': self.result, 'executionTime': 1, 'delayTime': 0}
        return self.endpoint


class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads((ROOT / 'ops/ROBOT_FRONT_PRINT_QUALIFICATION_20261018.json').read_bytes())
        self.cfg = {'image': self.spec['baseImage'], 'specSha256': 'a' * 64}
        self.env = {'GITHUB_RUN_ID': '12345', 'ARTIFACT_S3_ENDPOINT': 'https://' + 'a' * 32 + '.r2.cloudflarestorage.com',
                    'ARTIFACT_BUCKET': 'test-bucket', 'ARTIFACT_ACCESS_KEY_ID': 'fixture',
                    'ARTIFACT_SECRET_ACCESS_KEY': 'fixture'}
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        for target, value in [('OUT', Path(self.temp.name)), ('validate_inputs', lambda *_: None),
                              ('inspect', lambda *_: {}), ('gpu_price', lambda *_: {'rateMicroUsdPerSecond': 1000})]:
            p = patch.object(op, target, value); p.start(); self.addCleanup(p.stop)

    def execute(self, mode):
        api, store = Provider(mode), Store()
        store.data[op.prefix(self.spec) + 'result.json'] = api.result
        result = op.execute(store, self.spec, self.cfg, api, self.env,
                            clock=lambda: 0, wall=lambda: 1000, sleep=lambda _: None)
        return api, store, result

    def test_one_generation_and_owned_endpoint_removed(self):
        api, store, result = self.execute('complete')
        self.assertEqual(len(api.posts), 2)
        self.assertEqual(len(api.deletes), 1)
        self.assertEqual(result['state'], 'QUALIFICATION_REVIEW_REQUIRED')
        self.assertTrue(result['cleanup']['deleted'])

    def test_lost_create_response_reconciles_and_deletes_without_retry(self):
        api, _, result = self.execute('create_response_lost')
        self.assertEqual(api.posts, ['/v2/serverless'])
        self.assertEqual(len(api.deletes), 1)
        self.assertTrue(result['cleanup']['deleted'])

    def test_lost_paid_submission_never_resubmits(self):
        api, store, result = self.execute('submit_response_lost')
        self.assertEqual(len(api.posts), 2)
        self.assertEqual(len(api.deletes), 1)
        self.assertIn(op.prefix(self.spec) + 'operator-dispatch-claim.json', store.data)
        self.assertEqual(result['failurePhase'], 'SUBMIT')

    def test_lost_delete_response_is_reconciled_by_read_only(self):
        api, _, result = self.execute('delete_response_lost')
        self.assertEqual(len(api.deletes), 1)
        self.assertTrue(result['cleanup']['deleteResponseAmbiguous'])

    def test_existing_durable_claim_prevents_any_provider_post(self):
        api, store = Provider(), Store()
        store.data[op.prefix(self.spec) + 'operator-run-claim.json'] = {'existing': True}
        with self.assertRaisesRegex(Refused, 'PAID_RUN_ALREADY_CLAIMED'):
            op.execute(store, self.spec, self.cfg, api, self.env)
        self.assertEqual(api.posts, [])

    def test_other_job_or_run_endpoint_cannot_be_deleted(self):
        api = Provider()
        api.endpoint = {**op.plan(self.spec, self.cfg, self.env, 'different-run'), 'id': 'candidate0001'}
        with self.assertRaisesRegex(Refused, 'OWNERSHIP_MISMATCH'):
            op.cleanup(api, self.spec, self.cfg, '12345', sleep=lambda _: None)
        self.assertEqual(api.deletes, [])


if __name__ == '__main__': unittest.main()
