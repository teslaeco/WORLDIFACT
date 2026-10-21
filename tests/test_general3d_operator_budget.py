"""Inert admission/receipt integration: no account API, storage or GPU calls."""
from contextlib import ExitStack, contextmanager, redirect_stdout
import copy
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.general3d import operator_budget as budget
from tools.general3d import prepare_owner_existing_r2 as preparation
from tools.general3d import runpod_once as runner

NOW = 1_792_557_000_000
JOB = 'd36f2ef3-0dc8-4a60-bcec-8362b4cab896'
SCOPE = preparation.OWNER_ACCOUNT_SHA256
PREFIX = f'jobs/{SCOPE}/{JOB}/'
ENV = {'GITHUB_REPOSITORY': 'teslaeco/WORLDIFACT', 'GITHUB_REF': 'refs/heads/main',
       'GITHUB_SHA': 'a' * 40, 'GITHUB_RUN_ID': '39500000000', 'GITHUB_RUN_ATTEMPT': '1',
       'GITHUB_EVENT_NAME': 'workflow_dispatch', 'GENERAL3D_CONFIRMATION': runner.CONFIRM,
       'GENERAL3D_JOB_ID': JOB, 'GENERAL3D_SCOPE': SCOPE,
       'GENERAL3D_APPROVED_IMAGE': preparation.IMAGE, 'GENERAL3D_APPROVED_LICENSES': 'true',
       'GENERAL3D_SM90_QUALIFIED': 'true', 'ARTIFACT_BUCKET': 'worldifact-artifacts',
       'ARTIFACT_S3_ENDPOINT': 'https://' + 'b' * 32 + '.r2.cloudflarestorage.com',
       'ARTIFACT_REGION': 'auto', 'ARTIFACT_ACCESS_KEY_ID': 'inert-account-test-access',
       'ARTIFACT_SECRET_ACCESS_KEY': 'inert-account-test-secret'}
RATE = {'pool': runner.POOL, 'rateUsdPerHour': 4.79, 'rateMicroUsdPerSecond': 1331}


def iso(milliseconds):
    return datetime.fromtimestamp(milliseconds / 1000, timezone.utc).isoformat().replace('+00:00', 'Z')


def request_fixture():
    intent = preparation.admission_intent(SCOPE, JOB)
    return {'revision': 'general3d-operator-budget-request-v1', 'terms': {
        'runId': budget.RUN_ID, 'approvalId': budget.APPROVAL_ID, 'jobId': JOB,
        'fingerprint': preparation.admission_fingerprint(SCOPE, JOB), 'image': preparation.IMAGE,
        'scope': SCOPE, 'capCents': 2000, 'breakdown': intent['breakdown']},
        'jobExpiresAt': NOW + 3600000,
        **{key: ENV[name] for key, name in budget.CONTEXT.items()}}


def receipt_fixture(request=None):
    request = request or request_fixture()
    return {'revision': 'general3d-operator-dispatch-budget-v1',
            'terms': copy.deepcopy(request['terms']), 'jobExpiresAt': request['jobExpiresAt'],
            **{key: request[key] for key in budget.CONTEXT}, 'ownerScopeSha256': SCOPE,
            'fundingMode': 'operator-funded', 'pointDebit': 0, 'pointHold': 0,
            'fresh': True, 'repeated': False, 'cleanupConfirmed': True,
            'reservationAt': iso(NOW - 1000), 'verifiedAt': iso(NOW),
            'dispatchExpiresAt': iso(NOW + 60000)}


