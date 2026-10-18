import hashlib
import json
import unittest

from tools.print_ops import status_remesh as s
from tools.print_ops.execute_remesh import NAME
from tools.runpod_owner_v3.execute import REGISTRY


class Store:
    def __init__(self, values):
        self.values = {s.prefix(SPEC) + k: json.dumps(v).encode() for k, v in values.items()}
        self.reads = []

    def read(self, key, limit):
        self.reads.append(key)
        assert limit == s.MAX_JSON
        assert key[len(s.prefix(SPEC)):] in s.ALLOWED_RELATIVE
        return self.values.get(key)


SPEC = json.loads(s.SPEC.read_bytes())
CFG = json.loads(s.RUN.read_bytes())


def values():
    claim = {'jobId': s.EXPECTED_JOB, 'scope': s.EXPECTED_SCOPE, 'image': s.EXPECTED_IMAGE,
             'githubRunId': s.EXPECTED_RUN, 'automaticRetryAllowed': False}
    job = {'jobId': s.EXPECTED_JOB, 'scope': s.EXPECTED_SCOPE, 'specSha256': s.EXPECTED_SPEC_SHA, 'expiresAt': 1792378000}
    return {'operator-run-claim.json': claim,
            'operator-endpoint.json': {**claim, 'endpointId': 'exactendpoint'},
            'operator-provider-job.json': {'jobId': s.EXPECTED_JOB, 'endpointId': 'exactendpoint', 'providerId': 'exactproviderjob'},
            'operator-dispatch-claim.json': {'job': job, 'endpointId': 'exactendpoint'},
            'claim.json': {'job': job, 'image': s.EXPECTED_IMAGE, 'purpose': s.PURPOSE,
                           'automaticRetryAllowed': False, 'inferenceAttempts': 0}}


class Api:
    def __init__(self, absent=False, wrong_owner=False, state='IN_PROGRESS'):
        self.calls = []; self.absent = absent; self.wrong_owner = wrong_owner; self.state = state

    def request(self, origin, method, path):
        self.calls.append((origin, method, path))
        assert method == 'GET'
        if origin == s.CONTROL:
            if self.absent:
                return None
            return {'id': 'exactendpoint', 'name': NAME, 'image': s.EXPECTED_IMAGE, 'registry': REGISTRY,
                    'env': {'FOUR_VIEW_JOB_ID': s.EXPECTED_JOB, 'FOUR_VIEW_SCOPE': s.EXPECTED_SCOPE,
                            'FOUR_VIEW_IMAGE': s.EXPECTED_IMAGE,
                            'FOUR_VIEW_RUN_ID': 'different' if self.wrong_owner else s.EXPECTED_RUN,
                            'ARTIFACT_SECRET_ACCESS_KEY': 'NEVER_EXPOSE_THIS_CREDENTIAL'}}
        if '/status/' in path:
            return {'status': self.state, 'delayTime': 42, 'executionTime': 100,
                    'output': {'rawModel': 'NEVER_EXPOSE_MODEL', 'privateKey': 'NEVER_EXPOSE_PRIVATE_PATH'}}
        return {'workers': {'running': 1, 'secret': 'NEVER_EXPOSE_HEALTH'}, 'jobs': {'inProgress': 1}}


