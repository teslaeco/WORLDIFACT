"""Real SQLite/files and price binders; no live service, provider or attestation.

Readiness is an explicit fixture. The native HTTP/Blender upgrade gates remain
separate; these tests never write an installed verification receipt.
"""
from contextlib import contextmanager
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import durable_admission
import standard_admission_patch as update

REPO = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
OWNER, FINGERPRINT = 'a' * 64, 'b' * 64
TIERS = (None,
         {'revision': 'studio-pricing-v1', 'tier': 'standard', 'points': 250, 'maxProviderCents': 200},
         {'revision': 'studio-pricing-v1', 'tier': 'extended', 'points': 500, 'maxProviderCents': 400})


def module(name, path, dependencies=None):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, dependencies or {}):
        spec.loader.exec_module(value)
    return value


class StandardAdmissionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = (HERE / 'durable_admission.py').read_bytes()
        cls.updated = update.helper(cls.original)
        cls.candidate = {'__name__': 'standard_admission_inert_fixture'}
        exec(compile(cls.updated, '<reviewed-standard-successor>', 'exec'), cls.candidate)
        cls.legacy = module('standard_test_spend', REPO / 'tools/profit_guard/astra_spend.py')
        dependencies = {'astra_spend': cls.legacy}
        cls.spend = module('standard_test_spend_v2', REPO / 'tools/profit_guard/astra_spend_v2.py', dependencies)
        dependencies['astra_spend_v2'] = cls.spend
        cls.pricing = module('standard_test_pricing', REPO / 'tools/model_budget_tiers/studio_pricing.py', dependencies)
        cls.execution = module('standard_test_execution', REPO / 'tools/model_execution/studio_execution.py', dependencies)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='worldifact-standard-inert-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.state = self.root / 'state'
        self.jobs = self.state / 'jobs'
        self.jobs.mkdir(parents=True, mode=0o700)
        self.database_path = self.state / 'jobs.sqlite'
        self.ledger = self.state / 'isolated-price-ledgers'
        self.ledger_patch = patch.object(self.legacy, 'LEDGER_ROOT', self.ledger)
        self.ledger_patch.start()
        self.addCleanup(self.ledger_patch.stop)
        blocker = patch('urllib.request.OpenerDirector.open', side_effect=AssertionError('No provider request allowed'))
        self.provider = blocker.start()
        self.addCleanup(blocker.stop)
        with sqlite3.connect(self.database_path) as db:
            db.execute('CREATE TABLE jobs (id TEXT PRIMARY KEY, prompt TEXT, state TEXT, detail TEXT, created REAL, updated REAL)')

        @contextmanager
        def database():
            db = sqlite3.connect(self.database_path)
            db.row_factory = sqlite3.Row
            try:
                with db:
                    yield db
            finally:
                db.close()

        self.helpers = {'durable_admission.py': self.updated, 'durable_inbox.py': (HERE / 'durable_inbox.py').read_bytes()}
        for name, raw in self.helpers.items():
            (self.root / name).write_bytes(raw)
        self.api = {'ROOT': self.root, 'STATE': self.state, 'JOBS': self.jobs,
                    'LOCK': threading.RLock(), 'WAKE': threading.Event(), 'database': database,
                    'PROMPT_MAX_LENGTH': 5000, 'requested_profile': lambda data: data.get('generationProfile', 'standard'),
                    'health': lambda: {'ready': True, 'photoInput': True}, 'studio_pricing': self.pricing,
                    'studio_execution': SimpleNamespace(admission=self.execution.admission, bind=self.execution.bind,
                                                        verified_health=lambda *_: {'fixture': True}),
                    'photo_input': SimpleNamespace(validate_photos=lambda photos: photos, metadata=lambda photos: photos)}
        self.runtime = self.reopen()

    def reopen(self):
        return self.candidate['Runtime'](self.api, {name: hashlib.sha256(raw).hexdigest() for name, raw in self.helpers.items()})

    def tearDown(self):
        self.provider.assert_not_called()

    @staticmethod
    def payload(index=1, terms=None, execution=None):
        value = {'id': '%08x-aaaa-4aaa-8aaa-aaaaaaaaaaaa' % index,
                 'prompt': 'Original private inert fixture', 'agentInstructions': 'Preserve exact source input.'}
        if terms is not None:
            value['studioPricing'] = terms
        if execution is not None:
            value['studioExecution'] = execution
        return json.dumps(value, sort_keys=True, separators=(',', ':')).encode()

    def stage_start(self, raw):
        receipt = self.runtime.stage(raw, OWNER, FINGERPRINT)
        self.assertEqual(receipt['payloadSha256'], hashlib.sha256(raw).hexdigest())
        self.assertEqual(receipt['phase'], 'staged')
        self.assertFalse(self.ledger.exists(), 'STAGE cannot create price or spend bindings')
        self.runtime.start({'id': receipt['id'], 'payloadSha256': receipt['payloadSha256'],
                            'deadline': int((time.time() + 30) * 1000)}, OWNER, FINGERPRINT)
        return receipt

    def count(self):
        with sqlite3.connect(self.database_path) as db:
            return db.execute('SELECT COUNT(*) FROM jobs').fetchone()[0]

    def files(self):
        return {path.relative_to(self.root).as_posix(): path.read_bytes()
                for path in self.root.rglob('*') if path.is_file()}

    def test_original_helper_rejects_default_and_tiered_astra_before_fix(self):
        original_runtime = durable_admission.Runtime(self.api, {})
        for terms in TIERS:
            with self.subTest(terms=terms), self.assertRaises(ValueError):
                original_runtime.validated(self.payload(terms=terms))
        self.assertEqual(self.count(), 0)
        self.assertFalse(self.ledger.exists())

    def test_twelve_standard_requests_keep_exact_caps_immutable_terms_and_original_bytes(self):
        for index in range(12):
            terms = TIERS[index % 3]
            raw = self.payload(index + 1, terms)
            rows_before = self.count()
            receipt = self.runtime.stage(raw, OWNER, FINGERPRINT)
            self.assertEqual(self.runtime.inbox.read(receipt['id'])['phase'], 'staged')
            self.assertEqual(self.count(), rows_before)
            self.runtime.start({'id': receipt['id'], 'payloadSha256': receipt['payloadSha256'],
                                'deadline': int((time.time() + 30) * 1000)}, OWNER, FINGERPRINT)
            self.assertEqual(self.runtime.drain(), {'id': receipt['id'], 'phase': 'queued'})
            folder = self.jobs / receipt['id']
            actual = self.pricing.job_terms(folder)
            self.assertEqual(actual, terms)
            self.assertEqual(self.pricing.cap_and_revision(actual)[0], 1_750_000 if terms is None else terms['maxProviderCents'] * 10000)
            self.assertIsNone(self.execution.job_terms(folder))
            self.assertEqual(json.loads((folder / 'agent-instructions.json').read_bytes()),
                             {'text': 'Preserve exact source input.', 'revision': 1})
            with sqlite3.connect(self.state / 'admissions.sqlite') as db:
                self.assertEqual(db.execute('SELECT payload FROM admissions WHERE id=?', (receipt['id'],)).fetchone()[0], raw)
            saved = self.files()
            self.runtime.materialize(receipt, raw)
            self.assertEqual(self.files(), saved, 'Repeated materialization cannot rewrite original data or price terms')
        self.assertEqual(self.count(), 12)
        self.assertEqual(list(self.ledger.rglob('.worldifact-astra-spend.json')), [], 'No provider liability was created')

    def test_existing_six_model_mode_bindings_still_materialize_without_legacy_price_terms(self):
        for index, (model, mode) in enumerate((model, mode) for model in ('astra', 'sol', 'luna') for mode in ('standard', 'fast')):
            execution = {'revision': 'studio-execution-v1', 'model': model, 'mode': mode}
            raw = self.payload(index + 1, execution=execution)
            receipt = self.runtime.stage(raw, OWNER, FINGERPRINT)
            self.runtime.start({'id': receipt['id'], 'payloadSha256': receipt['payloadSha256'],
                                'deadline': int((time.time() + 30) * 1000)}, OWNER, FINGERPRINT)
            self.assertEqual(self.runtime.drain()['phase'], 'queued')
            self.assertEqual(self.execution.job_terms(self.jobs / receipt['id']), execution)
            self.assertIsNone(self.pricing.job_terms(self.jobs / receipt['id']))
        self.assertEqual(self.count(), 6)

    def test_restart_and_lost_local_ack_preserve_pricing_and_enqueue_only_once(self):
        raw = self.payload(terms=TIERS[2])
        receipt = self.stage_start(raw)
        original_bind = self.pricing.bind

        def lost_ack(folder, terms):
            original_bind(folder, terms)
            raise OSError('Synthetic acknowledgement loss after durable term binding')

        with patch.object(self.pricing, 'bind', lost_ack):
            self.assertEqual(self.runtime.drain()['phase'], 'authorized')
        self.assertEqual(self.count(), 0)
        folder = self.jobs / receipt['id']
        self.assertEqual(self.pricing.job_terms(folder), TIERS[2])
        original_files = {path.name: path.read_bytes() for path in folder.iterdir()}
        self.runtime = self.reopen()
        self.assertEqual(self.runtime.drain()['phase'], 'queued')
        self.assertEqual(self.count(), 1)
        self.assertEqual({path.name: path.read_bytes() for path in folder.iterdir()}, original_files)
        self.assertEqual(self.pricing.job_terms(folder), TIERS[2])
        self.assertIsNone(self.execution.job_terms(folder))
        self.assertIsNone(self.runtime.drain())

    def test_absent_materialized_row_remains_reviewable_and_cannot_requeue(self):
        receipt = self.stage_start(self.payload(terms=TIERS[1]))
        self.runtime.drain()
        with sqlite3.connect(self.database_path) as db:
            db.execute('DELETE FROM jobs WHERE id=?', (receipt['id'],))
        self.runtime = self.reopen()
        self.assertEqual(self.runtime.missing_status(receipt['id'])['state'], 'pending')
        self.runtime.start({'id': receipt['id'], 'payloadSha256': receipt['payloadSha256'],
                            'deadline': int((time.time() + 30) * 1000)}, OWNER, FINGERPRINT)
        self.assertIsNone(self.runtime.drain())
        self.assertEqual(self.count(), 0)

    def test_invalid_price_or_mixed_execution_never_changes_state(self):
        base = json.loads(self.payload())
        invalid = [
            {**base, 'studioPricing': {**TIERS[1], 'maxProviderCents': 999}},
            {**base, 'studioPricing': {**TIERS[2], 'points': 250}},
            {**base, 'studioPricing': {**TIERS[1], 'points': True}},
            {**base, 'studioPricing': None},
            {**base, 'studioPricing': TIERS[1], 'studioExecution': {'revision': 'studio-execution-v1', 'model': 'astra', 'mode': 'standard'}},
            {**base, 'generationProfile': 'fast-draft-v1'},
            {**base, 'sourceJobId': base['id']},
        ]
        before = self.files()
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.runtime.stage(json.dumps(value).encode(), OWNER, FINGERPRINT)
        self.assertEqual(self.files(), before)
        self.assertEqual(self.count(), 0)

    def test_new_capability_requires_matching_helper_bytes_and_old_runtime_readiness(self):
        self.assertEqual(self.runtime.health(), {'studioAdmissionRevision': 'oracle-durable-admission-v1',
                                               'studioStandardAdmissionRevision': update.STANDARD_REVISION})
        with patch.object(self.api['studio_execution'], 'verified_health', return_value={}):
            self.assertEqual(self.runtime.health(), {})
        (self.root / 'durable_admission.py').write_bytes(self.updated + b'\n# tampered')
        self.assertEqual(self.runtime.health(), {})

    def test_transform_refuses_changed_source_and_keeps_frozen_installer_source_intact(self):
        with self.assertRaises(ValueError):
            update.helper(self.original + b'\n')
        with self.assertRaises(ValueError):
            update.helper(self.updated)
        with self.assertRaises(ValueError):
            update.build({'durable_admission.py': self.original})
        self.assertEqual(hashlib.sha256((HERE / 'durable_admission.py').read_bytes()).hexdigest(),
                         '99a775230a01d5d4ec8c3fd98f161c14a56bc5147b84e973f07226c5b909bf21')


class StandardAdmissionBuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = os.environ.get('ORACLE_ADMISSION_SOURCE')
        if source is None:
            raise unittest.SkipTest('The pinned source reconstruction is supplied by the Oracle CI workflow.')
        root = Path(source)
        original = {name: (root / name).read_bytes() for name in update.predecessor.BEFORE}
        cls.current = update.predecessor.changes(original)

    def test_complete_current_runtime_updates_only_helper_and_its_embedded_pin(self):
        before = dict(self.current)
        self.assertEqual({name: update.digest(raw) for name, raw in before.items()}, update.BEFORE)
        changed = update.build(self.current)
        self.assertEqual(set(changed), {'server.py', 'durable_admission.py'})
        self.assertEqual(self.current, before, 'The frozen runtime input must remain unchanged')
        candidate = {**before, **changed}
        self.assertEqual(set(candidate), set(before))
        self.assertEqual(changed['durable_admission.py'], update.helper(before['durable_admission.py']))
        for name, raw in candidate.items():
            compile(raw, name, 'exec')
            if name not in changed:
                self.assertEqual(raw, before[name])
            else:
                self.assertNotEqual(raw, before[name])
        old_pin = repr('durable_admission.py') + ': ' + repr(update.BEFORE['durable_admission.py'])
        new_pin = repr('durable_admission.py') + ': ' + repr(update.digest(changed['durable_admission.py']))
        self.assertEqual(before['server.py'].decode('utf-8').count(old_pin), 1)
        self.assertEqual(changed['server.py'].decode('utf-8').count(new_pin), 1)
        self.assertNotIn(old_pin, changed['server.py'].decode('utf-8'))
        self.assertEqual(changed['server.py'], before['server.py'].replace(old_pin.encode(), new_pin.encode(), 1))


if __name__ == '__main__':
    unittest.main()