class IsolatedTest(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        directory = self.stack.enter_context(tempfile.TemporaryDirectory())
        original = Path.cwd()
        os.chdir(directory)
        self.stack.callback(os.chdir, original)
        self.now = NOW
        self.stack.enter_context(patch.object(budget.time, 'time', side_effect=lambda: self.now / 1000))
        self.stack.enter_context(patch('socket.create_connection', side_effect=AssertionError('No network permitted')))
        self.stack.enter_context(patch.dict(os.environ, ENV, clear=True))
        self.stack.enter_context(redirect_stdout(io.StringIO()))


class AuthoritativeReceiptTests(IsolatedTest):
    def test_fresh_exact_receipt_binds_only_the_reserved_admission(self):
        request = request_fixture()
        authority = budget.validate_receipt(receipt_fixture(request), request, ENV)
        self.assertEqual(authority['jobId'], JOB)
        self.assertEqual(authority['scope'], SCOPE)
        self.assertEqual(authority['admissionFingerprint'], preparation.admission_fingerprint(SCOPE, JOB))
        self.assertEqual(authority['capCents'], 2000)
        preparation.verified_budget_authority(authority, SCOPE, JOB)

    def test_wrong_owner_job_fingerprint_and_paid_terms_are_refused(self):
        request = request_fixture()
        for field, value in [('scope', 'b' * 64), ('jobId', '2156e61b-32f1-4d5f-a078-c7935ca26a95'),
                             ('fingerprint', 'c' * 64), ('image', preparation.IMAGE[:-1] + '0'),
                             ('capCents', 1999)]:
            receipt = receipt_fixture(request)
            receipt['terms'][field] = value
            with self.subTest(field=field), self.assertRaises(budget.BudgetUnconfirmed):
                budget.validate_receipt(receipt, request, ENV)
        receipt = receipt_fixture(request)
        receipt['ownerScopeSha256'] = 'b' * 64
        with self.assertRaises(budget.BudgetUnconfirmed):
            budget.validate_receipt(receipt, request, ENV)

    def test_cross_run_receipts_repeats_and_unconfirmed_cleanup_are_refused(self):
        request = request_fixture()
        changes = [('githubRepository', 'foreign/repository'), ('githubRef', 'refs/heads/foreign'),
                   ('githubSha', 'b' * 40), ('githubRunId', '39500000001'),
                   ('fresh', False), ('repeated', True), ('cleanupConfirmed', False),
                   ('pointDebit', 1), ('pointHold', False), ('fundingMode', 'customer-funded')]
        for field, value in changes:
            with self.subTest(field=field), self.assertRaises(budget.BudgetUnconfirmed):
                budget.validate_receipt({**receipt_fixture(request), field: value}, request, ENV)

    def test_stale_future_malformed_or_extended_receipt_cannot_admit(self):
        request = request_fixture()
        receipt = receipt_fixture(request)
        for now in (NOW - 1, NOW + 60000, NOW + 3600001):
            with self.subTest(now=now), self.assertRaises(budget.BudgetUnconfirmed):
                budget.validate_receipt(receipt, request, ENV, now_ms=now)
        for change in ({'reservationAt': iso(NOW + 1)}, {'verifiedAt': iso(NOW + 1)},
                       {'dispatchExpiresAt': iso(NOW + 60001)}, {'dispatchExpiresAt': 'tomorrow'},
                       {'dispatchExpiresAt': NOW + 60000}, {'verifiedAt': iso(NOW)[:-1]}):
            with self.subTest(change=change), self.assertRaises(budget.BudgetUnconfirmed):
                budget.validate_receipt({**receipt, **change}, request, ENV)
        altered = copy.deepcopy(request)
        altered['jobExpiresAt'] = NOW + 1000
        with self.assertRaises(budget.BudgetUnconfirmed):
            budget.validate_receipt(receipt_fixture(altered), altered, ENV)

    def test_receipt_must_be_private_regular_single_link_file(self):
        path = Path('receipt.json')
        path.write_text(json.dumps(receipt_fixture()))
        path.chmod(0o600)
        self.assertEqual(budget.read_receipt(path), receipt_fixture())
        path.chmod(0o644)
        with self.assertRaises(budget.BudgetUnconfirmed):
            budget.read_receipt(path)
        path.chmod(0o600)
        link = Path('linked.json')
        link.symlink_to(path)
        with self.assertRaises(budget.BudgetUnconfirmed):
            budget.read_receipt(link)
        os.link(path, Path('hardlinked.json'))
        with self.assertRaises(budget.BudgetUnconfirmed):
            budget.read_receipt(path)

    def test_successful_inert_bridge_creates_exclusive_private_request_and_validates_readback(self):
        calls = []
        def execute(argv, **options):
            calls.append(argv)
            self.assertEqual(Path(argv[1]).name, 'reserve-operator-budget-preview.mjs')
            self.assertEqual(options['timeout'], 180)
            self.assertEqual(budget.REQUEST.stat().st_mode & 0o777, 0o600)
            request = json.loads(budget.REQUEST.read_text())
            self.assertEqual(request, request_fixture())
            with budget.RECEIPT.open('x') as output:
                os.chmod(budget.RECEIPT, 0o600)
                json.dump(receipt_fixture(request), output)
            return SimpleNamespace(returncode=0)
        request, receipt, authority = budget.reserve(preparation.admission_intent(SCOPE, JOB),
            preparation.admission_fingerprint(SCOPE, JOB), NOW + 3600000, ENV, execute=execute)
        self.assertEqual(request, request_fixture())
        self.assertEqual(receipt, receipt_fixture())
        self.assertEqual(authority['capCents'], 2000)
        with self.assertRaises(budget.BudgetUnconfirmed):
            budget.reserve(preparation.admission_intent(SCOPE, JOB),
                preparation.admission_fingerprint(SCOPE, JOB), NOW + 3600000, ENV, execute=execute)
        self.assertEqual(len(calls), 1)

    def test_failed_or_timed_out_bridge_retains_request_and_cannot_automatically_retry(self):
        for failure in ('returncode', 'timeout'):
            with self.subTest(failure=failure):
                calls = []
                def execute(argv, **options):
                    calls.append(argv)
                    if failure == 'timeout':
                        raise subprocess.TimeoutExpired(argv, options['timeout'])
                    return SimpleNamespace(returncode=2)
                with self.assertRaises((budget.BudgetUnconfirmed, subprocess.TimeoutExpired)):
                    budget.reserve(preparation.admission_intent(SCOPE, JOB),
                        preparation.admission_fingerprint(SCOPE, JOB), NOW + 3600000, ENV, execute=execute)
                saved = budget.REQUEST.read_bytes()
                with self.assertRaises(budget.BudgetUnconfirmed):
                    budget.reserve(preparation.admission_intent(SCOPE, JOB),
                        preparation.admission_fingerprint(SCOPE, JOB), NOW + 3600000, ENV, execute=execute)
                self.assertEqual(budget.REQUEST.read_bytes(), saved)
                self.assertEqual(len(calls), 1)
                budget.REQUEST.unlink()  # Isolate the next inert failure fixture.


class InertStore:
    bucket = 'worldifact-artifacts'
    def __init__(self, events, on_write):
        self.events, self.on_write = events, on_write
        self.reads, self.writes = [], []
    def read(self, key, limit):
        self.reads.append(key)
        self.events.append('storage-read')
        return None
    def create_json(self, key, value):
        self.writes.append(key)
        self.events.append('storage-write')
        self.on_write(key)
        return True


class InertProvider:
    def __init__(self):
        self.calls = []
    def request(self, origin, method, path, body=None):
        self.calls.append((method, path))
        if method != 'GET':
            raise AssertionError('No provider mutation is permitted in budget tests')
        if path == '/v2/serverless':
            return {'endpoints': [], 'pagination': {'hasNextPage': False}}
        if path == '/v2/pods':
            return {'pods': [], 'pagination': {'hasNextPage': False}}
        if path == '/v2/network-volumes':
            return {'networkVolumes': [], 'pagination': {'hasNextPage': False}}
        if path.startswith('/v2/catalog/'):
            return {'gpus': [{'name': 'NVIDIA H100 SXM', 'memory': 80, 'pool': runner.POOL,
                             'availability': 'MEDIUM', 'price': {'serverless': 4.79}}]}
        raise AssertionError('Unexpected provider read')


class AdmissionOrderingTests(IsolatedTest):
    def setUp(self):
        super().setUp()
        self.events = []
        self.expire_on = None
        self.store = InertStore(self.events, self.on_write)
        self.api = InertProvider()
        self.stack.enter_context(patch.object(runner, 'Provider', return_value=self.api))
        self.stack.enter_context(patch.object(runner.S3Store, 'from_env', return_value=self.store))
        self.stack.enter_context(patch.object(sys, 'argv', ['runpod_once.py']))

    def on_write(self, key):
        if key == self.expire_on:
            self.now = NOW + 60001

    def install_reserved_source(self):
        request, receipt = request_fixture(), receipt_fixture()
        authority = budget.validate_receipt(receipt, request, ENV)
        def reserve(intent, fingerprint, expires, environment):
            self.assertEqual(intent, preparation.admission_intent(SCOPE, JOB))
            self.assertEqual(fingerprint, request['terms']['fingerprint'])
            self.assertEqual(expires, request['jobExpiresAt'])
            self.assertEqual(self.store.reads, [])
            self.assertEqual(self.store.writes, [])
            self.events.append('reserved')
            return request, receipt, authority
        @contextmanager
        def stage(store, scope, job_id, *, budget_authority, timestamp_ms):
            self.assertEqual(self.events, ['reserved'])
            self.assertEqual(budget_authority, authority)
            self.assertEqual((scope, job_id, timestamp_ms), (SCOPE, JOB, NOW))
            store.read('inert-existing-source', 100)
            self.events.append('staged')
            yield SimpleNamespace(job={'revision': runner.GENERIC_REVISION, 'jobId': JOB, 'scope': SCOPE,
                'reference': {'key': PREFIX + 'reference.png', 'sha256': '1' * 64},
                'mask': {'key': PREFIX + 'mask.png', 'sha256': '2' * 64},
                'planner': {'model': 'no-astra-image-conditioned', 'responseId': 'not-requested',
                            'referenceSha256': '1' * 64},
                'plan': {'subject': 'person', 'description': preparation.DESCRIPTION,
                         'preserve': ['original reference silhouette'],
                         'unseenSurfaces': 'INFERRED_FROM_SINGLE_VIEW_NOT_GENUINE_MULTIVIEW',
                         'makeStatus': 'NOT_VALIDATED'},
                'settings': preparation.admission_intent(SCOPE, JOB)['settings']})
        def commit(store, source, job, *, budget_authority):
            self.assertIn('reserved', self.events)
            self.assertIn('staged', self.events)
            self.assertEqual(budget_authority, {**authority, 'runtimeFingerprint': runner.fingerprint(job)})
            self.assertEqual(job['budget']['expiresAt'], request['jobExpiresAt'])
            runner.validate_job(job)
            self.events.append('committed')
            store.create_json(PREFIX + 'prepared-general3d.json', job)
        self.stack.enter_context(patch.object(budget, 'reserve', side_effect=reserve))
        self.stack.enter_context(patch.object(runner, 'stage_existing_source', side_effect=stage))
        self.stack.enter_context(patch.object(runner, 'commit_staged_source', side_effect=commit))

    def test_failed_reservation_means_no_source_read_write_or_provider_post(self):
        with patch.object(budget, 'reserve', side_effect=budget.BudgetUnconfirmed('INERT_ACCOUNT_REFUSED')):
            with self.assertRaises(budget.BudgetUnconfirmed):
                runner.main()
        self.assertEqual(self.store.reads, [])
        self.assertEqual(self.store.writes, [])
        self.assertTrue(self.api.calls)
        self.assertTrue(all(method == 'GET' for method, _ in self.api.calls))

    def test_staging_and_commit_follow_reservation_and_keep_one_runtime_envelope(self):
        self.install_reserved_source()
        job, prefix, request, receipt = runner.admit_prepared_job(self.store, runner.ident(ENV), ENV, RATE)
        self.assertEqual(self.events, ['reserved', 'storage-read', 'staged', 'committed', 'storage-write'])
        self.assertEqual(prefix, PREFIX)
        self.assertEqual(job['budget']['rateMicroUsdPerSecond'], RATE['rateMicroUsdPerSecond'])
        self.assertEqual(request['jobExpiresAt'], job['budget']['expiresAt'])
        self.assertEqual(receipt['terms']['fingerprint'], preparation.admission_fingerprint(SCOPE, JOB))
        self.assertEqual(self.api.calls, [])

    def test_receipt_expiring_during_source_commit_blocks_endpoint_creation(self):
        self.install_reserved_source()
        self.expire_on = PREFIX + 'prepared-general3d.json'
        with self.assertRaises(budget.BudgetUnconfirmed):
            runner.main()
        self.assertEqual(self.store.writes, [PREFIX + 'prepared-general3d.json'])
        self.assertTrue(all(method == 'GET' for method, _ in self.api.calls))
        self.assertFalse(runner.LOCAL.exists())

    def test_receipt_expiring_after_operator_claim_blocks_endpoint_creation_and_records_no_resource(self):
        self.install_reserved_source()
        self.expire_on = PREFIX + 'operator-run-claim.json'
        with self.assertRaises(SystemExit) as stopped:
            runner.main()
        self.assertEqual(stopped.exception.code, 2)
        self.assertTrue(all(method == 'GET' for method, _ in self.api.calls))
        self.assertIn(PREFIX + 'operator-run-claim.json', self.store.writes)
        receipt = json.loads(Path('general3d-gpu-receipt.json').read_text())
        self.assertEqual(receipt['cleanup'], {'deleted': True, 'notCreated': True})
        self.assertEqual(receipt['status'], 'REQUIRES_RECONCILIATION')
        self.assertEqual(receipt['operatorReservationCents'], 2000)
        self.assertFalse(runner.LOCAL.exists())


if __name__ == '__main__':
    unittest.main()