class RemeshObserverTest(unittest.TestCase):
    def test_configuration_binds_exact_paid_run_spec_and_image(self):
        self.assertEqual(s.validate_configuration(s.activation_template(), s.SPEC.read_bytes(), CFG), SPEC)
        wrong = s.activation_template(); wrong['expectedRunId'] = '1'
        with self.assertRaises(s.ObservationError):
            s.validate_configuration(wrong, s.SPEC.read_bytes(), CFG)

    def test_provider_wrapper_rejects_all_writes_and_account_inventory(self):
        api = Api(); reader = s.ReadOnlyProvider(api)
        for origin, method, path, body in ((s.CONTROL, 'DELETE', '/v2/serverless/exactendpoint', None),
                (s.RUNTIME, 'POST', '/v2/exactendpoint/run', {}), (s.CONTROL, 'GET', '/v2/serverless', None)):
            with self.assertRaises(s.ObservationError):
                reader.request(origin, method, path, body)
        self.assertEqual(api.calls, [])

    def test_unbound_run_makes_no_provider_or_checkpoint_request(self):
        data = values(); data['operator-run-claim.json']['githubRunId'] = 'old-run'
        store, api = Store(data), Api()
        report = s.observe(store, api, SPEC, CFG)
        self.assertEqual(api.calls, []); self.assertEqual(len(store.reads), 1)
        self.assertEqual(report['provider']['status'], 'UNKNOWN')

    def test_runtime_queries_require_exact_endpoint_and_provider_receipts(self):
        data = values(); del data['operator-provider-job.json']
        api = Api(); report = s.observe(Store(data), api, SPEC, CFG)
        self.assertEqual(api.calls, [])
        self.assertIn('PROVIDER_NOT_QUERIED_WITHOUT_EXACT_ENDPOINT_DISPATCH_AND_JOB_RECEIPTS', report['issues'])
        api = Api(wrong_owner=True); report = s.observe(Store(values()), api, SPEC, CFG)
        self.assertEqual(len(api.calls), 1); self.assertEqual(report['provider']['status'], 'UNKNOWN')

    def test_provider_completed_does_not_become_durable_or_print_success_and_output_is_redacted(self):
        api = Api(state='COMPLETED'); report = s.observe(Store(values()), api, SPEC, CFG)
        self.assertEqual(len(api.calls), 3); self.assertEqual(report['provider']['status'], 'COMPLETED')
        self.assertEqual(report['terminal']['resultState'], 'UNKNOWN'); self.assertFalse(report['printReady'])
        encoded = json.dumps(report)
        for private in ('NEVER_EXPOSE', 'jobs/', s.EXPECTED_IMAGE, 'exactendpoint', 'exactproviderjob'):
            self.assertNotIn(private, encoded)

    def test_old_cleanup_and_missing_endpoint_do_not_fabricate_current_cleanup_receipt(self):
        data = values(); data['independent-cleanup.json'] = {'jobId': s.EXPECTED_JOB, 'scope': s.EXPECTED_SCOPE,
            'githubRunId': 'prior-admission-run', 'deleted': True}
        store, api = Store(data), Api(absent=True); report = s.observe(store, api, SPEC, CFG)
        self.assertEqual(len(api.calls), 1); self.assertFalse(report['provider']['endpointPresent'])
        self.assertEqual(report['cleanup']['state'], 'UNKNOWN')
        self.assertNotIn(s.prefix(SPEC) + 'independent-cleanup.json', store.reads)

    def test_current_run_independent_cleanup_is_bound_and_preferred(self):
        data = values()
        current = 'independent-cleanup/' + s.EXPECTED_RUN + '.json'
        data[current] = {'jobId': s.EXPECTED_JOB, 'scope': s.EXPECTED_SCOPE,
            'githubRunId': s.EXPECTED_RUN, 'deleted': True}
        data['operator-cleanup.json'] = {'jobId': s.EXPECTED_JOB, 'scope': s.EXPECTED_SCOPE,
            'githubRunId': s.EXPECTED_RUN, 'deleted': False}
        report = s.observe(Store(data), Api(absent=True), SPEC, CFG)
        self.assertEqual(report['cleanup'], {'state': 'RECEIPT_CONFIRMS_ABSENT',
            'currentRunReceiptPresent': True, 'independent': True})
        data[current]['githubRunId'] = '39175580032'
        data['operator-cleanup.json']['githubRunId'] = '39175580032'
        report = s.observe(Store(data), Api(absent=True), SPEC, CFG)
        self.assertEqual(report['cleanup']['state'], 'UNKNOWN')
        self.assertIn('STALE_OR_UNBOUND_CLEANUP_RECEIPT_IGNORED', report['issues'])

    def test_source_small_report_is_hash_bound_without_reading_decoder_bytes(self):
        data = values()
        source = {'source': s.SOURCE, 'actualHashVerified': True, 'sourceNamespaceUnchanged': True,
                  'inferenceAttempts': 0, 'rawTriangles': 7811304, 'nativeResolution': 1536}
        raw = json.dumps(source).encode()
        data['source-verified.json'] = source
        data['checkpoints/source-verified.json.json'] = {'jobId': s.EXPECTED_JOB,
            'sourceDecoderSha256': s.SOURCE['decoder']['sha256'], 'artifact': {
                'key': s.prefix(SPEC) + 'source-verified.json', 'bytes': len(raw),
                'sha256': hashlib.sha256(raw).hexdigest(), 'mime': 'application/json'}}
        store = Store(data); report = s.observe(store, Api(), SPEC, CFG)
        self.assertEqual(report['source'], 'WORKER_HASH_VERIFIED_ORIGINAL_DECODER_UNCHANGED')
        self.assertEqual(report['checkpointCountValid'], 1); self.assertEqual(report['modelBytesRead'], 0)
        self.assertFalse(any(k.endswith(('.npz', '.glb')) for k in store.reads))
        data['source-verified.json']['rawTriangles'] = 1
        report = s.observe(Store(data), Api(), SPEC, CFG)
        self.assertEqual(report['source'], 'UNKNOWN')

    def test_mismatched_worker_claim_blocks_checkpoint_trust(self):
        data = values(); data['claim.json']['image'] = 'wrong-image'
        store = Store(data); report = s.observe(store, Api(), SPEC, CFG)
        self.assertEqual(report['workerClaim'], 'UNKNOWN'); self.assertEqual(report['checkpointCountValid'], 0)
        self.assertFalse(any('/checkpoints/' in key for key in store.reads))


if __name__ == '__main__':
    unittest.main()
