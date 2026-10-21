"""GET-only encrypted transport fixtures; never generation or live account proof."""
from contextlib import ExitStack
from datetime import datetime, timezone
import importlib.util
import io
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.general3d import collect_owner_result as collector

NOW = 1_792_557_000_000
ENV = {'GITHUB_REPOSITORY': 'teslaeco/WORLDIFACT', 'GITHUB_REF': 'refs/heads/main',
       'GITHUB_EVENT_NAME': 'workflow_dispatch', 'GITHUB_RUN_ATTEMPT': '1',
       'GITHUB_RUN_ID': '39500000000', 'GITHUB_SHA': 'a' * 40, 'REVIEWED_SHA': 'a' * 40,
       'GENERAL3D_RECOVERY_CONFIRMATION': collector.CONFIRMATION}


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode()


def png():
    def chunk(kind, raw):
        return struct.pack('>I', len(raw)) + kind + raw + struct.pack('>I', zlib.crc32(kind + raw))
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 16, 16, 8, 0, 0, 0, 0)) + \
        chunk(b'IDAT', zlib.compress((b'\0' + b'\x7f' * 16) * 16)) + chunk(b'IEND', b'')


def glb():
    doc = {'asset': {'version': '2.0'}, 'buffers': [{'byteLength': 4}],
           'meshes': [{'primitives': [{'attributes': {'POSITION': 0}}]}]}
    raw = encode(doc)
    raw += b' ' * (-len(raw) % 4)
    return struct.pack('<4sII', b'glTF', 2, 28 + len(raw)) + struct.pack('<II', len(raw), 0x4e4f534a) + raw + \
        struct.pack('<II', 0, 0x004e4942)


def budget_proof():
    return {'revision': 'general3d-recovery-budget-v1', 'verified': True, 'readOnly': True,
            'cleanupConfirmed': True, 'jobId': collector.JOB, 'ownerScopeSha256': collector.SCOPE,
            'admissionFingerprint': collector.admission_fingerprint(collector.SCOPE, collector.JOB),
            'reservedCents': 2000, 'readAt': datetime.fromtimestamp(NOW / 1000, timezone.utc).isoformat().replace('+00:00', 'Z'),
            'githubRunId': ENV['GITHUB_RUN_ID'], 'githubSha': ENV['GITHUB_SHA'],
            'githubRepository': ENV['GITHUB_REPOSITORY'], 'githubRef': ENV['GITHUB_REF']}


class FakeBody(io.BytesIO):
    def __init__(self, raw):
        super().__init__(raw)
        self.sizes = []
    def read(self, size=-1):
        self.sizes.append(size)
        return super().read(size)


class GetClient:
    def __init__(self, data):
        self.data, self.calls, self.bodies = data, [], []
        self.metadata = {key: collector.sha(raw) for key, raw in data.items()}
        self.truncate = None
    def get_object(self, *, Bucket, Key):
        assert Bucket == collector.BUCKET
        assert Key.startswith(collector.PREFIX)
        self.calls.append(Key)
        raw = self.data[Key]
        body = FakeBody(raw[:-1] if Key == self.truncate else raw)
        self.bodies.append(body)
        return {'Body': body, 'ContentLength': len(raw), 'Metadata': {'sha256': self.metadata[Key]}}


