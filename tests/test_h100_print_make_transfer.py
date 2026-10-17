"""Real cryptography/signing and metadata fixtures; no storage writes or paid calls."""
import base64
import copy
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from tools.runpod_h100_print import prepare as prep, transfer_make as transfer
from tools.runpod_h100_print import make_revision

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 10, 17, 22, 0, tzinfo=timezone.utc)
SIGNED_HEADERS = 'content-length;content-type;host;if-none-match;x-amz-meta-sha256'


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode()


def revision_fixture(cfg):
    names = ('make.glb', 'make.stl', 'make.3mf', 'make.blend', 'make-qa.json',
        'slicer-assessment.json', 'make-ASSESSMENT_ONLY.gcode',
        'review_front.png', 'review_three_quarter.png', 'review_back.png')
    types = {'glb': 'model/gltf-binary', 'stl': 'model/stl', '3mf': 'model/3mf',
        'blend': 'application/octet-stream', 'json': 'application/json',
        'gcode': 'text/plain', 'png': 'image/png'}
    files = [{'name': name, 'bytes': 4096+index,
        'sha256': hashlib.sha256(('offline-fixture/'+name).encode()).hexdigest(),
        'mime': types[name.rsplit('.', 1)[1]]} for index, name in enumerate(names)]
    return {'schemaVersion': 1, 'id': prep.BATCH, 'revisionId': 'make-v1',
        'origin': 'LOCAL_CPU_REPAIR', 'scope': prep.SCOPE, 'jobId': prep.JOB_ID,
        'image': cfg['image'], 'sourceManifestSha256': cfg['sourceManifestSha256'],
        'reviewManifestSha256': cfg['reviewManifestSha256'], 'printProfile': cfg['printProfile'],
        'parent': {'executionRunId': transfer.PARENT_RUN,
            'executionSourceCommit': transfer.PARENT_SOURCE,
            'resultSha256': '1'*64, 'fingerprint': '2'*64, 'gameSha256': '3'*64,
            'gameBytes': 65536, 'printQaSha256': '4'*64, 'printQaBytes': 4096,
            'makeStatus': 'REFUSED', 'makeSha256': None},
        'producer': {'tool': 'Blender', 'version': '4.3.0', 'binarySha256': '5'*64,
            'scriptSha256': '6'*64}, 'files': files,
        'manualReview': {'accepted': True, 'reviewedAt': '2026-10-17T21:25:00Z',
            'reviewedBy': 'Offline fixture, not the actual model',
            'reviewedAssetSha256': [x['sha256'] for x in files
                if x['name'].startswith('review_') or x['name'] in names[:4]],
            'completeSubjectPreserved': True},
        'printReady': False, 'visualAccepted': False, 'supplierAccepted': False,
        'slicerVerified': False, 'physicalPrintVerified': False}


class HeadError(Exception):
    def __init__(self, code, status):
        self.response = {'Error': {'Code': code}, 'ResponseMetadata': {'HTTPStatusCode': status}}


class FakeClient:
    def __init__(self, existing=None, error=None, url_change=None):
        self.existing = set(existing or [])
        self.error, self.url_change = error, url_change
        self.heads, self.signed = [], []

    def head_object(self, **arguments):
        self.heads.append(arguments)
        if self.error:
            raise self.error
        if arguments['Key'] in self.existing:
            return {'ContentLength': 1}
        raise HeadError('404', 404)

    def generate_presigned_url(self, operation, **arguments):
        if len(self.heads) != 11:
            raise AssertionError('All eleven targets must be checked before signing')
        self.signed.append((operation, arguments))
        params = arguments['Params']
        query = urlencode({'X-Amz-Signature': 'fixture',
            'X-Amz-Expires': arguments['ExpiresIn'], 'X-Amz-SignedHeaders': SIGNED_HEADERS})
        url = transfer.source_transfer.STORAGE_ENDPOINT+'/'+params['Bucket']+'/'+params['Key']+'?'+query
        return self.url_change(url) if self.url_change else url


