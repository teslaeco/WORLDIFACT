"""Read one existing owner result, verify immutable receipts, encrypt delivery.

No provider request, R2 write, new reservation or model modification is exposed.
The account bridge must prove the existing whole-run reservation before the
first storage GET. Transport integrity does not establish visual/physical QA.
"""
from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.general3d.prepare_owner_existing_r2 import OWNER_ACCOUNT_SHA256, IMAGE, admission_fingerprint
from tools.general3d.prepare_private import fingerprint, validate_job, GENERIC_REVISION

JOB = 'd36f2ef3-0dc8-4a60-bcec-8362b4cab896'
SCOPE = OWNER_ACCOUNT_SHA256
PREFIX = f'jobs/{SCOPE}/{JOB}/'
BUCKET = 'worldifact-artifacts'
ENDPOINT = 'https://44c5391a2e203041d393e4be4e760fd1.r2.cloudflarestorage.com'
CONFIRMATION = 'GENERAL3D-EXISTING-RESULT-GET-ONLY'
OUT = Path('general3d-result-sealed')
BUDGET_RECEIPT = Path('general3d-recovery-budget.json')
MAX_FILE = 256 * 1024 * 1024
MAX_TOTAL = 4 * 1024 * 1024 * 1024
MAX_JSON = 4 * 1024 * 1024
HASH = re.compile(r'[a-f0-9]{64}')
MAP = re.compile(r'outputs/separate/textures/([a-f0-9]{64})\.(png|jpg)')
BASE = {
    'raw/engine.json': 'application/json',
    'raw/texture-evidence.json': 'application/json',
    'outputs/game.glb': 'model/gltf-binary',
    'outputs/separate/model.geometry.glb': 'model/gltf-binary',
    'outputs/separate/model.textured.gltf': 'application/json',
    'outputs/separate/geometry.bin': 'application/octet-stream',
    'outputs/separate/manifest.json': 'application/json',
    'outputs/qa.json': 'application/json',
    'outputs/qa.initial.json': 'application/json',
    'outputs/scene-report.json': 'application/json',
    **{f'outputs/{style}_{view}.png': 'image/png'
       for style in ('clay', 'pbr') for view in ('front', 'side', 'back')},
}


class CollectionRefused(ValueError):
    pass


