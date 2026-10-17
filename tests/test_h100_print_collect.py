"""Offline recovery with real GLB/PNG/NPZ/3MF bytes and real authenticated crypto.

The tiny tetrahedron and synthetic 8K atlas are test fixtures, never evidence of
an H100 run, reference fidelity, native 8K detail, or a printable customer model.
"""
import base64
import copy
import hashlib
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import numpy as np
from PIL import Image
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools/runpod_worker'))
from tools.runpod_h100_print import collect as recovery
from tools.runpod_h100_print import prepare as prep
from contracts import fingerprint, H100_PRINT_REVISION
from engine import inspect_glb_textures
from print_artifacts import write_3mf, write_stl


class ReadError(Exception):
    def __init__(self, code='NoSuchKey', status=404):
        self.response = {'Error': {'Code': code}, 'ResponseMetadata': {'HTTPStatusCode': status}}


class ReadOnlyClient:
    """Deliberately exposes no HEAD/list/put/delete/presign/provider operation."""
    def __init__(self, objects=None):
        self.objects = dict(objects or {})
        self.reads = []

    def get_object(self, *, Bucket, Key):
        if Bucket != recovery.STORAGE_BUCKET or not Key.startswith(recovery.PREFIX):
            raise AssertionError('Collection escaped its fixed private destination')
        relative = Key[len(recovery.PREFIX):]
        self.reads.append(relative)
        if relative not in self.objects:
            raise ReadError()
        raw, mime, metadata = self.objects[relative]
        return {'Body': io.BytesIO(raw), 'ContentLength': len(raw),
                'ContentType': mime, 'Metadata': metadata}


def png(size, shift=0, mask=False):
    yy, xx = np.mgrid[:size[1], :size[0]]
    pixels = (((xx + yy) % 37) > 15).astype(np.uint8) * 255 if mask else np.stack(
        ((xx * 3 + shift) % 256, (yy * 2 + shift) % 256, (xx + yy + shift) % 256), axis=-1).astype(np.uint8)
    output = io.BytesIO()
    Image.fromarray(pixels).save(output, format='PNG')
    return output.getvalue()


def glb(texture, scale=1., mutate=None, textured=True, vertices=None):
    vertices = (np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype='<f4') * scale
                if vertices is None else np.asarray(vertices, dtype='<f4'))
    faces = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]], dtype='<u2')
    uv = np.array([[0, 0], [1, 0], [0, 1], [1, 1]], dtype='<f4')
    geometry = vertices.tobytes() + faces.tobytes() + uv.tobytes()
    binary = geometry + (texture if textured else b'')
    doc = {'asset': {'version': '2.0', 'generator': 'OFFLINE_RECOVERY_FIXTURE'},
           'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'mesh': 0}],
           'buffers': [{'byteLength': len(binary)}],
           'bufferViews': [{'buffer': 0, 'byteOffset': 0, 'byteLength': 48},
                           {'buffer': 0, 'byteOffset': 48, 'byteLength': 24},
                           {'buffer': 0, 'byteOffset': 72, 'byteLength': 32}],
           'accessors': [{'bufferView': 0, 'componentType': 5126, 'count': 4, 'type': 'VEC3',
                          'min': vertices.min(axis=0).tolist(), 'max': vertices.max(axis=0).tolist()},
                         {'bufferView': 1, 'componentType': 5123, 'count': 12, 'type': 'SCALAR'},
                         {'bufferView': 2, 'componentType': 5126, 'count': 4, 'type': 'VEC2'}],
           'meshes': [{'primitives': [{'attributes': {'POSITION': 0, 'TEXCOORD_0': 2}, 'indices': 1}]}]}
    if textured:
        doc['bufferViews'].append({'buffer': 0, 'byteOffset': len(geometry), 'byteLength': len(texture)})
        doc['images'] = [{'bufferView': 3, 'mimeType': 'image/png'}]
        doc['textures'] = [{'source': 0}]
        doc['materials'] = [{'pbrMetallicRoughness': {
            'baseColorTexture': {'index': 0}, 'metallicRoughnessTexture': {'index': 0}}}]
        doc['meshes'][0]['primitives'][0]['material'] = 0
    if mutate:
        mutate(doc)
    raw = json.dumps(doc, separators=(',', ':')).encode()
    raw += b' ' * (-len(raw) % 4)
    binary += b'\0' * (-len(binary) % 4)
    return (struct.pack('<III', 0x46546C67, 2, 28 + len(raw) + len(binary))
            + struct.pack('<II', len(raw), 0x4E4F534A) + raw
            + struct.pack('<II', len(binary), 0x004E4942) + binary)


