"""Inert full-preparation persistence tests; no site packages or provider calls."""
from contextlib import ExitStack
from datetime import datetime, timezone
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.general3d import prepare_owner_existing_r2 as preparation

NOW = 1_792_557_000_000
JOB = '2156e61b-32f1-4d5f-a078-c7935ca26a95'
SCOPE = preparation.OWNER_ACCOUNT_SHA256
PREFIX = f'jobs/{SCOPE}/{JOB}/'
ENV = {'GITHUB_REPOSITORY': 'teslaeco/WORLDIFACT', 'GITHUB_REF': 'refs/heads/reviewed-preparation',
       'GITHUB_SHA': 'a' * 40, 'GITHUB_RUN_ID': '39500000000', 'GITHUB_RUN_ATTEMPT': '1'}


class InertStore:
    bucket = 'worldifact-artifacts'

    def __init__(self):
        self.data = {}
        self.writes = []
        self.fail = None
        self.hide = None
        self.reads = []

    def read(self, key, limit):
        self.reads.append(key)
        if key == self.hide:
            return None
        raw = self.data.get(key)
        if raw is not None and len(raw) > limit:
            raise ValueError('Inert bounded GET refused oversized object')
        return raw

    def create_json(self, key, value):
        if key in self.data:
            return False
        self.writes.append(key)
        self.data[key] = json.dumps(value).encode()
        if self.fail == key:
            raise OSError('Committed storage write with lost acknowledgement')
        return True

    def put_file(self, key, path, mime):
        if key in self.data:
            raise AssertionError('Conditional object replacement refused')
        assert path.stat().st_mode & 0o777 == 0o600
        assert PREFIX + preparation.PREPARATION_CLAIM in self.data
        raw = path.read_bytes()
        self.writes.append(key)
        self.data[key] = raw
        if self.fail == key:
            raise OSError('Committed upload with lost acknowledgement')
        return {'key': key, 'bytes': len(raw), 'sha256': preparation.digest(raw), 'mime': mime}


