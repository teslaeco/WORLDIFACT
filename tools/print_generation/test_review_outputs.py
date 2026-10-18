"""Actual geometry/identity failure cases for read-only remesh review."""
import copy
import hashlib
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest

import numpy as np
from PIL import Image

from tools.print_generation.decoder_remesh import SOURCE, VARIANTS, geometry_fingerprint
from tools.print_generation.review_outputs import read_glb, stage, topology

VERTICES = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype='<f4')
FACES = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]], dtype='<i4')


def make_glb(vertices=VERTICES, faces=FACES, with_image=False, external=False):
    positions = np.asarray(vertices, dtype='<f4').tobytes()
    indices = np.asarray(faces, dtype='<u4').tobytes()
    binary = positions + indices
    doc = {'asset': {'version': '2.0'}, 'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'mesh': 0}],
        'buffers': [{'byteLength': len(binary)}],
        'bufferViews': [{'buffer': 0, 'byteOffset': 0, 'byteLength': len(positions)},
                        {'buffer': 0, 'byteOffset': len(positions), 'byteLength': len(indices)}],
        'accessors': [{'bufferView': 0, 'componentType': 5126, 'count': len(vertices), 'type': 'VEC3'},
                      {'bufferView': 1, 'componentType': 5125, 'count': np.asarray(faces).size, 'type': 'SCALAR'}],
        'meshes': [{'primitives': [{'attributes': {'POSITION': 0}, 'indices': 1, 'material': 0}]}],
        'materials': [{'pbrMetallicRoughness': {'baseColorFactor': [1, 1, 1, 1]}}]}
    if external:
        doc['buffers'][0]['uri'] = 'https://example.invalid/other.bin'
    if with_image:
        image = io.BytesIO(); Image.new('RGB', (4, 8), (10, 20, 30)).save(image, format='PNG')
        payload = image.getvalue()
        doc['bufferViews'].append({'buffer': 0, 'byteOffset': len(binary), 'byteLength': len(payload)})
        binary += payload
        doc['images'] = [{'bufferView': 2, 'mimeType': 'image/png'}]
        doc['textures'] = [{'source': 0}]
        doc['materials'][0]['pbrMetallicRoughness']['baseColorTexture'] = {'index': 0}
        doc['buffers'][0]['byteLength'] = len(binary)
    binary += b'\0' * (-len(binary) % 4)
    body = json.dumps(doc, separators=(',', ':')).encode(); body += b' ' * (-len(body) % 4)
    return struct.pack('<III', 0x46546c67, 2, 28 + len(body) + len(binary)) + \
        struct.pack('<II', len(body), 0x4e4f534a) + body + struct.pack('<II', len(binary), 0x004e4942) + binary


class ConnectivityTests(unittest.TestCase):
    def test_closed_tetrahedron(self):
        result = topology(VERTICES, FACES)
        self.assertTrue(result['topologyPassed'])
        self.assertEqual(result['edgeConnectedComponents'], 1)
        self.assertEqual(result['boundaryEdges'], 0)

    def test_nonmanifold_shared_edges_are_connected_and_still_rejected(self):
        vertices = np.vstack((VERTICES, [0, 0, -1]))
        other = FACES.copy(); other[other == 3] = 4
        result = topology(vertices, np.vstack((FACES, other)))
        self.assertEqual(result['edgeConnectedComponents'], 1)
        self.assertEqual(result['nonManifoldEdges'], 3)
        self.assertEqual(result['duplicateFacesIgnoringWinding'], 1)
        self.assertFalse(result['topologyPassed'])

    def test_vertex_only_contact_does_not_establish_a_face_connection(self):
        vertices = np.vstack((VERTICES, VERTICES[1:] * -1))
        other = FACES.copy(); other[other != 0] += 3
        result = topology(vertices, np.vstack((FACES, other)))
        self.assertEqual(result['edgeConnectedComponents'], 2)
        self.assertFalse(result['topologyPassed'])

    def test_uv_split_vertices_require_exact_position_analysis(self):
        seam_vertices = VERTICES[FACES.ravel()]
        seam_faces = np.arange(len(seam_vertices)).reshape(-1, 3)
        split = topology(seam_vertices, seam_faces)
        self.assertEqual(split['edgeConnectedComponents'], 4)
        positions, inverse = np.unique(seam_vertices, axis=0, return_inverse=True)
        welded = topology(positions, inverse[seam_faces])
        self.assertTrue(welded['topologyPassed'])
        self.assertEqual(len(seam_vertices), 12)  # Analysis did not mutate the source.


class FileReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def fixture(self, with_image=False, external=False):
        raw = make_glb(with_image=with_image, external=external)
        source = self.root / 'source.glb'; source.write_bytes(raw)
        sha = hashlib.sha256(raw).hexdigest()
        record = {'sha256': sha, 'bytes': len(raw), 'key': 'private/source.glb', 'mime': 'model/gltf-binary'}
        identity = geometry_fingerprint(VERTICES, FACES)
        geometry = {'variant': copy.deepcopy(VARIANTS[0]), 'sourceDecoderSha256': SOURCE['decoder']['sha256'],
            'printReady': False, 'neutralGlb': record, 'neutralGeometryIdentity': identity}
        gpath = self.root / 'geometry.json'; gpath.write_text(json.dumps(geometry))
        texture = {'status': 'GEOMETRY_MISMATCH_REVIEW', 'matchesNeutralGeometry': False,
                   'artifact': record, 'geometryIdentity': identity}
        tpath = self.root / 'texture.json'; tpath.write_text(json.dumps(texture))
        return source, sha, gpath, tpath

    def test_staging_preserves_bytes_and_never_claims_print_approval(self):
        source, sha, geometry, _ = self.fixture()
        original = source.read_bytes()
        report = stage(source, geometry, None, 'neutral', self.root / 'new', 'project-0')
        self.assertEqual(source.read_bytes(), original)
        self.assertEqual((self.root / 'new/make.glb').read_bytes(), original)
        self.assertEqual(report['sourceGlbSha256'], sha)
        self.assertEqual(report['status'], 'UNSLICED')
        self.assertFalse(report['printReady'])
        self.assertFalse(report['sliceCompleted'])
        self.assertFalse((self.root / 'new/visual-result.json').exists())
        self.assertNotIn('private/', json.dumps(report))

    def test_pbr_mismatch_is_retained_and_dimensions_are_from_actual_png(self):
        source, _, geometry, texture = self.fixture(with_image=True)
        report = stage(source, geometry, texture, 'pbr', self.root / 'new', 'project-0')
        self.assertFalse(report['matchesNeutralGeometry'])
        self.assertEqual(report['textureStatus'], 'GEOMETRY_MISMATCH_REVIEW')
        self.assertEqual((report['textures'][0]['width'], report['textures'][0]['height']), (4, 8))
        self.assertNotIn('data', report['textures'][0])

    def test_wrong_hash_stops_before_output(self):
        source, _, geometry, _ = self.fixture()
        source.write_bytes(source.read_bytes() + b'changed')
        with self.assertRaisesRegex(ValueError, 'GLB_SIZE_CHANGED'):
            stage(source, geometry, None, 'neutral', self.root / 'new', 'project-0')
        self.assertFalse((self.root / 'new').exists())

    def test_external_buffers_are_never_loaded(self):
        source, sha, _, _ = self.fixture(external=True)
        with self.assertRaisesRegex(ValueError, 'EMBEDDED_BUFFER_REQUIRED'):
            read_glb(source, sha)

    def test_report_for_other_projection_is_rejected(self):
        source, _, geometry, _ = self.fixture()
        with self.assertRaisesRegex(ValueError, 'WORKER_GEOMETRY_SOURCE_MISMATCH'):
            stage(source, geometry, None, 'neutral', self.root / 'new', 'project-03')

    def test_existing_staging_directory_is_not_replaced(self):
        source, _, geometry, _ = self.fixture()
        output = self.root / 'existing'; output.mkdir(); (output / 'keep').write_text('original')
        with self.assertRaisesRegex(ValueError, 'FRESH_OUTPUT_DIRECTORY_REQUIRED'):
            stage(source, geometry, None, 'neutral', output, 'project-0')
        self.assertEqual((output / 'keep').read_text(), 'original')


if __name__ == '__main__':
    unittest.main()