def require(condition, code):
    if not condition:
        raise CollectionRefused(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def trusted_context(env):
    require(env.get('GITHUB_REPOSITORY') == 'teslaeco/WORLDIFACT'
            and env.get('GITHUB_REF') == 'refs/heads/main'
            and env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch'
            and env.get('GITHUB_RUN_ATTEMPT') == '1'
            and env.get('GENERAL3D_RECOVERY_CONFIRMATION') == CONFIRMATION
            and re.fullmatch(r'[0-9]{4,20}', env.get('GITHUB_RUN_ID', '')) is not None
            and re.fullmatch(r'[a-f0-9]{40}', env.get('GITHUB_SHA', '')) is not None
            and env.get('GITHUB_SHA') == env.get('REVIEWED_SHA'), 'TRUSTED_REVIEWED_RECOVERY_REQUIRED')
    for key in ('EXPECTED_RESULT_SHA256', 'EXPECTED_RUNTIME_FINGERPRINT'):
        require(not env.get(key) or HASH.fullmatch(env[key]) is not None, 'INVALID_EXPECTED_RESULT_IDENTITY')


def verify_budget_file(path, env, *, now_ms=None):
    metadata = path.lstat()
    require(stat.S_ISREG(metadata.st_mode) and stat.S_IMODE(metadata.st_mode) == 0o600
            and metadata.st_nlink == 1 and 1 <= metadata.st_size <= 16384,
            'PRIVATE_BUDGET_PROOF_REQUIRED')
    value = json.loads(path.read_bytes())
    require(type(value) is dict and value.get('revision') == 'general3d-recovery-budget-v1'
            and value.get('verified') is True and value.get('readOnly') is True
            and value.get('cleanupConfirmed') is True and value.get('jobId') == JOB
            and value.get('ownerScopeSha256') == SCOPE
            and value.get('admissionFingerprint') == admission_fingerprint(SCOPE, JOB)
            and type(value.get('reservedCents')) is int and value['reservedCents'] == 2000,
            'EXISTING_AUTHORITATIVE_RESERVATION_REQUIRED')
    for name, variable in (('githubRunId', 'GITHUB_RUN_ID'), ('githubSha', 'GITHUB_SHA'),
                           ('githubRepository', 'GITHUB_REPOSITORY'), ('githubRef', 'GITHUB_REF')):
        require(value.get(name) == env.get(variable), 'BUDGET_PROOF_CONTEXT_CHANGED')
    text = value.get('readAt')
    require(isinstance(text, str) and text.endswith('Z'), 'BUDGET_PROOF_TIME_INVALID')
    at = datetime.fromisoformat(text[:-1] + '+00:00')
    now = int(time.time() * 1000) if now_ms is None else now_ms
    require(at.tzinfo == timezone.utc and 0 <= now - int(at.timestamp() * 1000) <= 300000,
            'BUDGET_PROOF_EXPIRED')
    return value


class GetOnlyStore:
    """Only bounded GET is implemented; binary responses are never buffered."""
    def __init__(self, client):
        self.client, self.requests = client, 0

    def response(self, relative):
        require(isinstance(relative, str) and not relative.startswith('/')
                and '..' not in relative.split('/') and self.requests < 100,
                'READ_SCOPE_OR_COUNT_EXCEEDED')
        self.requests += 1
        try:
            return self.client.get_object(Bucket=BUCKET, Key=PREFIX + relative)
        except Exception:
            raise CollectionRefused('PRIVATE_OBJECT_READ_UNCONFIRMED') from None

    def small(self, relative, *, limit=262144, expected_sha=None):
        response = self.response(relative)
        body = response['Body']
        try:
            length = response.get('ContentLength')
            require(type(length) is int and 0 < length <= limit, 'METADATA_SIZE_INVALID')
            raw = body.read(length + 1)
            require(type(raw) is bytes and len(raw) == length, 'METADATA_READ_INCOMPLETE')
            require(expected_sha is None or sha(raw) == expected_sha, 'IMMUTABLE_METADATA_CHANGED')
            return raw, json.loads(raw)
        finally:
            body.close()

    def download(self, relative, spec, path):
        response = self.response(relative)
        body = response['Body']
        digest, count = hashlib.sha256(), 0
        try:
            require(response.get('ContentLength') == spec['bytes'], 'ARTIFACT_LENGTH_CHANGED')
            require(response.get('Metadata', {}).get('sha256') == spec['sha256'], 'ARTIFACT_METADATA_CHANGED')
            with path.open('xb') as output:
                os.chmod(path, 0o600)
                while True:
                    chunk = body.read(min(1024 * 1024, spec['bytes'] - count + 1))
                    if not chunk:
                        break
                    count += len(chunk)
                    require(count <= spec['bytes'], 'ARTIFACT_SIZE_EXCEEDED')
                    digest.update(chunk)
                    output.write(chunk)
                output.flush()
                os.fsync(output.fileno())
            require(count == spec['bytes'] and digest.hexdigest() == spec['sha256'], 'ARTIFACT_BYTES_CHANGED')
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        finally:
            body.close()


def collect_metadata(store, *, expected_result_sha='', expected_runtime_fingerprint=''):
    evidence = {}
    def read(name, expected_sha=None):
        raw, value = store.small(name, expected_sha=expected_sha)
        evidence[name] = {'sha256': sha(raw), 'bytes': len(raw), 'value': value}
        return value
    job = read('prepared-general3d.json')
    require(type(job) is dict and job.get('scope') == SCOPE and job.get('jobId') == JOB
            and job.get('revision') == GENERIC_REVISION, 'ORIGINAL_JOB_IDENTITY_CHANGED')
    expiry = job.get('budget', {}).get('expiresAt')
    require(type(expiry) is int and expiry > 3600000, 'ORIGINAL_JOB_BUDGET_INVALID')
    validate_job(job, expiry - 3600000)  # Historical validation never extends expiry.
    runtime = fingerprint(job)
    require(not expected_runtime_fingerprint or expected_runtime_fingerprint == runtime,
            'EXPECTED_RUNTIME_FINGERPRINT_CHANGED')
    run = read('operator-run-claim.json')
    require(type(run) is dict and run.get('jobId') == JOB and run.get('scope') == SCOPE
            and run.get('fingerprint') == runtime and run.get('image') == IMAGE
            and run.get('admissionFingerprint') == admission_fingerprint(SCOPE, JOB)
            and run.get('operatorRunId') == 'worldifact-overnight-2026-10-21'
            and run.get('operatorReservationCents') == 2000, 'ORIGINAL_ADMISSION_CHANGED')
    dispatch = read('operator-dispatch-claim.json')
    require(type(dispatch) is dict and set(dispatch) == {'job', 'fingerprint', 'endpointId'}
            and dispatch['job'] == job and dispatch['fingerprint'] == runtime
            and isinstance(dispatch['endpointId'], str)
            and re.fullmatch(r'[A-Za-z0-9_-]{5,100}', dispatch['endpointId']) is not None,
            'ORIGINAL_DISPATCH_CHANGED')
    require(read('claim.json') == {'fingerprint': runtime, 'revision': GENERIC_REVISION},
            'ORIGINAL_WORKER_CLAIM_CHANGED')
    result = read('result.json', expected_result_sha or None)
    require(type(result) is dict and result.get('jobId') == JOB and result.get('revision') == GENERIC_REVISION
            and result.get('fingerprint') == runtime and result.get('state') == 'REVIEW_REQUIRED'
            and result.get('inferenceAttempts') == 1
            and result.get('checkpointProtocol') == 'immutable-artifact-receipts-v1'
            and result.get('referenceSha256') == job['reference']['sha256']
            and result.get('printReady') is False and result.get('visualAccepted') is False,
            'COMPLETE_ORIGINAL_RESULT_REQUIRED')
    artifacts = result.get('artifacts')
    require(type(artifacts) is list and 1 <= len(artifacts) <= 37, 'ARTIFACT_LIST_INVALID')
    specs = {}
    for artifact in artifacts:
        require(type(artifact) is dict and set(artifact) == {'key', 'bytes', 'sha256', 'mime'}
                and isinstance(artifact['key'], str) and artifact['key'].startswith(PREFIX)
                and type(artifact['bytes']) is int and artifact['bytes'] > 0
                and isinstance(artifact['sha256'], str) and HASH.fullmatch(artifact['sha256']) is not None,
                'ARTIFACT_RECEIPT_INVALID')
        relative = artifact['key'][len(PREFIX):]
        require(relative not in specs, 'DUPLICATE_ARTIFACT_RECEIPT')
        specs[relative] = artifact
    selected = {name: specs.get(name) for name in BASE}
    require(all(type(spec) is dict and spec['mime'] == BASE[name] for name, spec in selected.items()),
            'REQUIRED_RESULT_FILE_MISSING')
    manifest_spec = selected['outputs/separate/manifest.json']
    manifest_raw, manifest = store.small('outputs/separate/manifest.json', limit=MAX_JSON,
                                         expected_sha=manifest_spec['sha256'])
    require(len(manifest_raw) == manifest_spec['bytes'] and type(manifest) is dict
            and manifest.get('revision') == 'general3d-detached-v1'
            and manifest.get('newNeuralInference') is False and manifest.get('approvedByOwner') is False,
            'DETACHED_MANIFEST_INVALID')
    game, geometry = selected['outputs/game.glb'], selected['outputs/separate/model.geometry.glb']
    require(manifest.get('input') == {'name': 'game.glb', 'sha256': game['sha256'], 'bytes': game['bytes']}
            and type(manifest.get('geometry')) is dict and manifest['geometry'].get('file') == 'model.geometry.glb'
            and manifest['geometry'].get('sha256') == geometry['sha256'] and manifest['geometry'].get('bytes') == geometry['bytes'],
            'DETACHED_GEOMETRY_PROVENANCE_CHANGED')
    external = manifest.get('external')
    require(external == {'gltf': 'model.textured.gltf', 'gltfSha256': selected['outputs/separate/model.textured.gltf']['sha256'],
                         'binary': 'geometry.bin', 'binarySha256': selected['outputs/separate/geometry.bin']['sha256']},
            'DETACHED_RESOURCE_PROVENANCE_CHANGED')
    images = manifest.get('images')
    require(type(images) is list and 1 <= len(images) <= 16 and manifest.get('textureCount') == len(images),
            'DETACHED_TEXTURE_LIST_INVALID')
    for item in images:
        require(type(item) is dict and set(item) == {'path', 'bytes', 'sha256', 'width', 'height'}
                and isinstance(item['path'], str), 'DETACHED_TEXTURE_INVALID')
        relative = 'outputs/separate/' + item['path']
        match = MAP.fullmatch(relative)
        require(match is not None and match[1] == item['sha256'], 'TEXTURE_PATH_OR_HASH_CHANGED')
        spec = specs.get(relative)
        require(type(spec) is dict and spec['sha256'] == item['sha256'] and spec['bytes'] == item['bytes']
                and spec['mime'] == ('image/png' if match[2] == 'png' else 'image/jpeg')
                and all(type(item[k]) is int and 1 <= item[k] <= 16384 for k in ('width', 'height')),
                'TEXTURE_RECEIPT_CHANGED')
        selected[relative] = spec
    for item in images:
        require(all(other == item for other in images if other['path'] == item['path']),
                'CONFLICTING_TEXTURE_DIMENSIONS')
    require(all(0 < spec['bytes'] <= MAX_FILE for spec in selected.values())
            and sum(spec['bytes'] for spec in selected.values()) <= MAX_TOTAL, 'COLLECTION_BYTE_LIMIT_EXCEEDED')
    for name, artifact in selected.items():
        receipt = read('checkpoints/' + name + '.json')
        require(receipt == {'revision': GENERIC_REVISION, 'jobId': JOB, 'fingerprint': runtime,
                            'state': 'ARTIFACT_DURABLE', 'artifact': artifact}, 'IMMUTABLE_CHECKPOINT_CHANGED')
    return selected, manifest, evidence, runtime


def encoded_dimensions(path, mime):
    with path.open('rb') as source:
        if mime == 'image/png':
            header = source.read(24)
            require(len(header) == 24 and header[:8] == b'\x89PNG\r\n\x1a\n'
                    and header[12:16] == b'IHDR', 'INVALID_ENCODED_PNG')
            width, height = struct.unpack('>II', header[16:24])
        else:
            require(source.read(2) == b'\xff\xd8', 'INVALID_ENCODED_JPEG')
            width = height = None
            while source.tell() < path.stat().st_size:
                require(source.read(1) == b'\xff', 'INVALID_JPEG_MARKER')
                marker = source.read(1)
                while marker == b'\xff':
                    marker = source.read(1)
                require(len(marker) == 1, 'INVALID_JPEG_MARKER')
                code = marker[0]
                if code in (0xd8, 0x01) or 0xd0 <= code <= 0xd7:
                    continue
                require(code not in (0xd9, 0xda), 'JPEG_DIMENSIONS_MISSING')
                raw = source.read(2)
                require(len(raw) == 2, 'INVALID_JPEG_SEGMENT')
                length = int.from_bytes(raw, 'big')
                require(length >= 2 and source.tell() + length - 2 <= path.stat().st_size, 'INVALID_JPEG_SEGMENT')
                if code in (0xc0, 0xc1, 0xc2, 0xc3, 0xc5, 0xc6, 0xc7, 0xc9, 0xca, 0xcb, 0xcd, 0xce, 0xcf):
                    require(length >= 7, 'INVALID_JPEG_FRAME')
                    raw = source.read(5)
                    height, width = struct.unpack('>HH', raw[1:])
                    break
                source.seek(length - 2, 1)
        require(type(width) is int and type(height) is int and 1 <= width <= 16384 and 1 <= height <= 16384,
                'INVALID_IMAGE_DIMENSIONS')
        return width, height


def inspect_glb(path):
    with path.open('rb') as source:
        header = source.read(20)
        require(len(header) == 20, 'INVALID_GLB_HEADER')
        magic, version, size, json_size, kind = struct.unpack('<4sIIII', header)
        require(magic == b'glTF' and version == 2 and size == path.stat().st_size
                and kind == 0x4e4f534a and 0 < json_size <= MAX_JSON and json_size + 20 <= size,
                'INVALID_GLB_STRUCTURE')
        doc = json.loads(source.read(json_size))
    require(type(doc) is dict and doc.get('asset', {}).get('version') == '2.0' and doc.get('meshes'), 'EMPTY_GLB')
    require(all('uri' not in item for item in doc.get('buffers', []) + doc.get('images', [])), 'EXTERNAL_GLB_RESOURCE')


def collect(store, recipient, output, budget_proof, env, *, seal):
    require(not output.exists() and not output.is_symlink(), 'SEALED_OUTPUT_ALREADY_EXISTS')
    selected, manifest, evidence, runtime = collect_metadata(store,
        expected_result_sha=env.get('EXPECTED_RESULT_SHA256', ''),
        expected_runtime_fingerprint=env.get('EXPECTED_RUNTIME_FINGERPRINT', ''))
    output.mkdir(mode=0o700)
    files = []
    with tempfile.TemporaryDirectory(prefix='worldifact-result-private-') as temporary:
        private = Path(temporary)
        for index, (name, spec) in enumerate(selected.items()):
            path = private / f'file-{index}'
            store.download(name, spec, path)
            dimensions = None
            if spec['mime'] in ('image/png', 'image/jpeg'):
                dimensions = encoded_dimensions(path, spec['mime'])
                image = next((item for item in manifest['images'] if name == 'outputs/separate/' + item['path']), None)
                require(image is None or dimensions == (image['width'], image['height']), 'ENCODED_TEXTURE_DIMENSIONS_CHANGED')
            if spec['mime'] == 'model/gltf-binary':
                inspect_glb(path)
            receipt = seal(path, name, recipient, output)
            require(receipt.get('sha256') == spec['sha256'] and receipt.get('bytes') == spec['bytes'], 'SEALED_SOURCE_CHANGED')
            files.append({**receipt, 'key': spec['key'], 'mime': spec['mime'],
                          **({'width': dimensions[0], 'height': dimensions[1], 'dimensionsSource': 'encoded-image-header'} if dimensions else {})})
            path.unlink()
        provenance = {'revision': 'general3d-private-result-collection-v1', 'jobId': JOB, 'scope': SCOPE,
                      'runtimeFingerprint': runtime, 'resultSha256': evidence['result.json']['sha256'],
                      'admissionFingerprint': admission_fingerprint(SCOPE, JOB), 'image': IMAGE,
                      'budgetProof': budget_proof, 'files': files, 'sourceReceipts': evidence,
                      'detachedManifest': manifest, 'providerCalls': 0, 'r2Writes': 0,
                      'conditioning': 'SINGLE_REFERENCE_IMAGE_NOT_MULTIVIEW',
                      'transportIntegrityVerified': True, 'visualAccepted': False, 'printReady': False,
                      'geometryQa': 'NOT_PERFORMED_BY_TRANSPORT', 'newInference': False}
        path = private / 'provenance.json'
        with path.open('x') as stream:
            os.chmod(path, 0o600)
            json.dump(provenance, stream, sort_keys=True, separators=(',', ':'))
        seal(path, 'provenance.json', recipient, output)
    return {'status': 'EXISTING_RESULT_VERIFIED_AND_SEALED', 'files': len(files),
            'bytes': sum(file['bytes'] for file in files), 'providerCalls': 0, 'r2Writes': 0}


def main(env=os.environ):
    trusted_context(env)
    proof = verify_budget_file(BUDGET_RECEIPT, env)
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from tools.owner_v3_recovery.recover_sources import seal_file
    pem = base64.b64decode(env.get('RECEIPT_PUBLIC_KEY_B64', ''), validate=True)
    require(100 <= len(pem) <= 16384, 'INVALID_RECIPIENT')
    recipient = serialization.load_pem_public_key(pem)
    require(isinstance(recipient, rsa.RSAPublicKey) and recipient.key_size in (3072, 4096), 'INVALID_RECIPIENT')
    require(env.get('ARTIFACT_S3_ENDPOINT', '').rstrip('/') == ENDPOINT
            and env.get('ARTIFACT_BUCKET') == BUCKET and env.get('ARTIFACT_REGION', 'auto') == 'auto',
            'PRIVATE_STORAGE_DESTINATION_CHANGED')
    import boto3
    from botocore.config import Config
    client = boto3.client('s3', endpoint_url=ENDPOINT, region_name='auto',
        aws_access_key_id=env['ARTIFACT_ACCESS_KEY_ID'], aws_secret_access_key=env['ARTIFACT_SECRET_ACCESS_KEY'],
        config=Config(signature_version='s3v4', connect_timeout=10, read_timeout=90,
                      retries={'total_max_attempts': 1}, s3={'addressing_style': 'path'}))
    print(json.dumps(collect(GetOnlyStore(client), recipient, OUT, proof, env, seal=seal_file)))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(json.dumps({'status': 'EXISTING_RESULT_COLLECTION_UNCONFIRMED',
                          'reason': str(error) if isinstance(error, CollectionRefused) else 'PRIVATE_READBACK_FAILED',
                          'providerCalls': 0, 'r2Writes': 0, 'automaticRetry': False}))
        raise SystemExit(2) from None