class Fixture(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.directory = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.stack.enter_context(patch('socket.create_connection', side_effect=AssertionError('No network allowed')))
        prefix = collector.PREFIX
        self.job = {'revision': collector.GENERIC_REVISION, 'jobId': collector.JOB, 'scope': collector.SCOPE,
            'reference': {'key': prefix + 'reference.png', 'sha256': '1' * 64},
            'mask': {'key': prefix + 'mask.png', 'sha256': '2' * 64},
            'planner': {'model': 'no-astra-image-conditioned', 'responseId': 'not-requested', 'referenceSha256': '1' * 64},
            'plan': {'subject': 'person', 'description': 'Inert original reference transport fixture',
                     'preserve': ['source silhouette'], 'unseenSurfaces': 'INFERRED_FROM_SINGLE_VIEW', 'makeStatus': 'NOT_VALIDATED'},
            'settings': {'seed': 42, 'resolution': 1536, 'textureSize': 8192, 'targetFaces': 1000000},
            'budget': {'maxGpuMicroUsd': 6000000, 'rateMicroUsdPerSecond': 1331, 'executionSeconds': 1800,
                       'coldStartAllowanceSeconds': 600, 'idleSeconds': 5, 'expiresAt': NOW + 3600000}}
        self.fingerprint = collector.fingerprint(self.job)
        blobs = {name: (glb() if mime == 'model/gltf-binary' else png() if mime == 'image/png' else
                        encode({'fixture': True}) if mime == 'application/json' else b'inert-private-buffer')
                 for name, mime in collector.BASE.items()}
        texture = png()
        self.texture_name = 'outputs/separate/textures/' + collector.sha(texture) + '.png'
        blobs[self.texture_name] = texture
        def spec(name):
            return {'key': prefix + name, 'bytes': len(blobs[name]), 'sha256': collector.sha(blobs[name]),
                    'mime': collector.BASE.get(name, 'image/png')}
        game = spec('outputs/game.glb')
        geometry = spec('outputs/separate/model.geometry.glb')
        manifest = {'revision': 'general3d-detached-v1', 'newNeuralInference': False, 'approvedByOwner': False,
            'input': {'name': 'game.glb', 'sha256': game['sha256'], 'bytes': game['bytes']},
            'geometry': {'file': 'model.geometry.glb', 'sha256': geometry['sha256'], 'bytes': geometry['bytes']},
            'external': {'gltf': 'model.textured.gltf', 'gltfSha256': spec('outputs/separate/model.textured.gltf')['sha256'],
                         'binary': 'geometry.bin', 'binarySha256': spec('outputs/separate/geometry.bin')['sha256']},
            'images': [{'path': self.texture_name.removeprefix('outputs/separate/'), 'bytes': len(texture),
                        'sha256': collector.sha(texture), 'width': 16, 'height': 16}], 'textureCount': 1}
        blobs['outputs/separate/manifest.json'] = encode(manifest)
        self.specs = {name: spec(name) for name in blobs}
        self.result = {'jobId': collector.JOB, 'revision': collector.GENERIC_REVISION,
            'fingerprint': self.fingerprint, 'state': 'REVIEW_REQUIRED', 'inferenceAttempts': 1,
            'checkpointProtocol': 'immutable-artifact-receipts-v1', 'referenceSha256': '1' * 64,
            'printReady': False, 'visualAccepted': False, 'artifacts': list(self.specs.values())}
        data = {prefix + name: raw for name, raw in blobs.items()}
        data.update({prefix + name: encode(value) for name, value in {
            'prepared-general3d.json': self.job,
            'operator-run-claim.json': {'jobId': collector.JOB, 'scope': collector.SCOPE, 'fingerprint': self.fingerprint,
                'image': collector.IMAGE, 'admissionFingerprint': collector.admission_fingerprint(collector.SCOPE, collector.JOB),
                'operatorRunId': 'worldifact-overnight-2026-10-21', 'operatorReservationCents': 2000},
            'operator-dispatch-claim.json': {'job': self.job, 'fingerprint': self.fingerprint, 'endpointId': 'inert-endpoint-123'},
            'claim.json': {'fingerprint': self.fingerprint, 'revision': collector.GENERIC_REVISION},
            'result.json': self.result,
            **{'checkpoints/' + name + '.json': {'revision': collector.GENERIC_REVISION, 'jobId': collector.JOB,
                'fingerprint': self.fingerprint, 'state': 'ARTIFACT_DURABLE', 'artifact': artifact}
               for name, artifact in self.specs.items()},
        }.items()})
        self.client = GetClient(data)
        self.store = collector.GetOnlyStore(self.client)
        self.output = self.directory / 'sealed'
        self.sealed = []

    def inert_seal(self, path, name, key, output):
        # Crypto itself is exercised by the optional real dependency test and
        # by the protected review job; this fixture tests transport only.
        raw = path.read_bytes()
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        sealed = name.replace('/', '__') + '.sealed'
        (output / sealed).write_bytes(b'INERT-SEALED-FIXTURE')
        self.sealed.append((name, raw))
        return {'name': name, 'bytes': len(raw), 'sha256': collector.sha(raw), 'sealed': sealed}

    def collect(self, **changes):
        return collector.collect(self.store, object(), self.output, budget_proof(), {**ENV, **changes}, seal=self.inert_seal)


class TransportTests(Fixture):
    def test_complete_get_only_collection_binds_result_maps_checkpoints_and_sealed_provenance(self):
        original = dict(self.client.data)
        expected = collector.sha(self.client.data[collector.PREFIX + 'result.json'])
        receipt = self.collect(EXPECTED_RESULT_SHA256=expected, EXPECTED_RUNTIME_FINGERPRINT=self.fingerprint)
        self.assertEqual(receipt['files'], len(collector.BASE) + 1)
        self.assertEqual(receipt['r2Writes'], 0)
        self.assertEqual(receipt['providerCalls'], 0)
        self.assertEqual(self.client.data, original)
        self.assertTrue(all(body.closed for body in self.client.bodies))
        self.assertTrue(all(0 < size <= collector.MAX_JSON + 1 for body in self.client.bodies for size in body.sizes))
        self.assertTrue(all(path.suffix == '.sealed' for path in self.output.iterdir()))
        provenance = json.loads(self.sealed[-1][1])
        self.assertEqual(provenance['runtimeFingerprint'], self.fingerprint)
        self.assertEqual(provenance['resultSha256'], expected)
        texture = next(file for file in provenance['files'] if file['name'] == self.texture_name)
        self.assertEqual((texture['width'], texture['height']), (16, 16))
        self.assertFalse(provenance['visualAccepted'])
        self.assertFalse(provenance['printReady'])
        self.assertEqual(provenance['geometryQa'], 'NOT_PERFORMED_BY_TRANSPORT')

    def test_wrong_result_fingerprint_or_original_job_never_downloads_artifacts(self):
        for key, value in [('fingerprint', 'b' * 64), ('jobId', '2156e61b-32f1-4d5f-a078-c7935ca26a95'),
                           ('state', 'FAILED_RECONCILE'), ('inferenceAttempts', 2)]:
            with self.subTest(key=key):
                changed = {**self.result, key: value}
                self.client.data[collector.PREFIX + 'result.json'] = encode(changed)
                with self.assertRaises(collector.CollectionRefused):
                    self.collect()
        self.assertNotIn(collector.PREFIX + 'outputs/game.glb', self.client.calls)
        self.assertFalse(self.output.exists())

    def test_expected_result_hash_refuses_a_changed_original_receipt(self):
        with self.assertRaisesRegex(collector.CollectionRefused, 'IMMUTABLE_METADATA_CHANGED'):
            self.collect(EXPECTED_RESULT_SHA256='b' * 64)
        self.assertFalse(self.output.exists())

    def test_missing_or_changed_checkpoint_stops_before_binary_download(self):
        key = collector.PREFIX + 'checkpoints/outputs/game.glb.json'
        checkpoint = json.loads(self.client.data[key])
        checkpoint['artifact']['sha256'] = 'b' * 64
        self.client.data[key] = encode(checkpoint)
        with self.assertRaisesRegex(collector.CollectionRefused, 'IMMUTABLE_CHECKPOINT_CHANGED'):
            self.collect()
        self.assertNotIn(collector.PREFIX + 'outputs/game.glb', self.client.calls)
        self.assertEqual(self.sealed, [])

    def test_missing_engine_or_texture_provenance_is_not_a_complete_collection(self):
        for name in ('raw/engine.json', 'raw/texture-evidence.json'):
            with self.subTest(name=name):
                result = {**self.result, 'artifacts': [item for item in self.result['artifacts']
                           if item['key'] != collector.PREFIX + name]}
                self.client.data[collector.PREFIX + 'result.json'] = encode(result)
                with self.assertRaisesRegex(collector.CollectionRefused, 'REQUIRED_RESULT_FILE_MISSING'):
                    self.collect()
        self.assertEqual(self.sealed, [])

    def test_oversize_total_or_artifact_is_refused_before_binary_download(self):
        with patch.object(collector, 'MAX_TOTAL', 1):
            with self.assertRaisesRegex(collector.CollectionRefused, 'COLLECTION_BYTE_LIMIT_EXCEEDED'):
                self.collect()
        with patch.object(collector, 'MAX_FILE', 1):
            with self.assertRaisesRegex(collector.CollectionRefused, 'COLLECTION_BYTE_LIMIT_EXCEEDED'):
                self.collect()
        self.assertNotIn(collector.PREFIX + 'outputs/game.glb', self.client.calls)

    def test_corrupt_or_interrupted_binary_is_not_sealed_or_automatically_retried(self):
        key = collector.PREFIX + 'outputs/game.glb'
        self.client.truncate = key
        with self.assertRaisesRegex(collector.CollectionRefused, 'ARTIFACT_BYTES_CHANGED'):
            self.collect()
        self.assertEqual(self.client.calls.count(key), 1)
        self.assertNotIn('outputs/game.glb', [name for name, _ in self.sealed])
        self.assertNotIn('provenance.json', [name for name, _ in self.sealed])
        self.assertTrue(all(body.closed for body in self.client.bodies))
        with self.assertRaisesRegex(collector.CollectionRefused, 'SEALED_OUTPUT_ALREADY_EXISTS'):
            self.collect()
        self.assertEqual(self.client.calls.count(key), 1)

    def test_private_budget_proof_rejects_foreign_context_unreserved_stale_and_symlink(self):
        path = self.directory / 'budget.json'
        def verify(value, now=NOW):
            path.write_text(json.dumps(value))
            path.chmod(0o600)
            return collector.verify_budget_file(path, ENV, now_ms=now)
        self.assertEqual(verify(budget_proof())['reservedCents'], 2000)
        for key, value in [('jobId', 'foreign'), ('ownerScopeSha256', 'b' * 64), ('admissionFingerprint', 'b' * 64),
                           ('reservedCents', 0), ('githubRunId', '39500000001'), ('cleanupConfirmed', False)]:
            with self.subTest(key=key), self.assertRaises(collector.CollectionRefused):
                verify({**budget_proof(), key: value})
        with self.assertRaisesRegex(collector.CollectionRefused, 'BUDGET_PROOF_EXPIRED'):
            verify(budget_proof(), NOW + 300001)
        verify(budget_proof())
        link = self.directory / 'symlink.json'
        link.symlink_to(path)
        with self.assertRaisesRegex(collector.CollectionRefused, 'PRIVATE_BUDGET_PROOF_REQUIRED'):
            collector.verify_budget_file(link, ENV, now_ms=NOW)
        path.chmod(0o644)
        with self.assertRaisesRegex(collector.CollectionRefused, 'PRIVATE_BUDGET_PROOF_REQUIRED'):
            collector.verify_budget_file(path, ENV, now_ms=NOW)
        self.assertEqual(self.client.calls, [])

    def test_missing_budget_proof_in_real_main_fails_before_crypto_or_storage_initialization(self):
        with patch.object(collector, 'BUDGET_RECEIPT', self.directory / 'absent.json'):
            with self.assertRaises(FileNotFoundError):
                collector.main(ENV)
        self.assertEqual(self.client.calls, [])

    def test_read_context_refuses_fork_branch_rerun_and_unreviewed_sha(self):
        collector.trusted_context(ENV)
        for key, value in [('GITHUB_REPOSITORY', 'foreign/repository'), ('GITHUB_REF', 'refs/heads/foreign'),
                           ('GITHUB_RUN_ATTEMPT', '2'), ('GITHUB_EVENT_NAME', 'push'), ('REVIEWED_SHA', 'b' * 40)]:
            with self.subTest(key=key), self.assertRaises(collector.CollectionRefused):
                collector.trusted_context({**ENV, key: value})


@unittest.skipUnless(importlib.util.find_spec('cryptography'), 'Real crypto is exercised in the dependency-installed review job')
class RealEncryptionTests(Fixture):
    def test_existing_streaming_encryption_decrypts_to_exact_new_job_provenance(self):
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding, rsa
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        from tools.owner_v3_recovery.recover_sources import seal_file
        key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        collector.collect(self.store, key.public_key(), self.output, budget_proof(), ENV, seal=seal_file)
        sealed = (self.output / 'provenance.json.sealed').read_bytes()
        length = struct.unpack('>I', sealed[:4])[0]
        aad = sealed[4:4 + length]
        header = json.loads(aad)
        self.assertEqual(header['format'], 'WORLDIFACT_PRIVATE_FILE_V1')
        aes = key.decrypt(bytes.fromhex(header['wrappedKey']), padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),
            algorithm=hashes.SHA256(), label=b'WORLDIFACT_PRIVATE_FILE_V1'))
        decryptor = Cipher(algorithms.AES(aes), modes.GCM(bytes.fromhex(header['nonce']), sealed[-16:])).decryptor()
        decryptor.authenticate_additional_data(aad)
        result = json.loads(decryptor.update(sealed[4 + length:-16]) + decryptor.finalize())
        self.assertEqual(result['jobId'], collector.JOB)
        self.assertEqual(result['scope'], collector.SCOPE)
        self.assertEqual(result['runtimeFingerprint'], self.fingerprint)
        self.assertEqual(result['resultSha256'], collector.sha(self.client.data[collector.PREFIX + 'result.json']))
        self.assertEqual(len(result['files']), len(collector.BASE) + 1)


if __name__ == '__main__':
    unittest.main()