class H100PrintCollectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        cls.pem = cls.key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
        atlas = io.BytesIO()
        image = Image.linear_gradient('L').resize((8192, 8192))
        image.save(atlas, format='PNG')
        image.close()
        cls.atlas = atlas.getvalue()
        cls.source_bytes = {name: png((64, 96), shift=index * 41, mask=name == 'mask.png')
                            for index, name in enumerate(('original-fourview.png', 'reference.png', 'mask.png'))}
        cls.profile = copy.deepcopy(prep.REVIEWED_PRINT_PROFILE)
        cls.native = glb(cls.atlas)
        cls.game = glb(cls.atlas, .2)
        cls.make_vertices_mm = np.array([[0, 0, 0], [200, 0, 0], [0, 200, 0], [0, 0, 200]], dtype=float)
        cls.make_faces = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]], dtype=np.int32)
        cls.make = glb(b'', textured=False,
                       vertices=cls.make_vertices_mm[:, [0, 2, 1]] * [1, 1, -1] / 1000)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'native.glb'
            path.write_bytes(cls.native)
            cls.texture_evidence = inspect_glb_textures(path, expected_size=8192)
            cls.texture_evidence.update(atlasResizedAfterBake=False, observed8KDetailClaimed=False,
                geometry8KClaimed=False, detailOrigin='NATIVE_DECODER_PBR_VOLUME_BAKED_TO_UV_ATLAS')
            path.write_bytes(cls.game)
            cls.game_texture_evidence = inspect_glb_textures(path, expected_size=8192)
            vertices, faces = cls.make_vertices_mm, cls.make_faces
            write_stl(Path(directory) / 'make.stl', vertices, faces)
            write_3mf(Path(directory) / 'make.3mf', vertices, faces)
            cls.stl = (Path(directory) / 'make.stl').read_bytes()
            cls.threemf = (Path(directory) / 'make.3mf').read_bytes()
            buffer = io.BytesIO()
            np.savez_compressed(buffer, vertices=vertices.astype(np.float32), faces=faces,
                                coords=np.zeros((4, 3), dtype=np.int32), attrs=np.zeros((4, 6), dtype=np.float32))
            cls.decoder = buffer.getvalue()
        cls.render_bytes = {f'outputs/{kind}_{view}.png': png((768, 960), shift=35 * index + 77 * kind_index)
            for kind_index, kind in enumerate(('pbr', 'clay'))
            for index, view in enumerate(('front', 'three_quarter', 'side', 'back'))}

    def fixture(self, make=False, make_vertices_mm=None):
        cfg = {'id': recovery.EXPERIMENT_ID, 'scope': recovery.FIXED_SCOPE,
               'sourceManifestSha256': prep.FROZEN_SOURCE_SHA256,
               'reviewManifestSha256': hashlib.sha256(prep.REVIEW.read_bytes()).hexdigest(),
               'jobId': recovery.FIXED_JOB_ID, 'sourceReview': {'accepted': True},
               'expiresBefore': '2026-10-18T17:30:00Z', 'publicKeyPem': self.pem,
               'images': [{'name': name, 'sha256': hashlib.sha256(raw).hexdigest(),
                           'bytes': len(raw), 'width': 64, 'height': 96}
                          for name, raw in self.source_bytes.items()],
               'settings': {'seed': 42, 'resolution': 1536, 'textureSize': 8192, 'targetFaces': 1000000},
               'printProfile': copy.deepcopy(self.profile)}
        sources = {item['name']: item for item in cfg['images']}
        job = {'revision': H100_PRINT_REVISION, 'jobId': cfg['jobId'], 'scope': cfg['scope'],
               'reference': {'key': recovery.PREFIX + 'reference.png', 'sha256': sources['reference.png']['sha256']},
               'mask': {'key': recovery.PREFIX + 'mask.png', 'sha256': sources['mask.png']['sha256']},
               'planner': {'model': 'gpt-6-astra', 'responseId': 'resp_fixture',
                           'referenceSha256': sources['reference.png']['sha256']},
               'plan': {'subject': 'robot', 'description': 'Offline fixture; DO_NOT_PUBLISH_THIS_PLAN',
                        'preserve': ['fixture'], 'unseenSurfaces': 'Unknown', 'makeStatus': 'NOT_VALIDATED'},
               'settings': cfg['settings'], 'printProfile': cfg['printProfile'],
               'budget': {'maxGpuMicroUsd': 4000000, 'rateMicroUsdPerSecond': 1331,
                          'executionSeconds': 1800, 'coldStartAllowanceSeconds': 600,
                          'idleSeconds': 5, 'expiresAt': 1792263600000}}
        fp = fingerprint(job)
        flags = dict.fromkeys(recovery.APPROVALS, False)
        gpu = {'name': 'NVIDIA H100 OFFLINE_FIXTURE', 'computeCapability': [9, 0],
               'vramBytes': 80_000_000_000, 'kernelPreflight': {'status': 'PASS', 'fixtureOnly': True},
               'source': 'CUDA_RUNTIME_QUERY',
               'configuredImage': 'ghcr.io/teslaeco/worldifact-runpod3d@sha256:' + 'c' * 64}
        raw = {'raw/decoder.npz': self.decoder, 'raw/original.glb': self.native,
               'outputs/game.glb': self.game, 'outputs/source.blend': b'BLENDER-v403_FIXTURE',
               **self.render_bytes}
        encode = lambda value: json.dumps(value, sort_keys=True, separators=(',', ':')).encode()
        raw['raw/engine.json'] = encode({**flags, 'geometryEngine': 'microsoft/TRELLIS.2-4B',
            'sourceSha256': job['reference']['sha256'], 'maskSha256': job['mask']['sha256'],
            'settings': cfg['settings'], 'gpu': gpu, 'decoderSha256': hashlib.sha256(self.decoder).hexdigest()})
        raw['raw/texture-evidence.json'] = encode(self.texture_evidence)
        raw['outputs/qa.initial.json'] = encode({**flags, 'renderStatus': 'PENDING'})
        raw['outputs/scene-report.json'] = encode({**flags, 'sourceGeometryEditedForGame': False})
        qa = {**flags, 'renderStatus': 'COMPLETE', 'views': {
            Path(name).stem: {'filename': Path(name).name, 'bytes': len(value), 'sha256': hashlib.sha256(value).hexdigest()}
            for name, value in self.render_bytes.items()}}
        raw['outputs/qa.json'] = encode(qa)
        if make:
            raw.update({'outputs/make.glb': self.make, 'outputs/make.stl': self.stl,
                        'outputs/make.3mf': self.threemf, 'outputs/make.blend': b'BLENDER-v403_MAKE_FIXTURE'})
            if make_vertices_mm is not None:
                with tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    write_stl(root / 'make.stl', make_vertices_mm, self.make_faces)
                    write_3mf(root / 'make.3mf', make_vertices_mm, self.make_faces)
                    raw['outputs/make.stl'] = (root / 'make.stl').read_bytes()
                    raw['outputs/make.3mf'] = (root / 'make.3mf').read_bytes()
                raw['outputs/make.glb'] = glb(b'', textured=False,
                    vertices=make_vertices_mm[:, [0, 2, 1]] * [1, 1, -1] / 1000)
        measured_vertices = self.make_vertices_mm if make_vertices_mm is None else make_vertices_mm
        measured_geometry = {'topologyPassed': make,
            'boundsMm': [measured_vertices.min(axis=0).tolist(), measured_vertices.max(axis=0).tolist()],
            'dimensionsMm': np.ptp(measured_vertices, axis=0).tolist()}
        raw['outputs/print-qa.json'] = encode({**flags, 'status': 'REVIEW_REQUIRED' if make else 'REFUSED',
            'makeArtifactsExported': make, 'makeGeometry': measured_geometry,
            'files': [{'filename': Path(name).name, 'bytes': len(raw[name]), 'sha256': hashlib.sha256(raw[name]).hexdigest()}
                      for name in sorted(recovery.MAKE)] if make else []})
        artifacts = {name: {'key': recovery.PREFIX + name, 'bytes': len(value),
                           'sha256': hashlib.sha256(value).hexdigest(), 'mime': recovery.ARTIFACT_TYPES[name]}
                     for name, value in raw.items()}
        final = {'revision': H100_PRINT_REVISION, 'jobId': cfg['jobId'], 'fingerprint': fp,
                 'state': 'REVIEW_REQUIRED', 'artifacts': list(artifacts.values()), **flags,
                 'inferenceAttempts': 1, 'referenceSha256': job['reference']['sha256'],
                 'planner': job['planner'], 'printProfile': cfg['printProfile'],
                 'geometryEngine': 'microsoft/TRELLIS.2-4B', 'gpuEvidence': gpu,
                 'textureEvidence': self.texture_evidence, 'gameTextureEvidence': self.game_texture_evidence,
                 'makeArtifactsExported': make, 'makeStatus': 'REVIEW_REQUIRED' if make else 'REFUSED'}
        binding = {name: copy.deepcopy(cfg[name]) for name in
                   ('sourceManifestSha256', 'reviewManifestSha256', 'printProfile')}
        receipts = {'operator-dispatch-claim.json': {**binding, 'job': job, 'fingerprint': fp},
                    'astra-dispatch-claim.json': dict(binding), 'astra-review-receipt.json': dict(binding),
                    'operator-run-claim.json': dict(binding), 'operator-execution.json': dict(binding),
                    'claim.json': {'revision': H100_PRINT_REVISION, 'fingerprint': fp},
                    'result.json': final, 'prepared-job.json': job,
                    'astra-response.json': {'id': 'resp_fixture', 'privateText': 'DO_NOT_PUBLISH_THIS_PLAN'}}
        for name, spec in artifacts.items():
            receipts['checkpoints/' + name + '.json'] = {
                'revision': H100_PRINT_REVISION, 'jobId': cfg['jobId'], 'fingerprint': fp,
                'state': 'ARTIFACT_DURABLE', 'artifact': spec}
        objects = {name: (value, artifacts[name]['mime'], {'sha256': artifacts[name]['sha256']})
                   for name, value in raw.items()}
        for name, value in receipts.items():
            objects[name] = (encode(value), 'application/json', {})
        for name, value in self.source_bytes.items():
            objects[name] = (value, 'image/png', {'sha256': hashlib.sha256(value).hexdigest()})
        return cfg, ReadOnlyClient(objects), receipts, artifacts

    def update_receipt(self, client, name, value):
        client.objects[name] = (json.dumps(value).encode(), 'application/json', {})

    def decrypt_part(self, data, key=None):
        key = key or self.key
        size = struct.unpack('>I', data[:4])[0]
        aad = data[4:4 + size]
        header = json.loads(aad)
        secret = key.decrypt(bytes.fromhex(header['wrappedKey']), padding.OAEP(
            mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=recovery.FORMAT.encode()))
        decryptor = Cipher(algorithms.AES(secret), modes.GCM(bytes.fromhex(header['nonce']), data[-16:])).decryptor()
        decryptor.authenticate_additional_data(aad)
        plain = decryptor.update(data[4 + size:-16]) + decryptor.finalize()
        self.assertEqual(len(plain), header['bytes'])
        self.assertEqual(hashlib.sha256(plain).hexdigest(), header['sha256'])
        return header, plain

    def recovered_zip(self, directory, report):
        parts = []
        for index, part in enumerate(report['chunks']):
            raw = (directory / part['file']).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), part['sha256'])
            header, plain = self.decrypt_part(raw)
            self.assertEqual((header['chunkIndex'], header['chunkCount']), (index, len(report['chunks'])))
            self.assertEqual(header['archiveSha256'], report['archive']['sha256'])
            parts.append(plain)
        archive = b''.join(parts)
        self.assertEqual(hashlib.sha256(archive).hexdigest(), report['archive']['sha256'])
        return zipfile.ZipFile(io.BytesIO(archive))

    def test_complete_18_file_result_roundtrips_native_sources_and_private_receipts(self):
        cfg, client, _, _ = self.fixture()
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'sealed'
            report = recovery.collect(client, recovery.STORAGE_BUCKET, cfg, output)
            self.assertTrue(report['completeArtifactSet'], report['failures'] + report['bindingIssues'])
            self.assertEqual(report['reviewManifestSha256'], cfg['reviewManifestSha256'])
            self.assertEqual(report['sourceManifestSha256'], prep.FROZEN_SOURCE_SHA256)
            self.assertEqual(report['printProfile'], prep.REVIEWED_PRINT_PROFILE)
            self.assertEqual(report['artifactCount'], 18)
            self.assertEqual(report['recoveredSourceImageCount'], 3)
            self.assertTrue(report['recoveredNativeDecoder'])
            self.assertEqual({key: report[key] for key in recovery.APPROVALS}, dict.fromkeys(recovery.APPROVALS, False))
            self.assertEqual((report['gpuRequests'], report['astraRequests'], report['storageWrites']), (0, 0, 0))
            public = (output / 'manifest.json').read_text()
            self.assertNotIn('DO_NOT_PUBLISH_THIS_PLAN', public)
            self.assertNotIn('https://', public)
            self.assertEqual({path.suffix for path in output.iterdir()}, {'.json', '.sealed'})
            with self.recovered_zip(output, report) as archive:
                self.assertEqual(archive.read('raw/decoder.npz'), self.decoder)
                self.assertEqual(archive.read('raw/original.glb'), self.native)
                self.assertEqual(archive.read('source/original-fourview.png'), self.source_bytes['original-fourview.png'])
                self.assertIn(b'DO_NOT_PUBLISH_THIS_PLAN', archive.read('receipts/prepared-job.json'))
                self.assertIn('receipts/checkpoints/raw/decoder.npz.json', archive.namelist())
            actual = report['qualityEvidence']['outputs/game.glb']
            self.assertEqual(actual['triangles'], 4)
            self.assertEqual(actual['textures']['images'][0]['width'], 8192)
            self.assertTrue(actual['textures']['images'][0]['decoded'])

    def test_22_file_make_result_checks_actual_geometry_units_and_never_approves_print(self):
        cfg, client, _, _ = self.fixture(make=True)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'sealed'
            report = recovery.collect(client, recovery.STORAGE_BUCKET, cfg, output)
            self.assertTrue(report['completeArtifactSet'], report['failures'] + report['bindingIssues'])
            self.assertEqual(report['artifactCount'], 22)
            for name in ('outputs/make.glb', 'outputs/make.stl', 'outputs/make.3mf'):
                self.assertEqual(report['qualityEvidence'][name]['triangles'], 4)
                self.assertAlmostEqual(max(report['qualityEvidence'][name]['dimensionsMm']), 200, places=3)
            self.assertFalse(report['printReady'])
            with self.recovered_zip(output, report) as archive:
                self.assertTrue(recovery.MAKE <= set(archive.namelist()))

    def test_make_repair_height_deviation_is_measured_without_rejecting_consistent_exports(self):
        # Non-symmetric translated bounds expose the axis sign and lower/upper
        # endpoint conversion. The synthetic change is not a real repair test.
        vertices = self.make_vertices_mm * [.3, .2, .999] + [-30., -15., -.2]
        cfg, client, _, _ = self.fixture(make=True, make_vertices_mm=vertices)
        with tempfile.TemporaryDirectory() as directory:
            report = recovery.collect(client, recovery.STORAGE_BUCKET, cfg, Path(directory) / 'sealed')
        self.assertTrue(report['completeArtifactSet'], report['failures'] + report['bindingIssues'])
        measured = report['qualityEvidence']['outputs/print-qa.json']['makeGeometryValidation']
        self.assertTrue(measured['boundsMatchMakeGeometry'])
        self.assertTrue(measured['consistentAcrossFormats'])
        self.assertEqual(measured['boundsCoordinateSystem'], 'BLENDER_Z_UP')
        self.assertFalse(measured['manufacturingAccuracyVerified'])
        for record in measured['formats'].values():
            np.testing.assert_allclose(record['boundsMm'], [vertices.min(axis=0), vertices.max(axis=0)], atol=.0001)
            self.assertAlmostEqual(record['heightMm'], 199.8, places=3)
            self.assertAlmostEqual(record['targetHeightDeviationMm'], -.2, places=3)
        self.assertAlmostEqual(max(report['qualityEvidence']['outputs/game.glb']['dimensionsMm']), 200, places=3)

    def test_make_bounds_must_match_qa_and_all_formats_after_axis_conversion(self):
        vertices = self.make_vertices_mm * [.3, .2, .999] + [-30., -15., -.2]
        expected = {'boundsMm': [vertices.min(axis=0).tolist(), vertices.max(axis=0).tolist()],
                    'dimensionsMm': np.ptp(vertices, axis=0).tolist()}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'make.glb').write_bytes(glb(b'', textured=False,
                vertices=vertices[:, [0, 2, 1]] * [1, 1, -1] / 1000))
            write_stl(root / 'make.stl', vertices, self.make_faces)
            write_3mf(root / 'make.3mf', vertices, self.make_faces)
            evidence = {f'outputs/make.{ext}': recovery.validate_file(root / f'make.{ext}',
                f'outputs/make.{ext}', {'printProfile': self.profile}) for ext in ('glb', 'stl', '3mf')}
            self.assertTrue(recovery.make_geometry_evidence(evidence, expected, 200)['consistentAcrossFormats'])
            for extension, error in (('glb', 'MAKE_GLB_BOUNDS_CHANGED'), ('stl', 'MAKE_STL_BOUNDS_CHANGED'),
                                     ('3mf', 'MAKE_THREEMF_BOUNDS_CHANGED')):
                with self.subTest(format=extension):
                    changed = copy.deepcopy(evidence)
                    field, shift = ('boundsNativeUnits', .001) if extension == 'glb' else ('boundsMm', 1.)
                    # Uniform translation preserves dimensions and triangles;
                    # accepting sizes alone would miss this mismatch.
                    for row in changed[f'outputs/make.{extension}'][field]:
                        row[0] += shift
                    with self.assertRaisesRegex(recovery.CollectionError, '^' + error + '$'):
                        recovery.make_geometry_evidence(changed, expected, 200)
            for missing_or_false in (None, [[0, 0, 0], [60, 40, float('nan')]], [[0, 0, 0], [60, 40, True]]):
                with self.subTest(bounds=missing_or_false):
                    with self.assertRaisesRegex(recovery.CollectionError, '^MAKE_BOUNDS_REPORT_INVALID$'):
                        recovery.make_geometry_evidence(evidence, {**expected, 'boundsMm': missing_or_false}, 200)
            wrong_qa = {**expected, 'boundsMm': (np.asarray(expected['boundsMm']) + [1, 0, 0]).tolist()}
            with self.assertRaisesRegex(recovery.CollectionError, '^MAKE_GLB_BOUNDS_CHANGED$'):
                recovery.make_geometry_evidence(evidence, wrong_qa, 200)

    def test_terminated_worker_recovers_every_checkpoint_without_a_final_result(self):
        cfg, client, _, artifacts = self.fixture()
        del client.objects['result.json']
        kept = {'raw/decoder.npz', 'raw/engine.json', 'raw/original.glb'}
        for name in artifacts:
            if name not in kept:
                client.objects.pop('checkpoints/' + name + '.json')
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'sealed'
            report = recovery.collect(client, recovery.STORAGE_BUCKET, cfg, output)
            self.assertEqual(report['workerState'], 'INCOMPLETE_CHECKPOINTS')
            self.assertFalse(report['completeArtifactSet'])
            self.assertEqual(report['artifactCount'], 3)
            self.assertTrue(report['recoveredNativeDecoder'])
            with self.recovered_zip(output, report) as archive:
                self.assertEqual(archive.read('raw/decoder.npz'), self.decoder)

    def test_failed_final_also_recovers_additional_immutable_checkpoints(self):
        cfg, client, receipts, artifacts = self.fixture()
        final = receipts['result.json']
        final['state'] = 'FAILED_RECONCILE'
        final['artifacts'] = [artifacts['raw/decoder.npz']]
        self.update_receipt(client, 'result.json', final)
        kept = {'raw/decoder.npz', 'raw/engine.json'}
        for name in artifacts:
            if name not in kept:
                client.objects.pop('checkpoints/' + name + '.json')
        with tempfile.TemporaryDirectory() as directory:
            report = recovery.collect(client, recovery.STORAGE_BUCKET, cfg, Path(directory) / 'sealed')
            self.assertEqual(report['workerState'], 'FAILED_RECONCILE')
            self.assertEqual(report['artifactCount'], 2)
            self.assertFalse(report['completeArtifactSet'])

    def test_changed_bytes_are_excluded_but_other_verified_artifacts_are_recoverable(self):
        cfg, client, _, _ = self.fixture()
        name = 'outputs/pbr_front.png'
        raw, mime, metadata = client.objects[name]
        client.objects[name] = (raw[:-1] + bytes([raw[-1] ^ 1]), mime, metadata)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'sealed'
            report = recovery.collect(client, recovery.STORAGE_BUCKET, cfg, output)
            self.assertFalse(report['completeArtifactSet'])
            self.assertIn({'file': name, 'phase': 'BYTES', 'reason': 'ARTIFACT_BYTES_CHANGED'}, report['failures'])
            with self.recovered_zip(output, report) as archive:
                self.assertNotIn(name, archive.namelist())
                self.assertEqual(archive.read('raw/decoder.npz'), self.decoder)

    def test_changed_job_fingerprint_source_or_false_approval_refuses(self):
        for kind in ('fingerprint', 'source', 'approval'):
            with self.subTest(kind=kind):
                cfg, client, receipts, _ = self.fixture()
                if kind == 'fingerprint':
                    receipts['result.json']['fingerprint'] = 'f' * 64
                    self.update_receipt(client, 'result.json', receipts['result.json'])
                elif kind == 'source':
                    cfg['images'][1]['sha256'] = 'e' * 64
                else:
                    receipts['result.json']['physicalPrintVerified'] = True
                    self.update_receipt(client, 'result.json', receipts['result.json'])
                with self.assertRaises(recovery.CollectionError):
                    recovery.inspect_receipts(client, recovery.STORAGE_BUCKET, cfg)

    def test_recovery_requires_effective_profile_and_matching_review_in_durable_claims(self):
        for field, value in (('minWallMm', 1.8), ('minFeatureMm', 1.2), ('clearanceMm', .3)):
            cfg, client, _, _ = self.fixture()
            cfg['printProfile'][field] = value
            with self.subTest(field=field), self.assertRaisesRegex(recovery.CollectionError,
                    '^H100_REVIEWED_PRINT_PROFILE_REQUIRED$'):
                recovery.inspect_receipts(client, recovery.STORAGE_BUCKET, cfg)
            self.assertEqual(client.reads, [])
        for name in ('astra-dispatch-claim.json', 'astra-review-receipt.json',
                     'operator-run-claim.json', 'operator-execution.json', 'operator-dispatch-claim.json'):
            cfg, client, receipts, _ = self.fixture()
            changed = copy.deepcopy(receipts[name]); changed['reviewManifestSha256'] = 'f' * 64
            self.update_receipt(client, name, changed)
            code = 'DISPATCH_SOURCE_BINDING_CHANGED' if name == 'operator-dispatch-claim.json' else 'RECEIPT_REVIEW_BINDING_CHANGED'
            with self.subTest(receipt=name), self.assertRaisesRegex(recovery.CollectionError, '^' + code + '$'):
                recovery.inspect_receipts(client, recovery.STORAGE_BUCKET, cfg)

    def test_conflicting_checkpoint_or_path_escape_is_not_collected(self):
        for change in ('hash', 'path'):
            cfg, client, receipts, _ = self.fixture()
            name = 'checkpoints/raw/decoder.npz.json'
            saved = copy.deepcopy(receipts[name])
            saved['artifact']['sha256' if change == 'hash' else 'key'] = ('d' * 64 if change == 'hash'
                else recovery.PREFIX + '../another-job/model.glb')
            self.update_receipt(client, name, saved)
            with self.assertRaises(recovery.CollectionError):
                recovery.inspect_receipts(client, recovery.STORAGE_BUCKET, cfg)

    def test_total_size_limit_stops_before_any_artifact_or_source_download(self):
        cfg, client, receipts, artifacts = self.fixture()
        for name in ('raw/decoder.npz', 'raw/original.glb', 'outputs/game.glb',
                     'outputs/source.blend', 'outputs/pbr_front.png'):
            artifacts[name]['bytes'] = (1024 if name.endswith('.npz') else 256) * recovery.MIB
        receipts['result.json']['artifacts'] = list(artifacts.values())
        self.update_receipt(client, 'result.json', receipts['result.json'])
        for name, artifact in artifacts.items():
            relative = 'checkpoints/' + name + '.json'
            receipts[relative]['artifact'] = artifact
            self.update_receipt(client, relative, receipts[relative])
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(recovery.CollectionError, '^DELIVERY_TOTAL_SIZE_LIMIT$'):
                recovery.collect(client, recovery.STORAGE_BUCKET, cfg, Path(directory) / 'sealed')
        self.assertTrue(all(name in recovery.RECEIPTS or name.startswith('checkpoints/') for name in client.reads))

    def test_external_glb_and_unbounded_accessor_refuse_before_geometry_loader(self):
        import trimesh
        for mutate in (lambda doc: doc['buffers'][0].update(uri='https://private.example'),
                       lambda doc: doc['images'][0].update(uri='data:image/png;base64,AA=='),
                       lambda doc: doc['accessors'][0].update(count=100_000_000)):
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / 'bad.glb'
                path.write_bytes(glb(self.atlas, mutate=mutate))
                with patch.object(trimesh, 'load_scene') as importer:
                    with self.assertRaises(recovery.CollectionError):
                        recovery.inspect_glb(path, textured=True, height_mm=None)
                    importer.assert_not_called()

    def test_small_atlas_blank_render_and_incorrect_stl_units_cannot_qualify(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / 'low.glb'
            path.write_bytes(glb(png((64, 64))))
            with self.assertRaisesRegex(ValueError, 'TEXTURE_DIMENSIONS_OR_FORMAT_MISMATCH'):
                recovery.inspect_glb(path, textured=True, height_mm=None)
            image = Image.new('RGB', (768, 960), 'white')
            image.save(root / 'blank.png')
            with self.assertRaisesRegex(recovery.CollectionError, '^RENDER_HAS_NO_PIXEL_VARIATION$'):
                recovery.inspect_png(root / 'blank.png', (768, 960))
            (root / 'make.stl').write_bytes(self.stl)
            with self.assertRaisesRegex(recovery.CollectionError, '^STL_PHYSICAL_SCALE_CHANGED$'):
                recovery.inspect_stl(root / 'make.stl', 100)

    def test_uniform_8192_base_color_and_changed_final_texture_proof_cannot_qualify(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = io.BytesIO()
            image = Image.new('L', (8192, 8192), 127)
            image.save(output, format='PNG')
            image.close()
            (root / 'uniform.glb').write_bytes(glb(output.getvalue()))
            with self.assertRaisesRegex(recovery.CollectionError, '^BASE_COLOR_TEXTURE_HAS_NO_PIXEL_VARIATION$'):
                recovery.inspect_glb(root / 'uniform.glb', textured=True, height_mm=None)
            cfg, client, receipts, _ = self.fixture()
            final = copy.deepcopy(receipts['result.json'])
            final['gameTextureEvidence']['glbSha256'] = 'f' * 64
            self.update_receipt(client, 'result.json', final)
            report = recovery.collect(client, recovery.STORAGE_BUCKET, cfg, root / 'sealed')
            self.assertFalse(report['completeArtifactSet'])
            self.assertIn('FINAL_GAME_TEXTURE_EVIDENCE_CHANGED', report['bindingIssues'])

    def test_npz_object_dtype_and_3mf_entities_are_never_loaded(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            np.savez(root / 'unsafe.npz', vertices=np.array([[object(), object(), object()]], dtype=object),
                     faces=np.zeros((1, 3), dtype=np.int32), coords=np.zeros((1, 3), dtype=np.int32),
                     attrs=np.zeros((1, 6), dtype=np.float32))
            with self.assertRaisesRegex(recovery.CollectionError, '^DECODER_ARRAY_HEADER_INVALID$'):
                recovery.inspect_decoder(root / 'unsafe.npz')
            with zipfile.ZipFile(root / 'unsafe.3mf', 'w') as archive:
                archive.writestr('[Content_Types].xml', b'x')
                archive.writestr('_rels/.rels', b'x')
                archive.writestr('3D/3dmodel.model', b'<!DOCTYPE model [<!ENTITY leak SYSTEM "file:///etc/passwd">]><model/>')
            with self.assertRaisesRegex(recovery.CollectionError, '^THREEMF_XML_LIMIT_OR_DECLARATION$'):
                recovery.inspect_3mf(root / 'unsafe.3mf', 200)

    def test_independent_chunk_authentication_rejects_tamper_and_other_recipient(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'private.zip'
            payload = b'PRIVATE-NATIVE-CHECKPOINT\0' * 700
            source.write_bytes(payload)
            report = recovery.seal_archive(source, self.key.public_key(), root / 'sealed', part_size=4096)
            self.assertGreater(len(report['chunks']), 1)
            recovered, nonces, wrapped = [], set(), set()
            for item in report['chunks']:
                path = root / 'sealed' / item['file']
                raw = path.read_bytes()
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                self.assertLessEqual(len(raw), recovery.MAX_PART)
                header, plain = self.decrypt_part(raw)
                recovered.append(plain)
                nonces.add(header['nonce'])
                wrapped.add(header['wrappedKey'])
                tampered = bytearray(raw)
                tampered[-1] ^= 1
                with self.assertRaises(InvalidTag):
                    self.decrypt_part(bytes(tampered))
            self.assertEqual(b''.join(recovered), payload)
            self.assertEqual(len(nonces), len(report['chunks']))
            self.assertEqual(len(wrapped), len(report['chunks']))
            other = rsa.generate_private_key(public_exponent=65537, key_size=3072)
            with self.assertRaises(ValueError):
                self.decrypt_part(raw, other)
            with self.assertRaises(FileExistsError):
                recovery.seal_archive(source, self.key.public_key(), root / 'sealed', part_size=4096)

    def test_expired_source_authorization_does_not_block_read_only_native_recovery(self):
        cfg, client, _, _ = self.fixture()
        cfg['expiresBefore'] = '2020-01-01T00:00:00Z'
        inspection = recovery.inspect_receipts(client, recovery.STORAGE_BUCKET, cfg)
        self.assertEqual(inspection['state'], 'REVIEW_REQUIRED')
        self.assertIn('raw/decoder.npz', inspection['artifacts'])

    def test_403_or_ambiguous_404_never_becomes_an_absent_receipt(self):
        for error in (ReadError('AccessDenied', 403), ReadError('NoSuchKey', 403), ReadError('UnknownError', 404)):
            client = ReadOnlyClient()
            with patch.object(client, 'get_object', side_effect=error):
                with self.assertRaisesRegex(recovery.CollectionError, '^RECEIPT_READ_UNAVAILABLE$'):
                    recovery.get_json(client, recovery.STORAGE_BUCKET, 'result.json')


class GPUResumeCollectionTests(unittest.TestCase):
    """Real local receipt validators and encryption; no provider API or GPU."""

    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=3072)

    def setUp(self):
        # Lazy import avoids the existing shared ReadOnlyClient fixture cycle.
        from test_h100_print_gpu_resume import GPUResumeFixture
        self.f = GPUResumeFixture()
        self.addCleanup(self.f.close)
        self.f.cfg['publicKeyPem'] = self.key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()

    decrypt_part = H100PrintCollectTests.decrypt_part
    recovered_zip = H100PrintCollectTests.recovered_zip
    update_receipt = H100PrintCollectTests.update_receipt

    def client(self):
        return ReadOnlyClient({key[len(recovery.PREFIX):]: (
            raw, 'image/png' if key.endswith('.png') else 'application/json',
            {'sha256': hashlib.sha256(raw).hexdigest()})
            for key, raw in self.f.store.values.items()})

    def operator_proof(self):
        return {**{key: copy.deepcopy(self.f.cfg[key]) for key in
                   ('sourceManifestSha256', 'reviewManifestSha256', 'printProfile')},
                'githubRunId': self.f.env['GITHUB_RUN_ID'],
                'gpuResume': self.f.chain(), 'plannerResume': self.f.planner_chain()}

    def dispatch(self, client):
        job = json.loads(self.f.original['prepared-job.json'])
        # Dispatch is allowed to refresh the expired execution allowance only.
        job['budget']['expiresAt'] += 3600000
        fp = fingerprint(job)
        value = {**self.operator_proof(), 'job': job, 'fingerprint': fp}
        self.update_receipt(client, 'operator-dispatch-claim.json', value)
        self.update_receipt(client, 'claim.json', {
            'revision': H100_PRINT_REVISION, 'jobId': recovery.FIXED_JOB_ID, 'fingerprint': fp})
        return value

    def test_gpu_activation_before_dispatch_seals_all_six_unchanged_planner_receipts(self):
        client = self.client()
        before = copy.deepcopy(self.f.store.values)
        report = recovery.collect(client, recovery.STORAGE_BUCKET, self.f.cfg,
                                  self.f.root / 'sealed', root=self.f.root)
        self.assertEqual(report['workerState'], 'NOT_DISPATCHED')
        self.assertFalse(report['completeArtifactSet'])
        self.assertEqual(report['artifactCount'], 0)
        self.assertEqual(report['gpuResume'], self.f.chain())
        self.assertEqual(report['plannerResume'], self.f.planner_chain())
        self.assertEqual(report['gpuResume']['astraCallsAdded'], 0)
        self.assertEqual(len(report['plannerResume']['attempts']), 2)
        self.assertEqual(report['recoveredSourceImageCount'], 3)
        self.assertEqual((report['gpuRequests'], report['astraRequests'], report['storageWrites']), (0, 0, 0))
        self.assertEqual(self.f.store.values, before)
        self.assertEqual(len(self.f.planner.calls), 2)
        with self.recovered_zip(self.f.root / 'sealed', report) as archive:
            for name, raw in self.f.original.items():
                self.assertEqual(archive.read('receipts/' + name), raw)
            self.assertEqual(json.loads(archive.read('delivery-report.json'))['gpuResume'], self.f.chain())
        outside = (self.f.root / 'sealed/manifest.json').read_text()
        self.assertNotIn('OFFLINE_NEVER_RESUBMIT_SENTINEL', outside)
        self.assertNotIn('OFFLINE armored robot fixture.', outside)
        self.assertNotIn('https://', outside)
        self.assertEqual({key: report[key] for key in recovery.APPROVALS}, dict.fromkeys(recovery.APPROVALS, False))

    def test_gpu_failure_preserves_checkpoint_bytes_and_both_chains_without_success(self):
        client = self.client()
        proof = self.operator_proof()
        self.update_receipt(client, 'operator-run-claim.json', proof)
        self.update_receipt(client, 'operator-execution.json', {**proof, 'status': 'FAILED_RECONCILE'})
        dispatch = self.dispatch(client)
        buffer = io.BytesIO()
        np.savez_compressed(buffer, vertices=np.zeros((4, 3), dtype=np.float32),
                            faces=np.array([[0, 1, 2], [0, 3, 1]], dtype=np.int32),
                            coords=np.zeros((4, 3), dtype=np.int32), attrs=np.zeros((4, 6), dtype=np.float32))
        raw = buffer.getvalue()
        artifact = {'key': recovery.PREFIX + 'raw/decoder.npz', 'bytes': len(raw),
                    'sha256': hashlib.sha256(raw).hexdigest(), 'mime': 'application/octet-stream'}
        client.objects['raw/decoder.npz'] = (raw, artifact['mime'], {'sha256': artifact['sha256']})
        identity = {'revision': H100_PRINT_REVISION, 'jobId': recovery.FIXED_JOB_ID,
                    'fingerprint': dispatch['fingerprint']}
        self.update_receipt(client, 'checkpoints/raw/decoder.npz.json', {
            **identity, 'state': 'ARTIFACT_DURABLE', 'artifact': artifact})
        for final_exists in (False, True):
            if final_exists:
                self.update_receipt(client, 'result.json', {**identity, 'state': 'FAILED_RECONCILE',
                    'artifacts': [], 'printReady': False, 'visualAccepted': False})
            output = self.f.root / ('with-final' if final_exists else 'without-final')
            with self.subTest(final=final_exists):
                report = recovery.collect(client, recovery.STORAGE_BUCKET, self.f.cfg, output, root=self.f.root)
                self.assertEqual(report['workerState'], 'FAILED_RECONCILE' if final_exists else 'INCOMPLETE_CHECKPOINTS')
                self.assertEqual(report['artifactCount'], 1)
                self.assertEqual(report['checkpointCount'], 1)
                self.assertFalse(report['completeArtifactSet'])
                self.assertTrue(report['recoveredNativeDecoder'])
                self.assertEqual(report['gpuResume'], proof['gpuResume'])
                self.assertEqual(report['plannerResume'], proof['plannerResume'])
                with self.recovered_zip(output, report) as archive:
                    self.assertEqual(archive.read('raw/decoder.npz'), raw)
                    for name, prior in self.f.original.items():
                        self.assertEqual(archive.read('receipts/' + name), prior)

    def test_gpu_resume_rejects_changes_to_each_of_the_six_frozen_raw_receipts(self):
        client = self.client()
        for name in self.f.original:
            record = client.objects[name]
            client.objects[name] = (record[0] + b' ', record[1], record[2])
            with self.subTest(receipt=name), self.assertRaises(recovery.CollectionError):
                recovery.inspect_receipts(client, recovery.STORAGE_BUCKET, self.f.cfg, root=self.f.root)
            client.objects[name] = record
        proof = self.operator_proof()
        self.update_receipt(client, 'operator-run-claim.json', proof)
        del client.objects['astra-repair-response.json']
        with self.assertRaises(recovery.CollectionError):
            recovery.inspect_receipts(client, recovery.STORAGE_BUCKET, self.f.cfg, root=self.f.root)

    def test_gpu_operator_chains_and_new_run_must_match_even_before_dispatch(self):
        client = self.client()
        proof = self.operator_proof()
        names = ('operator-run-claim.json', 'operator-execution.json')
        for name in names:
            self.update_receipt(client, name, proof)
        for name in names:
            for field, value, error in (
                ('gpuResume', None, 'GPU_RESUME_OPERATOR_PROVENANCE_CHANGED'),
                ('plannerResume', None, 'GPU_RESUME_OPERATOR_PROVENANCE_CHANGED'),
                ('githubRunId', proof['gpuResume']['priorExecutionRunId'], 'GPU_RESUME_OPERATOR_RUN_CHANGED'),
                ('githubRunId', '999999999', 'GPU_RESUME_OPERATOR_RUN_CHANGED'),
            ):
                self.update_receipt(client, name, {**proof, field: value})
                with self.subTest(receipt=name, field=field, value=value), self.assertRaisesRegex(
                        recovery.CollectionError, '^' + error + '$'):
                    recovery.inspect_receipts(client, recovery.STORAGE_BUCKET, self.f.cfg, root=self.f.root)
                self.update_receipt(client, name, proof)
        inspection = recovery.inspect_receipts(client, recovery.STORAGE_BUCKET, self.f.cfg, root=self.f.root)
        self.assertEqual(inspection['state'], 'NOT_DISPATCHED')
        self.assertEqual(inspection['gpuResume'], proof['gpuResume'])

    def test_gpu_failed_dispatch_cannot_substitute_plan_even_with_a_matching_fingerprint(self):
        client = self.client()
        self.update_receipt(client, 'operator-run-claim.json', self.operator_proof())
        dispatch = self.dispatch(client)
        dispatch['job']['plan']['description'] = 'OFFLINE substituted design after the saved paid review'
        dispatch['fingerprint'] = fingerprint(dispatch['job'])
        self.update_receipt(client, 'operator-dispatch-claim.json', dispatch)
        self.update_receipt(client, 'claim.json', {'revision': H100_PRINT_REVISION,
                                                'fingerprint': dispatch['fingerprint']})
        with self.assertRaisesRegex(recovery.CollectionError, '^GPU_RESUME_DISPATCH_JOB_CHANGED$'):
            recovery.inspect_receipts(client, recovery.STORAGE_BUCKET, self.f.cfg, root=self.f.root)


if __name__ == '__main__':
    unittest.main()
