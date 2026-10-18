"""Meaningful CPU admission tests; no GPU qualification claim."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/runpod_worker'))
import front_print_worker as worker
from contracts import Rejected


class AdmissionTests(unittest.TestCase):
    def setUp(self):
        self.path = ROOT / 'ops/ROBOT_FRONT_PRINT_QUALIFICATION_20261018.json'
        self.spec = json.loads(self.path.read_bytes())
        self.job = {'jobId': self.spec['jobId'], 'scope': self.spec['scope'],
                    'specSha256': hashlib.sha256(self.path.read_bytes()).hexdigest(), 'expiresAt': 3000}
        self.env = {'ENABLE_FOUR_VIEW_QUALIFICATION': 'true', 'FOUR_VIEW_JOB_ID': self.spec['jobId'],
                    'FOUR_VIEW_SCOPE': self.spec['scope'], 'FOUR_VIEW_IMAGE': self.spec['baseImage']}
        self.patch = patch.object(worker, 'SPEC_PATH', self.path)
        self.patch.start(); self.addCleanup(self.patch.stop)

    def check(self, job=None, env=None):
        return worker.context({'input': self.job if job is None else job}, self.spec,
                              self.env if env is None else env, 1000)

    def test_exact_job_is_bound(self):
        self.assertEqual(self.check(), (self.job, self.env['FOUR_VIEW_IMAGE']))

    def test_other_scope_or_mutable_image_or_disabled_job_rejected(self):
        for field, value in [('FOUR_VIEW_SCOPE', 'a' * 64), ('FOUR_VIEW_IMAGE', 'image:latest'),
                             ('ENABLE_FOUR_VIEW_QUALIFICATION', 'false')]:
            with self.subTest(field=field), self.assertRaises(Rejected):
                self.check(env={**self.env, field: value})

    def test_changed_source_spec_and_expired_or_unbounded_deadline_rejected(self):
        for field, value in [('specSha256', 'a' * 64), ('expiresAt', 1000),
                             ('expiresAt', 99999999), ('expiresAt', True)]:
            with self.subTest(field=field), self.assertRaises(Rejected):
                self.check(job={**self.job, field: value})

    def test_request_cannot_override_sampler_or_storage(self):
        for field in ('settings', 'image', 'bucket', 'printReady'):
            with self.subTest(field=field), self.assertRaises(Rejected):
                self.check(job={**self.job, field: 'untrusted'})

    def test_private_input_corruption_fails_before_model_initialization(self):
        class BrokenStore:
            def read(self, key, limit):
                return b'wrong private bytes'
        with tempfile.TemporaryDirectory() as temp, self.assertRaisesRegex(Rejected, 'REVIEWED_INPUT_BYTES_CHANGED'):
            worker.load_views(BrokenStore(), self.spec, Path(temp))

    def test_existing_durable_claim_never_repeats_inference(self):
        class ClaimedStore:
            def create_json(self, key, value):
                return False
        with patch.dict(worker.os.environ, self.env, clear=True), patch.object(worker.time, 'time', return_value=1000), \
                patch.object(worker, 'NativeEngine') as engine, self.assertRaisesRegex(Rejected, 'EXISTING_CLAIM'):
            worker.execute({'input': self.job}, ClaimedStore())
        engine.assert_not_called()


if __name__ == '__main__':
    unittest.main()
