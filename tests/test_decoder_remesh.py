"""Source binding and partial-output durability; CPU fixtures, not GPU evidence."""
import copy
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/runpod_worker'))
sys.path.insert(0, str(ROOT / 'tools/print_generation'))
import decoder_remesh as geometry
import decoder_remesh_worker as worker


def fixture():
    return (np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=np.float32),
            np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]], dtype=np.int32))


class SourceAndGeometryTests(unittest.TestCase):
    def test_fixed_source_and_variants_cannot_be_overridden(self):
        spec = json.loads((ROOT / 'ops/OVERNIGHT_DECODER_REMESH_20261019.json').read_text())
        geometry.validate_spec(spec)
        changes = [('source', {}), ('variants', geometry.VARIANTS + [geometry.VARIANTS[0]]),
            ('jobId', geometry.SOURCE['jobId']), ('scope', geometry.SOURCE['scope']),
            ('printReady', True), ('maxGpuMicroUsd', 4000001), ('executionSeconds', 1801),
            ('textureSize', True), ('wallSeconds', True)]
        for key, value in changes:
            with self.subTest(key=key), self.assertRaises(geometry.Rejected):
                geometry.validate_spec({**spec, key: value})

    def test_source_read_hash_and_length_are_checked_before_decoding(self):
        class Store:
            def read(self, key, limit):
                return b'actual'
        expected = {'key': 'bound-source', 'bytes': 6,
                    'sha256': hashlib.sha256(b'actual').hexdigest()}
        self.assertEqual(geometry.checked_read(Store(), expected), b'actual')
        for key, value in [('bytes', 5), ('sha256', '0' * 64)]:
            with self.subTest(key=key), self.assertRaises(geometry.Rejected):
                geometry.checked_read(Store(), {**expected, key: value})

    def test_geometry_rejects_nonfinite_and_out_of_range_faces(self):
        vertices, faces = fixture()
        invalid = vertices.copy(); invalid[0, 0] = np.nan
        with self.assertRaises(geometry.Rejected):
            geometry.validate_geometry(invalid, faces)
        invalid_faces = faces.copy(); invalid_faces[0, 0] = len(vertices)
        with self.assertRaises(geometry.Rejected):
            geometry.validate_geometry(vertices, invalid_faces)

    def test_fingerprint_ignores_uv_seams_but_detects_position_and_winding(self):
        vertices, faces = fixture()
        reference = geometry.geometry_fingerprint(vertices, faces)
        seams = vertices[faces].reshape(-1, 3)
        seam_faces = np.arange(len(seams)).reshape(-1, 3)
        self.assertEqual(reference, geometry.geometry_fingerprint(seams, seam_faces))
        shifted = vertices.copy(); shifted[3, 2] += 1e-5
        self.assertNotEqual(reference, geometry.geometry_fingerprint(shifted, faces))
        flipped = faces.copy(); flipped[0] = flipped[0, ::-1]
        self.assertNotEqual(reference, geometry.geometry_fingerprint(vertices, flipped))
        self.assertEqual(reference, geometry.geometry_fingerprint(vertices, np.roll(faces, 1, axis=1)))

    def test_export_rotation_is_proper_and_preserves_volume(self):
        import trimesh
        vertices, faces = fixture()
        transformed = geometry.gltf_vertices(vertices)
        np.testing.assert_array_equal(transformed[2], [0, 0, -1])
        np.testing.assert_array_equal(transformed[3], [0, 1, 0])
        self.assertAlmostEqual(trimesh.Trimesh(vertices=vertices, faces=faces).volume,
                               trimesh.Trimesh(vertices=transformed, faces=faces).volume)

    def test_closed_mesh_does_not_imply_print_acceptance(self):
        report = geometry.geometry_report(*fixture())
        self.assertTrue(report['watertight'])
        self.assertEqual(report['faceComponents'], 1)
        self.assertFalse(report['printReady'])
        self.assertFalse(report['sectionsReviewed'])
        self.assertEqual(report['wallThickness'], 'NOT_MEASURED')


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.path = ROOT / 'ops/OVERNIGHT_DECODER_REMESH_20261019.json'
        self.spec = json.loads(self.path.read_text())
        self.job = {'jobId': self.spec['jobId'], 'scope': self.spec['scope'],
            'specSha256': hashlib.sha256(self.path.read_bytes()).hexdigest(), 'expiresAt': 3300}
        self.env = {'ENABLE_FOUR_VIEW_QUALIFICATION': 'true',
            'FOUR_VIEW_JOB_ID': self.spec['jobId'], 'FOUR_VIEW_SCOPE': self.spec['scope'],
            'FOUR_VIEW_IMAGE': 'ghcr.io/teslaeco/worldifact-runpod3d@sha256:' + 'a' * 64}
        patcher = patch.object(worker, 'SPEC_PATH', self.path)
        patcher.start(); self.addCleanup(patcher.stop)

    def test_job_requires_bound_scope_digest_finite_deadline(self):
        worker.context({'input': self.job}, self.spec, self.env, 1000)
        for key, value in [('scope', 'b' * 64), ('specSha256', 'b' * 64),
            ('expiresAt', float('nan')), ('expiresAt', float('inf')), ('expiresAt', True),
            ('expiresAt', 1000), ('expiresAt', 4000)]:
            with self.subTest(key=key), self.assertRaises(geometry.Rejected):
                worker.context({'input': {**self.job, key: value}}, self.spec, self.env, 1000)
        with self.assertRaises(geometry.Rejected):
            worker.context({'input': {**self.job, 'variants': []}}, self.spec, self.env, 1000)

    def test_claim_prevents_all_gpu_and_source_work(self):
        class ClaimedStore:
            def create_json(self, key, value):
                return False
        with patch.dict(worker.os.environ, self.env, clear=True), \
                patch.object(worker.time, 'time', return_value=1000), \
                patch.object(worker, 'preflight') as preflight, \
                patch.object(worker, 'checked_read') as read, \
                self.assertRaisesRegex(geometry.Rejected, 'EXISTING_REMESH_CLAIM'):
            worker.execute({'input': self.job}, ClaimedStore())
        preflight.assert_not_called(); read.assert_not_called()

    def test_second_geometry_failure_keeps_first_variant_and_never_bakes(self):
        class Store:
            def __init__(self):
                self.records = {}
            def create_json(self, key, value):
                if key in self.records:
                    return False
                self.records[key] = copy.deepcopy(value)
                return True
            def put_file(self, key, path, mime):
                raw = path.read_bytes()
                item = {'key': key, 'bytes': len(raw),
                        'sha256': hashlib.sha256(raw).hexdigest(), 'mime': mime}
                self.records[key] = item
                return item
        class Runner:
            texture_called = False
            def __init__(self, *args):
                pass
            def geometry(self, variant, preserve):
                if variant['id'] == 'project-03':
                    raise geometry.Rejected('CONTROLLED_SECOND_VARIANT_FAILURE')
                vertices, faces = fixture()
                preserve('remeshed', vertices, faces)
                preserve('simplified', vertices, faces)
                return vertices, faces
            def texture(self, *args):
                Runner.texture_called = True
                raise AssertionError('Baking must follow both geometry checkpoints')
        store = Store()
        with patch.dict(worker.os.environ, self.env, clear=True), \
                patch.object(worker.time, 'time', return_value=1000), \
                patch.object(worker, 'preflight', return_value={'testDouble': True}), \
                patch.object(worker, 'checked_read', return_value=b'{}'), \
                patch.object(worker, 'load_decoder', return_value={'faces': fixture()[1]}), \
                patch.object(worker, 'CudaRemesh', Runner):
            result = worker.execute({'input': self.job}, store)
        self.assertEqual(result['state'], 'FAILED_RECONCILE_PARTIAL_OUTPUTS')
        self.assertEqual(result['failure'], 'CONTROLLED_SECOND_VARIANT_FAILURE')
        self.assertEqual(result['inferenceAttempts'], 0)
        self.assertFalse(Runner.texture_called)
        self.assertTrue(any(x['key'].endswith('/project-0/geometry.glb') for x in result['artifacts']))
        self.assertTrue(any(x['key'].endswith('/project-0/remeshed.npz') for x in result['artifacts']))
        self.assertTrue(all(key.startswith(worker.prefix(self.spec)) for key in store.records))
        self.assertTrue(all(not key.startswith(geometry.SOURCE_PREFIX) for key in store.records))


if __name__ == '__main__':
    unittest.main()
