"""Identity, current-run cleanup, deadline and unchanged-export regression gates."""
import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.print_export_review import execute as review


def sources():
    cleanup = {'alreadyAbsent': True, 'deleted': True, 'githubRunId': review.SOURCE_RUN,
        'jobId': review.JOB_ID, 'scope': review.SCOPE}
    result = {'jobId': review.JOB_ID, 'scope': review.SCOPE, 'source': review.SOURCE,
        'state': 'QUALIFICATION_REVIEW_REQUIRED', 'purpose': 'SAME_DECODER_REMESH_QUALIFICATION',
        'inferenceAttempts': 0, 'printReady': False, 'productionEnabled': False, 'visualAccepted': False,
        'artifacts': [review.descriptor(name) for name in review.INPUTS] + [
            {'key': review.PREFIX + 'fixture-' + str(n), 'bytes': 1, 'sha256': 'f' * 64, 'mime': 'application/json'} for n in range(6)]}
    return result, cleanup


def configuration():
    return {'id': review.REVISION, 'cpuOnly': True, 'sourceJobId': review.JOB_ID, 'sourceScope': review.SCOPE,
        'sourceRunId': review.SOURCE_RUN, 'sourceSha256': review.control.SOURCE_SHA,
        'sourceDecoderSha256': review.SOURCE['decoder']['sha256'],
        'sourceResultCanonicalSha256': review.RESULT_SHA, 'sourceCleanupCanonicalSha256': review.CLEANUP_SHA,
        'inputs': {name: review.descriptor(name) for name in review.INPUTS}, 'variants': review.VARIANTS,
        'deadlineUnix': review.control.DEADLINE, 'maxRuntimeSeconds': review.MAX_RUNTIME, 'maxConcurrentCpuJobs': 2,
        'codeSha256': {name: 'a' * 64 for name in review.CODE_PATHS},
        'normalizedCoordinatesUnscaled': True, 'printReady': False, 'gpuRequestsAllowed': False,
        'newAiInference': False, 'geometryModificationAllowed': False}


class SourceStore:
    def __init__(self, result, cleanup, *, altered=None):
        self.result, self.cleanup, self.altered = result, cleanup, altered
        self.reads = []
    def read(self, key, limit):
        self.reads.append(key)
        if key == review.PREFIX + 'result.json': return json.dumps(self.result).encode()
        if key == review.PREFIX + 'independent-cleanup/' + review.SOURCE_RUN + '.json': return json.dumps(self.cleanup).encode()
        relative = key.removeprefix(review.PREFIX + 'checkpoints/').removesuffix('.json')
        record = review.descriptor(relative)
        if self.altered: record.update(self.altered)
        return json.dumps({'jobId': review.JOB_ID, 'sourceDecoderSha256': review.SOURCE['decoder']['sha256'], 'artifact': record}).encode()
    def create_json(self, key, value): return False


class ExportEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.cfg = configuration()
        self.result, self.cleanup = sources()

    def test_source_result_canonical_order_independent_but_changes_rejected(self):
        with patch.object(review, 'RESULT_SHA', review.canonical_sha(self.result)):
            review.validate_source(dict(reversed(list(self.result.items()))), self.cleanup)
            changed = copy.deepcopy(self.result)
            changed['artifacts'][0]['sha256'] = 'b' * 64
            with self.assertRaisesRegex(ValueError, 'SOURCE_TERMINAL_RECEIPT_CHANGED'):
                review.validate_source(changed, self.cleanup)

    def test_cleanup_must_belong_to_successful_exact_run(self):
        for field, value in [('githubRunId', '39175580032'), ('deleted', False), ('jobId', 'other')]:
            with self.assertRaisesRegex(ValueError, 'CURRENT_RUN_GPU_CLEANUP_REQUIRED'):
                review.validate_source(self.result, {**self.cleanup, field: value})

    def test_remote_read_uses_run_specific_cleanup_and_exact_checkpoints(self):
        store = SourceStore(self.result, self.cleanup)
        with patch.object(review, 'RESULT_SHA', review.canonical_sha(self.result)):
            review.remote_source(store, 'remesh-project-0-pbr')
        self.assertIn(review.PREFIX + 'independent-cleanup/' + review.SOURCE_RUN + '.json', store.reads)
        self.assertNotIn(review.PREFIX + 'independent-cleanup.json', store.reads)
        self.assertEqual(len(store.reads), 5)

    def test_different_object_or_hash_cannot_substitute_a_checkpoint(self):
        with patch.object(review, 'RESULT_SHA', review.canonical_sha(self.result)):
            for value in ({'key': review.PREFIX + 'old.glb'}, {'sha256': 'f' * 64}, {'bytes': 1}):
                with self.assertRaisesRegex(ValueError, 'SOURCE_CHECKPOINT_IDENTITY_CHANGED'):
                    review.remote_source(SourceStore(self.result, self.cleanup, altered=value), 'remesh-project-03-neutral')

    def test_template_requires_actual_verified_collection_not_inventory_alone(self):
        manifest = {'jobId': review.JOB_ID, 'scope': review.SCOPE, 'source': review.SOURCE,
            'cleanup': self.cleanup, 'independentCleanupPresent': True, 'missingCheckpoints': [],
            'artifacts': [{**review.descriptor(name), 'actualBytesVerified': True} for name in review.INPUTS]}
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            for name, value in [('result.json', self.result), ('independent-cleanup.json', self.cleanup), ('verified-manifest.json', manifest)]:
                (directory / name).write_text(json.dumps(value))
            with patch.object(review, 'RESULT_SHA', review.canonical_sha(self.result)), patch.object(review, 'digest', return_value='a' * 64):
                cfg = review.activation_template(directory)
                self.assertEqual(len(cfg['variants']), 4)
                manifest['artifacts'][0]['actualBytesVerified'] = False
                (directory / 'verified-manifest.json').write_text(json.dumps(manifest))
                with self.assertRaisesRegex(ValueError, 'SOURCE_EXPORT_NOT_PREVIOUSLY_VERIFIED'):
                    review.activation_template(directory)

    def test_deadline_keeps_complete_render_and_delivery_reserve(self):
        review.validate_configuration(self.cfg, now=review.control.DEADLINE - review.MAX_RUNTIME - 301,
            code_hashes=self.cfg['codeSha256'])
        with self.assertRaisesRegex(ValueError, 'INSUFFICIENT_TIME'):
            review.validate_configuration(self.cfg, now=review.control.DEADLINE - review.MAX_RUNTIME - 299,
                code_hashes=self.cfg['codeSha256'])

    def test_scope_cannot_add_scale_gpu_inference_or_approval(self):
        for name, value in [('normalizedCoordinatesUnscaled', False), ('printReady', True), ('gpuRequestsAllowed', True),
            ('newAiInference', True), ('geometryModificationAllowed', True), ('maxConcurrentCpuJobs', 4), ('sourceRunId', 'old')]:
            with self.assertRaises(ValueError):
                review.validate_configuration({**self.cfg, name: value}, now=0, code_hashes=self.cfg['codeSha256'])

    def test_render_code_change_or_unselected_export_is_rejected(self):
        changed = copy.deepcopy(self.cfg)
        changed['codeSha256']['tools/print_generation/render_review.py'] = 'b' * 64
        with self.assertRaisesRegex(ValueError, 'CPU_CODE_CHANGED'):
            review.validate_configuration(changed, now=0, code_hashes=self.cfg['codeSha256'])
        changed = copy.deepcopy(self.cfg); changed['variants'].pop('remesh-project-0-pbr')
        with self.assertRaisesRegex(ValueError, 'EXACT_FOUR_EXPORTS_REQUIRED'):
            review.validate_configuration(changed, now=0, code_hashes=self.cfg['codeSha256'])

    def test_duplicate_claim_stops_before_download_assessment_and_render(self):
        env = {'GITHUB_REPOSITORY': 'teslaeco/WORLDIFACT', 'GITHUB_RUN_ATTEMPT': '1',
            'GITHUB_REF': 'refs/heads/codex/robot-four-view-adapter', 'GITHUB_EVENT_NAME': 'push',
            'GITHUB_RUN_ID': '1234', 'GITHUB_SHA': 'a' * 40}
        with tempfile.TemporaryDirectory() as temporary:
            marker = Path(temporary) / 'activation.json'; marker.write_text('{}')
            with patch.dict(os.environ, env), patch.object(review, 'ACTIVATION', marker), \
                    patch.object(review, 'validate_configuration', return_value=self.cfg), \
                    patch.object(review.control.S3Store, 'from_env', return_value=SourceStore(self.result, self.cleanup)), \
                    patch.object(review, 'RESULT_SHA', review.canonical_sha(self.result)), \
                    patch.object(review.control, 'download') as download, patch.object(review, 'assess') as assess, patch.object(review, 'render') as render:
                with self.assertRaisesRegex(ValueError, 'EXPORT_REVIEW_ALREADY_CLAIMED'):
                    review.execute('remesh-project-0-neutral')
                download.assert_not_called(); assess.assert_not_called(); render.assert_not_called()


if __name__ == '__main__':
    unittest.main()
