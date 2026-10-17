"""Actual encryption and bounded R2 capability tests; no cloud or paid calls."""
import base64
import copy
from datetime import datetime, timedelta, timezone
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('h100_print_transfer', ROOT / 'tools/runpod_h100_print/transfer.py')
transfer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(transfer)
NOW = datetime(2026, 10, 17, 18, 0, tzinfo=timezone.utc)


class HeadError(Exception):
    def __init__(self, code, status):
        self.response = {'Error': {'Code': code}, 'ResponseMetadata': {'HTTPStatusCode': status}}


class FakeClient:
    def __init__(self, existing=None, head_error=None):
        self.existing = set(existing or [])
        self.head_error = head_error
        self.heads = []
        self.signed = []

    def head_object(self, **arguments):
        self.heads.append(arguments)
        if self.head_error:
            raise self.head_error
        if arguments['Key'] in self.existing:
            return {'ContentLength': 100}
        raise HeadError('404', 404)

    def generate_presigned_url(self, operation, **arguments):
        if len(self.heads) != 3:
            raise AssertionError('Every HEAD must finish before URL preparation')
        self.signed.append((operation, arguments))
        return 'https://' + '1' * 32 + '.r2.cloudflarestorage.com/private/' + arguments['Params']['Key'] + '?X-Amz-Signature=fixture'