class ExistingSourcePreparation(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.store = InertStore()
        self.source = b'Inert archive bytes: checked against this exact fixture hash.'
        self.masks = b'Inert mask archive bytes: separate fixture identity.'
        self.reference = b'Explicit inert PNG decode fixture: front reference.'
        self.mask = b'Explicit inert PNG decode fixture: front mask.'
        self.store.data[preparation.PREFIX + preparation.SOURCE_NAME] = self.source
        self.store.data[preparation.PREFIX + preparation.MASK_NAME] = self.masks
        for name, value in {'SOURCE_BYTES': len(self.source), 'SOURCE_SHA': preparation.digest(self.source),
                            'MASK_BYTES': len(self.masks), 'MASK_SHA': preparation.digest(self.masks)}.items():
            self.stack.enter_context(patch.object(preparation, name, value))
        # Existing source-contract tests cover archive/PNG/mask decoding. Here
        # only those decoders are inert; source hashes, original prepare(),
        # immutable claims, full byte readbacks and rerun refusal execute live.
        self.decode = self.stack.enter_context(patch.object(preparation, 'validated_front_images',
                                               return_value=(self.reference, self.mask)))
        self.stack.enter_context(patch.object(preparation.prepare_private, 'check_image', return_value=(256, 256)))
        self.stack.enter_context(patch('socket.create_connection', side_effect=AssertionError('No network in tests')))
        self.frozen_job = None

    def authority(self, job=None):
        authority = {'revision': 'general3d-verified-budget-v1', 'jobId': JOB, 'scope': SCOPE,
                     'admissionFingerprint': preparation.admission_fingerprint(SCOPE, JOB),
                     'capCents': 2000, 'gpuCents': 600, 'storageCents': 1400}
        if job is not None:
            authority['runtimeFingerprint'] = preparation.prepare_private.fingerprint(job)
        return authority

    def stage(self, *, now=NOW, scope=SCOPE, authority=None):
        return preparation.stage_existing_source(self.store, scope, JOB, timestamp_ms=now,
            budget_authority=self.authority() if authority is None else authority)

    def prepare(self, *, now=NOW):
        with self.stage(now=now) as staged:
            if self.frozen_job is None:
                self.frozen_job = copy.deepcopy(staged.job)
            return preparation.commit_staged_source(self.store, staged, self.frozen_job,
                budget_authority=self.authority(self.frozen_job), timestamp_ms=now)

    def test_complete_preparation_binds_source_and_is_read_only_on_rerun(self):
        original_sources = dict(self.store.data)
        result = self.prepare()
        self.assertEqual(result['r2Writes'], 4)
        self.assertTrue(result['budgetAdmissionGranted'])
        self.assertFalse(result['gpuStarted'])
        self.assertFalse(result['trueMultiviewConditioning'])
        self.assertEqual(self.store.data[PREFIX + 'reference.png'], self.reference)
        self.assertEqual(self.store.data[PREFIX + 'mask.png'], self.mask)
        job = json.loads(self.store.data[PREFIX + 'prepared-general3d.json'])
        claim = json.loads(self.store.data[PREFIX + preparation.PREPARATION_CLAIM])
        self.assertEqual(job['scope'], SCOPE)
        self.assertEqual(job['jobId'], JOB)
        self.assertEqual(claim['fingerprint'], result['fingerprint'])
        self.assertEqual(job['planner']['model'], 'no-astra-image-conditioned')
        self.assertEqual(job['settings']['textureSize'], 8192)
        writes = list(self.store.writes)
        # Even after the historical preparation budget expires, reconciliation
        # leaves its terms untouched; live dispatch must make a new quote.
        again = self.prepare(now=NOW + 7200000)
        self.assertTrue(again['readOnlyReconciliation'])
        self.assertEqual(again['r2Writes'], 0)
        self.assertEqual(again['fingerprint'], result['fingerprint'])
        self.assertEqual(self.store.writes, writes)
        self.assertEqual({key: self.store.data[key] for key in original_sources}, original_sources)

    def test_wrong_owner_and_unknown_account_scope_never_read_or_write_sources(self):
        with patch.object(self.store, 'read', side_effect=AssertionError('Must fail before storage')):
            for scope in ('a' * 64, preparation.SOURCE_SHA, None):
                with self.assertRaisesRegex(preparation.PreparationRefused, 'AUTHENTICATED_OWNER_JOB_REQUIRED'):
                    with self.stage(scope=scope):
                        self.fail('Invalid owner must not stage')
        self.assertEqual(self.store.writes, [])

    def test_stage_has_no_r2_writes_and_private_files_are_removed_after_context(self):
        with self.stage() as staged:
            self.assertEqual(staged.reference_file.read_bytes(), self.reference)
            self.assertEqual(staged.mask_file.read_bytes(), self.mask)
            self.assertEqual(staged.reference_file.stat().st_mode & 0o777, 0o600)
            self.assertEqual(staged.mask_file.stat().st_mode & 0o777, 0o600)
            self.assertEqual(staged.receipt['r2Writes'], 0)
            paths = (staged.reference_file, staged.mask_file)
        self.assertTrue(all(not path.exists() for path in paths))
        self.assertEqual(self.store.writes, [])

    def test_unreserved_or_changed_authority_cannot_read_private_r2(self):
        for authority in ({}, {**self.authority(), 'scope': 'b' * 64},
                          {**self.authority(), 'admissionFingerprint': 'a' * 64},
                          {**self.authority(), 'capCents': 1999},
                          {**self.authority(), 'gpuCents': True}):
            with self.subTest(authority=authority):
                with self.assertRaisesRegex(preparation.PreparationRefused, 'AUTHORITATIVE_BUDGET_RESERVATION_REQUIRED'):
                    with self.stage(authority=authority):
                        self.fail('No unreserved R2 read')
        self.assertEqual(self.store.reads, [])
        self.assertEqual(self.store.writes, [])

    def test_legacy_prepare_has_no_storage_access_or_write(self):
        with self.assertRaisesRegex(preparation.PreparationRefused, 'BUDGETED_STAGED_COMMIT_REQUIRED'):
            preparation.prepare_existing(self.store, SCOPE, JOB, timestamp_ms=NOW)
        self.assertEqual(self.store.reads, [])
        self.assertEqual(self.store.writes, [])

    def test_frozen_quoted_runtime_commits_only_under_matching_budget_authority(self):
        with self.stage() as staged:
            quoted = copy.deepcopy(staged.job)
            quoted['budget']['rateMicroUsdPerSecond'] = 1334
            quoted['budget']['expiresAt'] = NOW + 3500000
            with self.assertRaisesRegex(preparation.PreparationRefused, 'AUTHORITATIVE_BUDGET_RESERVATION_REQUIRED'):
                preparation.commit_staged_source(self.store, staged, quoted,
                    budget_authority=self.authority(staged.job), timestamp_ms=NOW)
            self.assertEqual(self.store.writes, [])
            result = preparation.commit_staged_source(self.store, staged, quoted,
                budget_authority=self.authority(quoted), timestamp_ms=NOW)
            self.assertEqual(result['fingerprint'], preparation.prepare_private.fingerprint(quoted))
            self.assertEqual(json.loads(self.store.data[PREFIX + 'prepared-general3d.json']), quoted)
            self.assertNotEqual(result['admissionFingerprint'], result['fingerprint'])

    def test_mutated_staged_geometry_settings_or_private_pixels_are_refused(self):
        with self.stage() as staged:
            # Even simultaneous mutation of the exposed stage and submitted
            # envelope cannot alter the immutable staged intent.
            staged.job['plan']['description'] = 'A different object after admission.'
            with self.assertRaisesRegex(preparation.PreparationRefused, 'PREPARATION_SCOPE_CHANGED'):
                preparation.commit_staged_source(self.store, staged, staged.job,
                    budget_authority=self.authority(staged.job), timestamp_ms=NOW)
            original = json.loads(staged.immutable_job_json)
            staged.reference_file.write_bytes(b'x' * len(self.reference))
            with self.assertRaisesRegex(preparation.PreparationRefused, 'STAGED_IMAGE_CHANGED'):
                preparation.commit_staged_source(self.store, staged, original,
                    budget_authority=self.authority(original), timestamp_ms=NOW)
        self.assertEqual(self.store.writes, [])

    def test_reservation_does_not_allow_changed_execution_bounds_or_expired_new_commit(self):
        with self.stage() as staged:
            changed = copy.deepcopy(staged.job)
            changed['budget']['executionSeconds'] = 900
            with self.assertRaisesRegex(preparation.PreparationRefused, 'RESERVED_EXECUTION_BOUNDS_CHANGED'):
                preparation.commit_staged_source(self.store, staged, changed,
                    budget_authority=self.authority(changed), timestamp_ms=NOW)
            with self.assertRaisesRegex(ValueError, 'INVALID_OR_EXPIRED_BUDGET'):
                preparation.commit_staged_source(self.store, staged, staged.job,
                    budget_authority=self.authority(staged.job), timestamp_ms=NOW + 3600001)
        self.assertEqual(self.store.writes, [])

    def test_admission_intent_is_pure_complete_and_independent_of_runtime_quote(self):
        intent = preparation.admission_intent(SCOPE, JOB)
        expected = preparation.digest(json.dumps(intent, sort_keys=True, separators=(',', ':')).encode())
        self.assertEqual(expected, preparation.admission_fingerprint(SCOPE, JOB))
        self.assertEqual(intent['sourceArchive']['sha256'], preparation.SOURCE_SHA)
        self.assertEqual(intent['maskArchive']['sha256'], preparation.MASK_SHA)
        self.assertEqual(sum(intent['breakdown'].values()), intent['capCents'])
        self.assertEqual((intent['pointDebit'], intent['pointHold']), (0, 0))
        self.assertEqual(self.store.reads, [])

    def test_source_hash_mismatch_blocks_before_decoding_and_claiming(self):
        self.store.data[preparation.PREFIX + preparation.SOURCE_NAME] = b'x' * len(self.source)
        with self.assertRaisesRegex(preparation.PreparationRefused, 'PRIVATE_SOURCE_OR_READBACK_MISMATCH'):
            self.prepare()
        self.decode.assert_not_called()
        self.assertEqual(self.store.writes, [])

    def test_provider_operation_marker_blocks_preparation(self):
        for marker in preparation.CLAIMS:
            with self.subTest(marker=marker):
                self.store.data[PREFIX + marker] = b'{}'
                with self.assertRaisesRegex(preparation.PreparationRefused, 'PROVIDER_OPERATION_RECONCILE_FIRST'):
                    self.prepare()
                del self.store.data[PREFIX + marker]
        self.assertEqual(self.store.writes, [])

    def test_partial_preexisting_upload_is_not_filled_in(self):
        self.store.data[PREFIX + 'reference.png'] = self.reference
        with self.assertRaisesRegex(preparation.PreparationRefused, 'PARTIAL_PREPARATION_RECONCILE_ONLY'):
            self.prepare()
        self.assertEqual(self.store.writes, [])

    def test_lost_claim_acknowledgement_is_not_retried(self):
        self.store.fail = PREFIX + preparation.PREPARATION_CLAIM
        with self.assertRaises(OSError):
            self.prepare()
        writes = list(self.store.writes)
        self.assertEqual(writes, [PREFIX + preparation.PREPARATION_CLAIM])
        with self.assertRaisesRegex(preparation.PreparationRefused, 'PARTIAL_PREPARATION_RECONCILE_ONLY'):
            self.prepare()
        self.assertEqual(self.store.writes, writes)

    def test_concurrent_preparation_claim_is_preserved_without_image_writes(self):
        create = self.store.create_json
        def conflict(key, value):
            if key == PREFIX + preparation.PREPARATION_CLAIM:
                self.store.data[key] = b'{"concurrent":"preserve"}'
            return create(key, value)
        with patch.object(self.store, 'create_json', side_effect=conflict):
            with self.assertRaisesRegex(preparation.PreparationRefused, 'PREPARATION_ALREADY_CLAIMED_RECONCILE_ONLY'):
                self.prepare()
        self.assertEqual(self.store.writes, [])
        self.assertEqual(self.store.data[PREFIX + preparation.PREPARATION_CLAIM], b'{"concurrent":"preserve"}')
        self.assertNotIn(PREFIX + 'reference.png', self.store.data)

    def test_missing_claim_readback_stops_before_any_image_upload(self):
        self.store.hide = PREFIX + preparation.PREPARATION_CLAIM
        with self.assertRaisesRegex(preparation.PreparationRefused, 'PREPARATION_CLAIM_READBACK_UNCONFIRMED'):
            self.prepare()
        self.assertEqual(self.store.writes, [PREFIX + preparation.PREPARATION_CLAIM])
        self.assertNotIn(PREFIX + 'reference.png', self.store.data)

    def test_interrupted_upload_preserves_claim_and_never_reuploads(self):
        self.store.fail = PREFIX + 'reference.png'
        with self.assertRaises(OSError):
            self.prepare()
        writes = list(self.store.writes)
        self.assertEqual(len(writes), 2)
        with self.assertRaisesRegex(preparation.PreparationRefused, 'PARTIAL_PREPARATION_RECONCILE_ONLY'):
            self.prepare()
        self.assertEqual(self.store.writes, writes)
        self.assertNotIn(PREFIX + 'mask.png', self.store.data)

    def test_complete_receipt_with_lost_acknowledgement_reconciles_without_write(self):
        self.store.fail = PREFIX + 'prepared-general3d.json'
        with self.assertRaises(OSError):
            self.prepare()
        writes = list(self.store.writes)
        self.assertEqual(len(writes), 4)
        result = self.prepare()
        self.assertTrue(result['readOnlyReconciliation'])
        self.assertEqual(self.store.writes, writes)

    def test_full_image_readback_is_required_even_with_matching_upload_receipt(self):
        self.store.hide = PREFIX + 'reference.png'
        with self.assertRaisesRegex(preparation.PreparationRefused, 'PRIVATE_SOURCE_OR_READBACK_MISMATCH'):
            self.prepare()
        self.assertEqual(len(self.store.writes), 2)
        self.assertNotIn(PREFIX + 'prepared-general3d.json', self.store.data)

    def test_missing_prepared_receipt_readback_never_rewrites_committed_result(self):
        self.store.hide = PREFIX + 'prepared-general3d.json'
        with self.assertRaisesRegex(preparation.PreparationRefused, 'PREPARATION_RECEIPT_READBACK_UNCONFIRMED'):
            self.prepare()
        writes = list(self.store.writes)
        with self.assertRaisesRegex(preparation.PreparationRefused, 'PARTIAL_PREPARATION_RECONCILE_ONLY'):
            self.prepare()
        self.assertEqual(self.store.writes, writes)

    def test_changed_immutable_image_or_job_is_never_accepted_or_overwritten(self):
        self.prepare()
        writes = list(self.store.writes)
        self.store.data[PREFIX + 'reference.png'] = b'x' * len(self.reference)
        with self.assertRaisesRegex(preparation.PreparationRefused, 'IMMUTABLE_PREPARATION_CONFLICT'):
            self.prepare()
        self.store.data[PREFIX + 'reference.png'] = self.reference
        job = json.loads(self.store.data[PREFIX + 'prepared-general3d.json'])
        job['settings']['seed'] = 43
        self.store.data[PREFIX + 'prepared-general3d.json'] = json.dumps(job).encode()
        with self.assertRaisesRegex(preparation.PreparationRefused, 'IMMUTABLE_PREPARATION_CONFLICT'):
            self.prepare()
        self.assertEqual(self.store.writes, writes)


class OwnerReadStatus(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'owner-account-read-status.json'
        self.value = {'revision': 'worldifact-owner-account-read-status-v1', 'verified': True,
                      'ownerScopeSha256': SCOPE, 'snapshotComplete': True,
                      'readAt': datetime.fromtimestamp(NOW / 1000, timezone.utc).isoformat().replace('+00:00', 'Z'),
                      'githubRunId': ENV['GITHUB_RUN_ID'], 'githubRepository': ENV['GITHUB_REPOSITORY'],
                      'githubRef': ENV['GITHUB_REF'], 'githubSha': ENV['GITHUB_SHA']}

    def write(self):
        self.path.write_text(json.dumps(self.value))
        self.path.chmod(0o600)

    def verify(self, env=ENV, now=NOW):
        preparation.verified_owner_status(self.path, SCOPE, env, now_ms=now)

    def test_fresh_same_job_completed_owner_read_is_accepted(self):
        self.write()
        self.verify()

    def test_false_incomplete_wrong_owner_or_cross_run_status_is_refused(self):
        for key, value in [('verified', False), ('snapshotComplete', False), ('ownerScopeSha256', 'a' * 64),
                           ('githubRunId', '39500000001'), ('githubSha', 'b' * 40)]:
            original = self.value[key]
            self.value[key] = value
            self.write()
            with self.assertRaises(preparation.PreparationRefused):
                self.verify()
            self.value[key] = original

    def test_expired_or_future_status_is_refused(self):
        self.write()
        for now in (NOW + 300001, NOW - 30001):
            with self.assertRaisesRegex(preparation.PreparationRefused, 'VERIFIED_OWNER_READ_EXPIRED'):
                self.verify(now=now)

    def test_status_must_be_private_regular_file_and_trusted_workflow(self):
        self.write()
        self.path.chmod(0o644)
        with self.assertRaisesRegex(preparation.PreparationRefused, 'PRIVATE_OWNER_READ_STATUS_REQUIRED'):
            self.verify()
        self.path.chmod(0o600)
        with self.assertRaises(preparation.PreparationRefused):
            self.verify(env={**ENV, 'GITHUB_RUN_ATTEMPT': '2'})
        target = self.path.with_name('symlink.json')
        target.symlink_to(self.path)
        with self.assertRaisesRegex(preparation.PreparationRefused, 'PRIVATE_OWNER_READ_STATUS_REQUIRED'):
            preparation.verified_owner_status(target, SCOPE, ENV, now_ms=NOW)


if __name__ == '__main__':
    unittest.main()
