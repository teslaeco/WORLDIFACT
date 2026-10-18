"""Private collector integrity, bounded groups and actual encryption fixtures."""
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools/runpod_worker'))
from tools.print_ops import collect_remesh as collector
from tools.print_generation.decoder_remesh import SOURCE


class FakeClient:
    def __init__(self, files):
        self.files = files
        self.reads = []

    def get_object(self, *, Bucket, Key):
        self.reads.append(Key)
        item, raw = self.files[Key]
        return {'Body': io.BytesIO(raw), 'ContentLength': item['bytes'],
                'Metadata': {'sha256': item['sha256']}, 'ContentType': item['mime']}


class FixtureStore:
    def __init__(self, spec):
        self.spec = spec
        self.values = {collector.prefix(spec) + 'independent-cleanup.json': {'deleted': True}}
        self.files = {}
        self.client = FakeClient(self.files)
        self.bucket = 'private-fixture'

    def read(self, key, limit):
        value = self.values.get(key)
        return None if value is None else json.dumps(value).encode()

    def add_checkpoint(self, relative, raw):
        key = collector.prefix(self.spec) + relative
        item = {'key': key, 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
                'mime': collector.FILES[relative][1]}
        self.values[collector.prefix(self.spec) + 'checkpoints/' + relative + '.json'] = {
            'jobId': self.spec['jobId'], 'sourceDecoderSha256': SOURCE['decoder']['sha256'],
            'artifact': item}
        self.files[key] = (item, raw)
        return item


class PrivateCollectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        cls.private = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        cls.public = cls.private.public_key().public_bytes(serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo).decode()

    def setUp(self):
        self.spec = json.loads(collector.SPEC.read_text())
        self.store = FixtureStore(self.spec)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.out = Path(self.temp.name) / 'delivery'

    def decrypt(self, path):
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        raw = path.read_bytes()
        length = struct.unpack('>I', raw[:4])[0]
        aad = raw[4:4 + length]
        header = json.loads(aad)
        key = self.private.decrypt(bytes.fromhex(header['wrappedKey']), padding.OAEP(
            mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(),
            label=header['format'].encode()))
        data = AESGCM(key).decrypt(bytes.fromhex(header['nonce']), raw[4 + length:], aad)
        self.assertEqual(hashlib.sha256(data).hexdigest(), header['sha256'])
        self.assertEqual(len(data), header['bytes'])
        return data

    def test_partial_checkpoint_is_hashed_encrypted_and_not_marked_complete(self):
        raw = b'actual geometry checkpoint bytes'
        item = self.store.add_checkpoint('project-0/remeshed.npz', raw)
        summary = collector.collect(self.store, self.spec, self.public, self.out)
        self.assertEqual(summary['artifactCount'], 1)
        self.assertEqual(summary['completeGeometryVariants'], [])
        path = self.out / 'project-0-raw/project-0__remeshed.npz.sealed'
        self.assertEqual(self.decrypt(path), raw)
        manifest = json.loads(self.decrypt(self.out / 'review/verified-manifest.json.sealed'))
        self.assertEqual(manifest['artifacts'][0]['sha256'], item['sha256'])
        self.assertTrue(manifest['artifacts'][0]['actualBytesVerified'])
        public = json.dumps(summary) + (self.out / 'review/summary.json').read_text()
        self.assertNotIn('jobs/', public)
        self.assertNotIn(self.spec['scope'], public)
        self.assertNotIn(SOURCE['decoder']['key'], public)
        self.assertFalse(summary['printReady'])
        self.assertTrue(all(p.suffix == '.sealed' or p.name == 'summary.json'
                            for p in self.out.rglob('*') if p.is_file()))

    def test_missing_cleanup_blocks_all_binary_reads(self):
        self.store.values.clear()
        self.store.add_checkpoint('project-0/geometry.glb', b'geometry')
        with self.assertRaisesRegex(collector.CollectionError, 'GPU_CLEANUP_REQUIRED'):
            collector.collect(self.store, self.spec, self.public, self.out)
        self.assertEqual(self.store.client.reads, [])
        self.assertFalse(self.out.exists())

    def test_failed_independent_cleanup_cannot_be_hidden_by_operator_success(self):
        self.store.values[collector.prefix(self.spec) + 'independent-cleanup.json'] = {'deleted': False}
        self.store.values[collector.prefix(self.spec) + 'operator-cleanup.json'] = {'deleted': True}
        with self.assertRaisesRegex(collector.CollectionError, 'GPU_CLEANUP_REQUIRED'):
            collector.collect(self.store, self.spec, self.public, self.out)

    def test_wrong_job_source_or_artifact_key_is_rejected_before_download(self):
        relative = 'project-0/remeshed.npz'
        self.store.add_checkpoint(relative, b'geometry')
        checkpoint = self.store.values[collector.prefix(self.spec) + 'checkpoints/' + relative + '.json']
        variants = [
            {**checkpoint, 'jobId': 'wrong-job'},
            {**checkpoint, 'sourceDecoderSha256': '0' * 64},
            {**checkpoint, 'artifact': {**checkpoint['artifact'], 'key': SOURCE['decoder']['key']}},
            {**checkpoint, 'artifact': {**checkpoint['artifact'], 'bytes': True}},
            {**checkpoint, 'artifact': {**checkpoint['artifact'], 'mime': 'text/html'}},
        ]
        for value in variants:
            with self.subTest(value=value), self.assertRaises(collector.CollectionError):
                collector.checked_checkpoint(self.spec, relative, value)
        self.assertEqual(self.store.client.reads, [])

    def test_unapproved_checkpoint_name_is_never_followed(self):
        with self.assertRaisesRegex(collector.CollectionError, 'UNAPPROVED_REMESH_FILE'):
            collector.checked_checkpoint(self.spec, '../some-secret.json', {})

    def test_changed_actual_binary_bytes_never_produce_encrypted_delivery(self):
        item = self.store.add_checkpoint('project-0/remeshed.npz', b'original')
        self.store.files[item['key']] = (item, b'changed!')
        with self.assertRaisesRegex(Exception, 'ARTIFACT_BYTES_CHANGED'):
            collector.collect(self.store, self.spec, self.public, self.out)
        self.assertEqual(list((self.out / 'project-0-raw').iterdir()), [])

    def test_failure_receipt_is_encrypted_while_partial_geometry_survives(self):
        value = {'state': 'FAILED_RECONCILE_PARTIAL_OUTPUTS', 'jobId': self.spec['jobId'],
            'scope': self.spec['scope'], 'stage': 'project-03:GEOMETRY', 'failure': 'EXAMPLE_FAILURE',
            'inferenceAttempts': 0, 'printReady': False, 'productionEnabled': False}
        self.store.values[collector.prefix(self.spec) + 'failure.json'] = value
        self.store.add_checkpoint('project-0/remeshed.npz', b'partial')
        summary = collector.collect(self.store, self.spec, self.public, self.out)
        self.assertTrue(summary['failureResultPresent'])
        self.assertEqual(json.loads(self.decrypt(self.out / 'review/failure.json.sealed')), value)
        self.assertEqual(summary['artifactCount'], 1)

    def test_oversized_group_is_refused_before_binary_download(self):
        self.store.add_checkpoint('project-0/remeshed.npz', b'geometry')
        with patch.object(collector, 'MAX_GROUP_BYTES', collector.SEAL_OVERHEAD_RESERVE), \
                self.assertRaisesRegex(collector.CollectionError, 'ENCRYPTED_DELIVERY_GROUP_LIMIT'):
            collector.collect(self.store, self.spec, self.public, self.out)
        self.assertEqual(self.store.client.reads, [])

    def test_complete_geometry_requires_every_checkpoint_for_each_variant(self):
        for relative in ('project-0/remeshed.npz', 'project-0/simplified.npz',
                         'project-0/geometry.glb', 'project-0/geometry-report.json'):
            self.store.add_checkpoint(relative, b'fixture bytes')
        summary = collector.collect(self.store, self.spec, self.public, self.out)
        self.assertEqual(summary['completeGeometryVariants'], ['project-0'])
        self.assertTrue(all(data['encryptedBytes'] < 512 * collector.MIB
                            for data in summary['groups'].values()))
        self.assertEqual(summary['groups']['project-0-raw']['files'], 1)
        self.assertEqual(summary['groups']['project-0-geometry']['files'], 2)


if __name__ == '__main__':
    unittest.main()