class H100PrintTransferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        cls.pem = cls.key.public_key().public_bytes(serialization.Encoding.PEM,
                                                    serialization.PublicFormat.SubjectPublicKeyInfo).decode()

    def manifest(self):
        return {'id': transfer.EXPERIMENT_ID, 'scope': transfer.FIXED_SCOPE,
                'jobId': transfer.FIXED_JOB_ID,
                'sourceReview': {'accepted': True},
                'expiresBefore': (NOW + timedelta(hours=1)).isoformat(),
                'publicKeyPem': self.pem,
                'images': [{'name': name, 'sha256': str(index + 1) * 64,
                            'bytes': 4096 + index, 'width': 128, 'height': 256}
                           for index, name in enumerate(transfer.IMAGE_NAMES)]}

    def decrypt(self, packet, key=None):
        key = key or self.key
        raw = lambda name: base64.b64decode(packet[name], validate=True)
        symmetric = key.decrypt(raw('key'), padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),
                                                        algorithm=hashes.SHA256(), label=transfer.AAD))
        return json.loads(AESGCM(symmetric).decrypt(raw('nonce'), raw('ciphertext'), transfer.AAD))

    def test_three_urls_are_encrypted_and_restricted_to_exact_create_only_png_objects(self):
        manifest, client = self.manifest(), FakeClient()
        packet = transfer.create_packet(client, 'private-models', manifest, NOW, clock=lambda: NOW)
        self.assertEqual(set(packet), {'version', 'key', 'nonce', 'ciphertext'})
        self.assertNotIn('X-Amz-Signature', json.dumps(packet))
        self.assertNotIn(manifest['jobId'], json.dumps(packet))
        plain = self.decrypt(packet)
        self.assertEqual((plain['id'], plain['scope'], plain['jobId']),
                         (manifest['id'], manifest['scope'], manifest['jobId']))
        self.assertEqual(plain['expiresAt'], int(NOW.timestamp()) + 900)
        self.assertEqual(len(plain['uploads']), 3)
        expected_prefix = f"jobs/{manifest['scope']}/{manifest['jobId']}/"
        for original, upload, (operation, call) in zip(manifest['images'], plain['uploads'], client.signed):
            self.assertEqual(upload['key'], expected_prefix + original['name'])
            self.assertEqual((operation, call['HttpMethod'], call['ExpiresIn']), ('put_object', 'PUT', 900))
            self.assertEqual(call['Params'], {'Bucket': 'private-models', 'Key': upload['key'],
                'ContentType': 'image/png', 'ContentLength': original['bytes'],
                'IfNoneMatch': '*', 'Metadata': {'sha256': original['sha256']}})
            self.assertEqual(upload['headers'], {'Content-Type': 'image/png',
                'Content-Length': str(original['bytes']), 'If-None-Match': '*',
                'x-amz-meta-sha256': original['sha256']})

    def test_validity_never_outlives_authorization(self):
        manifest, client = self.manifest(), FakeClient()
        manifest['expiresBefore'] = (NOW + timedelta(seconds=83)).isoformat()
        plain = self.decrypt(transfer.create_packet(client, 'private-models', manifest, NOW, clock=lambda: NOW))
        self.assertEqual(plain['expiresAt'], int(NOW.timestamp()) + 83)
        self.assertTrue(all(call['ExpiresIn'] == 83 for _, call in client.signed))

    def test_storage_check_time_consumes_the_same_absolute_deadline(self):
        manifest, client = self.manifest(), FakeClient()
        times = iter([NOW + timedelta(seconds=value) for value in (37, 38, 39)])
        plain = self.decrypt(transfer.create_packet(client, 'private-models', manifest, NOW,
                                                     clock=lambda: next(times)))
        self.assertEqual(plain['expiresAt'], int(NOW.timestamp()) + 900)
        self.assertEqual([call['ExpiresIn'] for _, call in client.signed], [863, 862, 861])

    def test_expiry_during_storage_check_or_invalid_clock_emits_no_capability(self):
        for current in (NOW + timedelta(seconds=900), NOW - timedelta(seconds=1),
                        NOW.replace(tzinfo=None), None):
            with self.subTest(current=current):
                client = FakeClient()
                with self.assertRaises(transfer.TransferError):
                    transfer.create_packet(client, 'private-models', self.manifest(), NOW,
                                           clock=lambda: current)
                self.assertEqual(len(client.heads), 3)
                self.assertEqual(client.signed, [])

    def test_expired_and_naive_expiries_refuse_before_any_storage_access(self):
        for expiry in (NOW.isoformat(), (NOW - timedelta(seconds=1)).isoformat(),
                       '2026-10-17T19:00:00', 'not-a-date'):
            with self.subTest(expiry=expiry):
                manifest, client = self.manifest(), FakeClient()
                manifest['expiresBefore'] = expiry
                with self.assertRaises(transfer.TransferError):
                    transfer.create_packet(client, 'private-models', manifest, NOW, clock=lambda: NOW)
                self.assertEqual((client.heads, client.signed), ([], []))

    def test_any_existing_object_prevents_all_url_minting(self):
        for name in transfer.IMAGE_NAMES:
            with self.subTest(name=name):
                manifest = self.manifest()
                target = f"jobs/{manifest['scope']}/{manifest['jobId']}/{name}"
                client = FakeClient(existing=[target])
                with self.assertRaisesRegex(transfer.TransferError, '^SOURCE_OBJECT_ALREADY_EXISTS$'):
                    transfer.create_packet(client, 'private-models', manifest, NOW, clock=lambda: NOW)
                self.assertEqual(client.signed, [])

    def test_permissions_timeouts_and_ambiguous_missing_responses_never_count_as_absence(self):
        for error in (HeadError('AccessDenied', 403), TimeoutError('private endpoint value'),
                      HeadError('404', 403), HeadError('UnknownError', 404)):
            with self.subTest(kind=type(error).__name__):
                client = FakeClient(head_error=error)
                with self.assertRaisesRegex(transfer.TransferError, '^STORAGE_EXISTENCE_CHECK_UNAVAILABLE$'):
                    transfer.create_packet(client, 'private-models', self.manifest(), NOW, clock=lambda: NOW)
                self.assertEqual(client.signed, [])

    def test_path_escape_duplicate_and_changed_source_shape_refuse(self):
        mutations = [
            lambda value: value.update(id='other-experiment'),
            lambda value: value.update(scope='../elsewhere'),
            lambda value: value.update(scope='f' * 64),
            lambda value: value.update(jobId='existing-customer-job'),
            lambda value: value.update(jobId='9e3ab445-24c1-48e2-b769-8cc093f87c93'),
            lambda value: value['sourceReview'].update(accepted=False),
            lambda value: value['images'][0].update(name='../reference.png'),
            lambda value: value['images'][0].update(name='mask.png'),
            lambda value: value['images'][0].update(bytes=True),
            lambda value: value['images'][0].update(bytes=transfer.MAX_SOURCE_BYTES + 1),
            lambda value: value['images'][0].update(width=1),
            lambda value: value['images'][0].update(width=5000, height=5000),
            lambda value: value['images'][1].update(height=129),
            lambda value: value['images'][0].update(sha256='not-a-hash'),
            lambda value: value['images'][0].update(url='https://external.example'),
            lambda value: value['images'].pop(),
        ]
        for index, mutate in enumerate(mutations):
            with self.subTest(index=index):
                manifest, client = self.manifest(), FakeClient()
                mutate(manifest)
                with self.assertRaises(transfer.TransferError):
                    transfer.create_packet(client, 'private-models', manifest, NOW, clock=lambda: NOW)
                self.assertEqual((client.heads, client.signed), ([], []))

    def test_weak_non_rsa_and_malformed_recipient_keys_refuse(self):
        weak = rsa.generate_private_key(public_exponent=65537, key_size=2048).public_key()
        non_rsa = ec.generate_private_key(ec.SECP256R1()).public_key()
        for pem in [weak.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode(),
                    non_rsa.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode(),
                    'not-a-key']:
            manifest, client = self.manifest(), FakeClient()
            manifest['publicKeyPem'] = pem
            with self.assertRaisesRegex(transfer.TransferError, '^INVALID_RECIPIENT_KEY$'):
                transfer.create_packet(client, 'private-models', manifest, NOW, clock=lambda: NOW)
            self.assertEqual(client.heads, [])

    def test_ciphertext_tampering_and_different_recipient_are_rejected(self):
        packet = transfer.create_packet(FakeClient(), 'private-models', self.manifest(), NOW, clock=lambda: NOW)
        modified = copy.deepcopy(packet)
        ciphertext = bytearray(base64.b64decode(modified['ciphertext']))
        ciphertext[-1] ^= 1
        modified['ciphertext'] = base64.b64encode(ciphertext).decode()
        with self.assertRaises(InvalidTag):
            self.decrypt(modified)
        another = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        with self.assertRaises(ValueError):
            self.decrypt(packet, another)

    def test_sealed_output_is_private_and_cannot_replace_an_existing_file(self):
        packet = transfer.create_packet(FakeClient(), 'private-models', self.manifest(), NOW, clock=lambda: NOW)
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / 'packet.sealed.json'
            transfer.write_packet(packet, destination)
            self.assertEqual(destination.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(destination.read_text()), packet)
            with self.assertRaises(FileExistsError):
                transfer.write_packet(packet, destination)
            self.assertEqual(json.loads(destination.read_text()), packet)

    def test_arbitrary_storage_endpoint_is_refused_before_sdk_initialization(self):
        for endpoint in ('https://storage.example', 'http://' + '1' * 32 + '.r2.cloudflarestorage.com',
                         'https://' + '1' * 32 + '.r2.cloudflarestorage.com/private',
                         'https://' + '1' * 32 + '.r2.cloudflarestorage.com.evil.example'):
            with self.subTest(endpoint=endpoint):
                with patch.dict('sys.modules', {'boto3': None}):
                    with self.assertRaisesRegex(transfer.TransferError, '^WRONG_STORAGE_DESTINATION$'):
                        transfer.configured_client({'ARTIFACT_S3_ENDPOINT': endpoint,
                            'ARTIFACT_BUCKET': transfer.STORAGE_BUCKET,
                            'ARTIFACT_ACCESS_KEY_ID': 'fixture-key', 'ARTIFACT_SECRET_ACCESS_KEY': 'fixture-secret'})

    def test_fixed_storage_account_and_bucket_are_both_required(self):
        for endpoint, bucket in [(transfer.STORAGE_ENDPOINT, 'another-bucket'),
                                 (transfer.STORAGE_ENDPOINT + '//', transfer.STORAGE_BUCKET),
                                 ('https://' + '1' * 32 + '.r2.cloudflarestorage.com', transfer.STORAGE_BUCKET)]:
            with patch.dict('sys.modules', {'boto3': None}):
                with self.assertRaisesRegex(transfer.TransferError, '^WRONG_STORAGE_DESTINATION$'):
                    transfer.configured_client({'ARTIFACT_S3_ENDPOINT': endpoint, 'ARTIFACT_BUCKET': bucket,
                        'ARTIFACT_ACCESS_KEY_ID': 'fixture-key', 'ARTIFACT_SECRET_ACCESS_KEY': 'fixture-secret'})


if __name__ == '__main__':
    unittest.main()
