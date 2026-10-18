"""Offline, credential-free H100 readback provenance and authenticated encryption tests."""
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from tools.runpod_h100_print import readback_game as r

ROOT = Path(__file__).resolve().parents[1]


class FakeBody:
    def __init__(self, data):
        self.data = data
        self.index = 0

    def read(self, size):
        output = self.data[self.index:self.index + size]
        self.index += len(output)
        return output

    def close(self):
        pass


class FakeS3:
    def __init__(self, data):
        self.data = data

    def get_object(self, **kwargs):
        assert kwargs['Bucket'] == r.BUCKET
        assert kwargs['Key'].startswith('jobs/' + r.SCOPE + '/' + r.JOB_ID + '/outputs/')
        return {'Body': FakeBody(self.data),
                'ContentLength': len(self.data),
                'Metadata': {'sha256': hashlib.sha256(self.data).hexdigest()}}


class H100ReadbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = json.loads((ROOT / 'ops/RUNPOD_H100_GAME_READBACK_20261018.json').read_text())
        cls.source = {'id': r.SOURCE_RUN, 'head_sha': r.SOURCE_COMMIT,
                      'status': 'completed', 'conclusion': 'success', 'event': 'push',
                      'run_attempt': 1, 'repository': {'full_name': 'teslaeco/WORLDIFACT'},
                      'path': '.github/workflows/h100-print-gpu-resume-once.yml@refs/heads/main'}

    def test_strict_source_and_nine_assets(self):
        self.assertEqual(len(r.check(self.spec, self.source)[2]), 9)

    def test_source_failure_refused(self):
        changed = dict(self.source, conclusion='failure')
        with self.assertRaisesRegex(ValueError, 'SOURCE_RUN_INVALID'):
            r.check(self.spec, changed)

    def test_unapproved_asset_refused(self):
        changed = json.loads(json.dumps(self.spec))
        changed['assets'][0]['file'] = 'source/reference.png'
        with self.assertRaisesRegex(ValueError, 'ASSET_NAME_INVALID'):
            r.check(changed, self.source)

    def test_bad_digest_refused(self):
        changed = json.loads(json.dumps(self.spec))
        changed['assets'][0]['sha256'] = 'x' * 64
        with self.assertRaisesRegex(ValueError, 'ASSET_LIMIT_INVALID'):
            r.check(changed, self.source)

    def test_authenticated_cipher_roundtrip_with_ephemeral_key(self):
        original = b'dummy mesh fixture' * 9000
        digest = hashlib.sha256(original).hexdigest()
        private = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        public = private.public_key()
        item = {'file': 'outputs/game.glb', 'bytes': len(original), 'sha256': digest}
        with tempfile.TemporaryDirectory() as temp:
            receipt = r.seal_one(FakeS3(original), item, public, '1' * 64, Path(temp))
            encrypted = (Path(temp) / receipt['file']).read_bytes()
            length = struct.unpack('>I', encrypted[:4])[0]
            aad = encrypted[4:4 + length]
            header = json.loads(aad)
            key = private.decrypt(bytes.fromhex(header['wrappedKey']), padding.OAEP(
                mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(),
                label=r.FORMAT.encode()))
            recovered = AESGCM(key).decrypt(bytes.fromhex(header['nonce']), encrypted[4 + length:], aad)
            self.assertEqual(recovered, original)
            self.assertEqual(receipt['sha256'], hashlib.sha256(encrypted).hexdigest())

    def test_changed_metadata_refused(self):
        original = b'fake mesh' * 15000
        private = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        item = {'file': 'outputs/game.glb', 'bytes': len(original), 'sha256': 'a' * 64}
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, 'PRIVATE_ASSET_METADATA_CHANGED'):
                r.seal_one(FakeS3(original), item, private.public_key(), '1' * 64, Path(temp))


if __name__ == '__main__':
    unittest.main()