class H100PrintMakeTransferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        cls.pem = cls.key.public_key().public_bytes(serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo).decode()

    def fixture(self, *, production_recipient=False):
        cfg = prep.config(ROOT/'ops/RUNPOD_H100_PRINT_20261017.json',
            ROOT/'ops/RUNPOD_H100_PRINT_RUN_20261017.json',
            review_path=ROOT/'ops/RUNPOD_H100_PRINT_REVIEW_20261017.json', allow_expired=True)
        if not production_recipient:
            cfg['publicKeyPem'] = self.pem
        receipt = revision_fixture(cfg)
        raw = encoded(receipt)
        key, _ = transfer.source_transfer.validate_identity(cfg)
        marker = {'schemaVersion': 1, 'id': prep.BATCH, 'enabled': True, 'revisionId': 'make-v1',
            'sourceManifestSha256': cfg['sourceManifestSha256'],
            'reviewManifestSha256': cfg['reviewManifestSha256'],
            'parentExecutionRunId': transfer.PARENT_RUN,
            'parentExecutionSourceCommit': transfer.PARENT_SOURCE,
            'makeRevisionSha256': hashlib.sha256(raw).hexdigest(), 'makeRevisionBytes': len(raw),
            'recipientSha256': transfer.recipient_sha256(key),
            'expiresBefore': (NOW+timedelta(hours=1)).isoformat()}
        return cfg, marker, receipt, raw

    def packet(self, client=None, cfg=None, marker=None, raw=None, **kwargs):
        if cfg is None:
            cfg, marker, _, raw = self.fixture()
        return transfer.create_packet(client or FakeClient(), transfer.source_transfer.STORAGE_BUCKET,
            cfg, marker, raw, NOW, github_run_id='39080000001', **kwargs)

    def decrypt(self, packet):
        blob = lambda name: base64.b64decode(packet[name], validate=True)
        key = self.key.decrypt(blob('key'), padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),
            algorithm=hashes.SHA256(), label=transfer.AAD))
        return json.loads(AESGCM(key).decrypt(blob('nonce'), blob('ciphertext'), transfer.AAD))

    def test_real_receipt_validator_and_encrypted_eleven_exact_create_only_uploads(self):
        cfg, marker, receipt, raw = self.fixture()
        self.assertEqual(make_revision.validate_revision_receipt(raw, cfg)['files'], receipt['files'])
        client = FakeClient()
        packet = self.packet(client, cfg, marker, raw, clock=lambda: NOW)
        self.assertEqual(set(packet), {'version', 'key', 'nonce', 'ciphertext'})
        self.assertNotIn('X-Amz-Signature', json.dumps(packet))
        self.assertNotIn(prep.JOB_ID, json.dumps(packet))
        plain = self.decrypt(packet)
        self.assertEqual((plain['scope'], plain['jobId'], plain['revisionId'], plain['origin']),
            (prep.SCOPE, prep.JOB_ID, 'make-v1', 'LOCAL_CPU_REPAIR'))
        self.assertEqual(plain['makeRevisionSha256'], hashlib.sha256(raw).hexdigest())
        self.assertEqual(plain['expiresAt'], int(NOW.timestamp())+900)
        self.assertEqual(len(plain['uploads']), 11)
        for upload, (operation, call) in zip(plain['uploads'], client.signed):
            self.assertEqual(upload['key'], transfer.PREFIX+upload['name'])
            self.assertEqual((operation, call['HttpMethod'], call['ExpiresIn']), ('put_object', 'PUT', 900))
            self.assertEqual(call['Params'], {'Bucket': transfer.source_transfer.STORAGE_BUCKET,
                'Key': upload['key'], 'ContentType': upload['mime'], 'ContentLength': upload['bytes'],
                'IfNoneMatch': '*', 'Metadata': {'sha256': upload['sha256']}})
            self.assertEqual(upload['headers'], {'Content-Type': upload['mime'],
                'Content-Length': str(upload['bytes']), 'If-None-Match': '*',
                'x-amz-meta-sha256': upload['sha256']})
        self.assertEqual(plain['uploads'][-1]['name'], 'make-revision.json')
        self.assertEqual(plain['uploads'][-1]['bytes'], len(raw))
        self.assertEqual({x['Key'] for x in client.heads}, {x['key'] for x in plain['uploads']})

    def test_actual_botocore_signer_binds_length_mime_metadata_and_create_only_header(self):
        client = transfer.source_transfer.configured_client({
            'ARTIFACT_S3_ENDPOINT': transfer.source_transfer.STORAGE_ENDPOINT,
            'ARTIFACT_BUCKET': transfer.source_transfer.STORAGE_BUCKET,
            'ARTIFACT_ACCESS_KEY_ID': 'offline-test-key', 'ARTIFACT_SECRET_ACCESS_KEY': 'offline-test-secret'})
        checked = FakeClient()
        client.head_object = checked.head_object
        plain = self.decrypt(self.packet(client, clock=lambda: NOW))
        self.assertEqual(len(checked.heads), 11)
        for upload in plain['uploads']:
            query = parse_qs(urlsplit(upload['url']).query)
            self.assertEqual(query['X-Amz-SignedHeaders'], [SIGNED_HEADERS])
            self.assertEqual(query['X-Amz-Expires'], ['900'])

    def test_each_existing_object_blocks_every_capability_including_existing_receipt(self):
        cfg, marker, receipt, raw = self.fixture()
        for name in [x['name'] for x in receipt['files']]+['make-revision.json']:
            with self.subTest(name=name):
                client = FakeClient(existing=[transfer.PREFIX+name])
                with self.assertRaisesRegex(transfer.TransferError, '^MAKE_OBJECT_ALREADY_EXISTS$'):
                    self.packet(client, cfg, marker, raw, clock=lambda: NOW)
                self.assertEqual(client.signed, [])

    def test_ambiguous_absence_or_permission_failure_never_mints_urls(self):
        for error in (HeadError('AccessDenied', 403), TimeoutError('sensitive internal value'),
            HeadError('404', 403), HeadError('Other', 404)):
            with self.subTest(kind=type(error).__name__):
                client = FakeClient(error=error)
                with self.assertRaisesRegex(transfer.TransferError, '^STORAGE_EXISTENCE_CHECK_UNAVAILABLE$'):
                    self.packet(client, clock=lambda: NOW)
                self.assertEqual(client.signed, [])

    def test_source_recipient_parent_and_receipt_bytes_are_bound_before_storage(self):
        changes = [lambda x: x.update(id='another-job'), lambda x: x.update(enabled=False),
            lambda x: x.update(revisionId='make-v2'), lambda x: x.update(sourceManifestSha256='a'*64),
            lambda x: x.update(reviewManifestSha256='b'*64),
            lambda x: x.update(parentExecutionRunId='39067658200'),
            lambda x: x.update(parentExecutionSourceCommit='c'*40),
            lambda x: x.update(makeRevisionSha256='d'*64), lambda x: x.update(makeRevisionBytes=True),
            lambda x: x.update(recipientSha256='e'*64), lambda x: x.update(url='https://example.invalid')]
        for index, change in enumerate(changes):
            with self.subTest(index=index):
                cfg, marker, _, raw = self.fixture()
                client = FakeClient()
                change(marker)
                with self.assertRaises((transfer.TransferError, prep.Refused)):
                    self.packet(client, cfg, marker, raw, clock=lambda: NOW)
                self.assertEqual((client.heads, client.signed), ([], []))
        cfg, marker, _, raw = self.fixture()
        with self.assertRaisesRegex(transfer.TransferError, 'REVISION_BYTES_CHANGED'):
            self.packet(FakeClient(), cfg, marker, raw+b'\n', clock=lambda: NOW)

    def test_rehashed_unsafe_receipt_names_scope_or_approval_still_refuse(self):
        changes = [lambda x: x.update(scope='f'*64), lambda x: x.update(jobId='another-job'),
            lambda x: x['files'][0].update(name='../game.glb'),
            lambda x: x['files'][0].update(name='reference.png'),
            lambda x: x['files'][0].update(bytes=True),
            lambda x: x['files'][0].update(bytes=2**31),
            lambda x: x['files'][0].update(sha256='bad'),
            lambda x: x['files'][0].update(mime='text/html'),
            lambda x: x['files'].pop(), lambda x: x['files'].append(copy.deepcopy(x['files'][0])),
            lambda x: x.update(printReady=True), lambda x: x['manualReview'].update(accepted=False),
            lambda x: x['parent'].update(makeStatus='REVIEW_REQUIRED'),
            lambda x: x['printProfile'].update(minWallMm=1.8)]
        for index, change in enumerate(changes):
            with self.subTest(index=index):
                cfg, marker, receipt, _ = self.fixture()
                receipt = copy.deepcopy(receipt)
                change(receipt)
                raw = encoded(receipt)
                marker.update(makeRevisionSha256=hashlib.sha256(raw).hexdigest(), makeRevisionBytes=len(raw))
                client = FakeClient()
                with self.assertRaises((transfer.TransferError, prep.Refused, ValueError)):
                    self.packet(client, cfg, marker, raw, clock=lambda: NOW)
                self.assertEqual((client.heads, client.signed), ([], []))

    def test_absolute_expiry_is_short_and_check_time_consumes_it(self):
        cfg, marker, _, raw = self.fixture()
        marker['expiresBefore'] = (NOW+timedelta(seconds=83)).isoformat()
        times = iter(NOW+timedelta(seconds=n) for n in range(5, 16))
        client = FakeClient()
        plain = self.decrypt(self.packet(client, cfg, marker, raw, clock=lambda: next(times)))
        self.assertEqual(plain['expiresAt'], int(NOW.timestamp())+83)
        self.assertEqual([x['ExpiresIn'] for _, x in client.signed], list(range(78, 67, -1)))

    def test_total_transfer_budget_includes_the_additional_receipt(self):
        cfg, marker, receipt, _ = self.fixture()
        for spec in receipt['files'][:4]:
            spec['bytes'] = 512*1024**2
        receipt['files'][3]['bytes'] -= sum(x['bytes'] for x in receipt['files'][4:])+1
        raw = encoded(receipt)
        marker.update(makeRevisionSha256=hashlib.sha256(raw).hexdigest(), makeRevisionBytes=len(raw))
        make_revision.validate_revision_receipt(raw, cfg)
        client = FakeClient()
        with self.assertRaisesRegex(transfer.TransferError, '^MAKE_TRANSFER_TOTAL_SIZE_LIMIT$'):
            self.packet(client, cfg, marker, raw, clock=lambda: NOW)
        self.assertEqual((client.heads, client.signed), ([], []))

    def test_expired_or_naive_authorization_refuses_before_head(self):
        for expiry in (NOW.isoformat(), (NOW-timedelta(seconds=1)).isoformat(),
            '2026-10-18T01:00:00', 'not-a-date'):
            cfg, marker, _, raw = self.fixture()
            marker['expiresBefore'] = expiry
            client = FakeClient()
            with self.assertRaises(transfer.TransferError):
                self.packet(client, cfg, marker, raw, clock=lambda: NOW)
            self.assertEqual((client.heads, client.signed), ([], []))

    def test_expiry_during_head_and_invalid_clocks_return_no_packet_or_url(self):
        for current in (NOW+timedelta(seconds=900), NOW-timedelta(seconds=1),
            NOW.replace(tzinfo=None), None):
            client = FakeClient()
            with self.assertRaises(transfer.TransferError):
                self.packet(client, clock=lambda: current)
            self.assertEqual(len(client.heads), 11)
            self.assertEqual(client.signed, [])

    def test_misbound_sdk_url_and_missing_signed_headers_refuse_before_output(self):
        changes = [lambda x: x.replace('https://', 'http://'),
            lambda x: x.replace('r2.cloudflarestorage.com', 'r2.cloudflarestorage.com.evil.invalid'),
            lambda x: x.replace('/local-make/make-v1/', '/outputs/'),
            lambda x: x.replace('900', '901'), lambda x: x.replace('if-none-match', 'unbound')]
        for change in changes:
            with self.assertRaisesRegex(transfer.TransferError, '^INVALID_SIGNED_UPLOAD_URL$'):
                self.packet(FakeClient(url_change=change), clock=lambda: NOW)

    def test_ciphertext_and_domain_separation_prevent_tampering_or_source_packet_confusion(self):
        packet = self.packet(clock=lambda: NOW)
        changed = copy.deepcopy(packet)
        blob = bytearray(base64.b64decode(changed['ciphertext']))
        blob[-1] ^= 1
        changed['ciphertext'] = base64.b64encode(blob).decode()
        with self.assertRaises(InvalidTag):
            self.decrypt(changed)
        with self.assertRaises(ValueError):
            self.key.decrypt(base64.b64decode(packet['key']), padding.OAEP(
                mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(),
                label=transfer.source_transfer.AAD))

    def test_fixed_local_metadata_binding_and_symlink_refusal(self):
        cfg, marker, _, raw = self.fixture(production_recipient=True)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'ops').mkdir()
            for name in ('RUNPOD_H100_PRINT_20261017.json', 'RUNPOD_H100_PRINT_RUN_20261017.json',
                'RUNPOD_H100_PRINT_REVIEW_20261017.json'):
                (root/'ops'/name).write_bytes((ROOT/'ops'/name).read_bytes())
            (root/transfer.MARKER).write_bytes(encoded(marker))
            (root/transfer.REVISION).write_bytes(raw)
            actual_cfg, actual_marker, actual_raw = transfer.authorization(root, NOW)
            self.assertEqual((actual_cfg['printProfile'], actual_marker, actual_raw),
                (cfg['printProfile'], marker, raw))
            (root/transfer.REVISION).unlink()
            (root/'actual.json').write_bytes(raw)
            (root/transfer.REVISION).symlink_to(root/'actual.json')
            with self.assertRaisesRegex(transfer.TransferError, '^INVALID_MAKE_TRANSFER_METADATA_FILE$'):
                transfer.authorization(root, NOW)
        for raw_json in (b'{"enabled":true,"enabled":false}', b'{"bytes":NaN}'):
            with self.assertRaises(transfer.TransferError):
                transfer.json_value(raw_json)

    def test_parent_run_requires_actual_success_and_exact_workflow_repository(self):
        parent = {'id': int(transfer.PARENT_RUN), 'head_sha': transfer.PARENT_SOURCE,
            'head_branch': 'main', 'event': 'push', 'run_attempt': 1, 'status': 'completed',
            'conclusion': 'success', 'path': '.github/workflows/h100-print-gpu-resume-once.yml',
            'repository': {'full_name': 'teslaeco/WORLDIFACT'},
            'head_repository': {'full_name': 'teslaeco/WORLDIFACT'}}
        transfer.verify_parent_run(parent)
        for field, value in {'id': 39067658200, 'head_sha': 'f'*40, 'head_branch': 'other',
            'event': 'pull_request', 'run_attempt': 2, 'status': 'in_progress',
            'conclusion': 'failure', 'path': '.github/workflows/another.yml',
            'head_repository': {'full_name': 'fork/WORLDIFACT'}}.items():
            with self.subTest(field=field):
                with self.assertRaisesRegex(transfer.TransferError, '^SUCCESSFUL_H100_PARENT_EXECUTION_REQUIRED$'):
                    transfer.verify_parent_run({**parent, field: value})

    def test_real_git_first_push_requires_new_marker_ancestry_and_immutable_checkout(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            def git(*args):
                return subprocess.check_output(['git', *args], cwd=root, text=True,
                    stderr=subprocess.DEVNULL).strip()
            git('init', '-q')
            git('config', 'user.name', 'Offline fixture')
            git('config', 'user.email', 'fixture@example.invalid')
            (root/'base.txt').write_text('offline fixture\n')
            git('add', '.')
            git('commit', '-qm', 'parent fixture')
            before = git('rev-parse', 'HEAD')
            (root/'ops').mkdir()
            (root/transfer.MARKER).write_text('{}\n')
            git('add', '.')
            git('commit', '-qm', 'new activation fixture')
            after = git('rev-parse', 'HEAD')
            event = root/'event.json'
            event.write_bytes(encoded({'before': before, 'after': after}))
            env = {'GITHUB_EVENT_NAME': 'push', 'GITHUB_REF': 'refs/heads/main',
                'GITHUB_REPOSITORY': 'teslaeco/WORLDIFACT', 'GITHUB_RUN_ATTEMPT': '1',
                'GITHUB_RUN_ID': '39080000001', 'GITHUB_SHA': after,
                'GITHUB_EVENT_PATH': str(event), 'H100_MAKE_TRANSFER_CONFIRMATION': transfer.CONFIRMATION}
            with patch.object(transfer, 'PARENT_SOURCE', before):
                self.assertEqual(transfer.new_activation_push(env, root), '39080000001')
                for field, value in {'GITHUB_EVENT_NAME': 'workflow_dispatch', 'GITHUB_RUN_ATTEMPT': '2',
                    'GITHUB_REF': 'refs/heads/other', 'GITHUB_REPOSITORY': 'fork/WORLDIFACT',
                    'H100_MAKE_TRANSFER_CONFIRMATION': ''}.items():
                    with self.subTest(field=field):
                        with self.assertRaises(transfer.TransferError):
                            transfer.new_activation_push({**env, field: value}, root)
                event.write_bytes(encoded({'before': before, 'after': before}))
                with self.assertRaisesRegex(transfer.TransferError, '^MAKE_TRANSFER_CHECKOUT_CHANGED$'):
                    transfer.new_activation_push({**env, 'GITHUB_SHA': before}, root)
                (root/transfer.MARKER).write_text('{"changed":true}\n')
                git('add', transfer.MARKER)
                git('commit', '-qm', 'attempted activation replay fixture')
                latest = git('rev-parse', 'HEAD')
                event.write_bytes(encoded({'before': after, 'after': latest}))
                with self.assertRaisesRegex(transfer.TransferError, '^MAKE_TRANSFER_ACTIVATION_ALREADY_EXISTED$'):
                    transfer.new_activation_push({**env, 'GITHUB_SHA': latest}, root)


if __name__ == '__main__':
    unittest.main()
