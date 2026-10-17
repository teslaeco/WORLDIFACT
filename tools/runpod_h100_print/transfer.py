"""Three fixed private PNG uploads for one H100 print experiment.

The protected runner keeps its R2 credentials. Only an RSA-OAEP/AES-GCM
encrypted packet containing short-lived, create-only upload URLs leaves it.
No GPU, planner, object write, prefix listing or credential export occurs here.
"""
from __future__ import annotations

import argparse
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


MANIFEST = Path('ops/RUNPOD_H100_PRINT_20261017.json')
EXPERIMENT_ID = 'h100-print-20261017-v1'
FIXED_SCOPE = '881f163cc40c9edb9d9c690696e65e1cfec57b2f501d6f42df598e4a1f7fc3e6'
FIXED_JOB_ID = 'cd97df75-f4ad-4488-9a9d-551cd48691e5'
STORAGE_ENDPOINT = 'https://44c5391a2e203041d393e4be4e760fd1.r2.cloudflarestorage.com'
STORAGE_BUCKET = 'worldifact-artifacts'
AAD = b'WORLDIFACT-h100-print-private-reference-transfer-v1'
IMAGE_NAMES = ('original-fourview.png', 'reference.png', 'mask.png')
LIFETIME_SECONDS = 900
MAX_SOURCE_BYTES = 12 * 1024 * 1024
MAX_SOURCE_PIXELS = 16_000_000
SHA256 = re.compile(r'[a-f0-9]{64}')
UUID4 = re.compile(r'[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}')
SAFE_CODE = re.compile(r'[A-Z0-9_]{1,100}')


class TransferError(ValueError):
    """Constant refusal codes; never print raw SDK exceptions or URLs."""


def require(condition, code):
    if not condition:
        raise TransferError(code)


def _expiry(value):
    require(type(value) is str and len(value) <= 40, 'INVALID_TRANSFER_EXPIRY')
    try:
        result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        raise TransferError('INVALID_TRANSFER_EXPIRY') from None
    require(result.tzinfo is not None and result.utcoffset() is not None,
            'TRANSFER_EXPIRY_TIMEZONE_REQUIRED')
    return result.astimezone(timezone.utc)


def validate_identity(manifest):
    """The immutable source binding also permits later read-only recovery."""
    require(type(manifest) is dict and manifest.get('id') == EXPERIMENT_ID,
            'WRONG_TRANSFER_SCOPE')
    require(type(manifest.get('scope')) is str and SHA256.fullmatch(manifest['scope'])
            and type(manifest.get('jobId')) is str and UUID4.fullmatch(manifest['jobId']),
            'INVALID_FIXED_JOB_IDENTITY')
    require(manifest['scope'] == FIXED_SCOPE and manifest['jobId'] == FIXED_JOB_ID,
            'UNAPPROVED_JOB_IDENTITY')
    require(type(manifest.get('sourceReview')) is dict
            and manifest['sourceReview'].get('accepted') is True, 'SOURCE_REVIEW_REQUIRED')
    _expiry(manifest.get('expiresBefore'))
    images = manifest.get('images')
    require(type(images) is list and len(images) == len(IMAGE_NAMES),
            'EXACT_THREE_IMAGES_REQUIRED')
    by_name = {}
    for source in images:
        require(type(source) is dict
                and set(source) == {'name', 'sha256', 'bytes', 'width', 'height'},
                'INVALID_PINNED_IMAGE_FIELDS')
        name = source.get('name')
        require(type(name) is str and name in IMAGE_NAMES and name not in by_name,
                'INVALID_OR_DUPLICATE_IMAGE_NAME')
        require(type(source['sha256']) is str and SHA256.fullmatch(source['sha256'])
                and type(source['bytes']) is int and 1 <= source['bytes'] <= MAX_SOURCE_BYTES
                and type(source['width']) is int and type(source['height']) is int
                and min(source['width'], source['height']) >= 32
                and source['width'] * source['height'] <= MAX_SOURCE_PIXELS,
                'INVALID_PINNED_IMAGE_METADATA')
        by_name[name] = source
    require(set(by_name) == set(IMAGE_NAMES), 'EXACT_THREE_IMAGES_REQUIRED')
    require((by_name['reference.png']['width'], by_name['reference.png']['height'])
            == (by_name['mask.png']['width'], by_name['mask.png']['height']),
            'REFERENCE_MASK_DIMENSIONS_DIFFER')
    try:
        public_key = serialization.load_pem_public_key(manifest['publicKeyPem'].encode())
    except (KeyError, AttributeError, TypeError, ValueError):
        raise TransferError('INVALID_RECIPIENT_KEY') from None
    require(isinstance(public_key, rsa.RSAPublicKey) and public_key.key_size >= 3072,
            'INVALID_RECIPIENT_KEY')
    return public_key, [by_name[name] for name in IMAGE_NAMES]


def validate(manifest, now):
    public_key, images = validate_identity(manifest)
    require(isinstance(now, datetime) and now.tzinfo is not None
            and now.utcoffset() is not None, 'CURRENT_TIME_TIMEZONE_REQUIRED')
    lifetime = min(LIFETIME_SECONDS, int((_expiry(manifest['expiresBefore']) - now).total_seconds()))
    require(lifetime >= 1, 'TRANSFER_AUTHORIZATION_EXPIRED')
    return public_key, lifetime, images


def _require_missing(client, bucket, target):
    try:
        client.head_object(Bucket=bucket, Key=target)
    except Exception as error:
        response = getattr(error, 'response', {})
        if (type(response) is dict
                and response.get('ResponseMetadata', {}).get('HTTPStatusCode') == 404
                and response.get('Error', {}).get('Code') in ('NoSuchKey', 'NotFound', '404')):
            return
        raise TransferError('STORAGE_EXISTENCE_CHECK_UNAVAILABLE') from None
    raise TransferError('SOURCE_OBJECT_ALREADY_EXISTS')


def _seal(payload, public_key):
    plaintext = json.dumps(payload, separators=(',', ':'), ensure_ascii=False).encode()
    symmetric = AESGCM.generate_key(bit_length=256)
    nonce = os.urandom(12)
    wrapped = public_key.encrypt(symmetric, padding.OAEP(
        mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=AAD))
    encoded = lambda value: base64.b64encode(value).decode()
    return {'version': 1, 'key': encoded(wrapped), 'nonce': encoded(nonce),
            'ciphertext': encoded(AESGCM(symmetric).encrypt(nonce, plaintext, AAD))}


def create_packet(client, bucket, manifest, now, *, clock=lambda: datetime.now(timezone.utc)):
    public_key, _, images = validate(manifest, now)
    deadline = min(_expiry(manifest['expiresBefore']), now + timedelta(seconds=LIFETIME_SECONDS))
    require(type(bucket) is str and re.fullmatch(r'[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]', bucket),
            'INVALID_STORAGE_BUCKET')
    prefix = f"jobs/{manifest['scope']}/{manifest['jobId']}/"
    # Complete every HEAD before minting any capability. A partial pre-existing
    # upload, permission error or timeout stops the whole packet. The signed
    # If-None-Match header also protects against races after these checks.
    for image in images:
        _require_missing(client, bucket, prefix + image['name'])
    uploads = []
    for image in images:
        current = clock()
        require(isinstance(current, datetime) and current.tzinfo is not None
                and current.utcoffset() is not None and current >= now, 'INVALID_UPLOAD_CLOCK')
        lifetime = int((deadline - current).total_seconds())
        require(lifetime >= 1, 'TRANSFER_AUTHORIZATION_EXPIRED')
        target = prefix + image['name']
        params = {'Bucket': bucket, 'Key': target, 'ContentType': 'image/png',
                  'ContentLength': image['bytes'], 'IfNoneMatch': '*',
                  'Metadata': {'sha256': image['sha256']}}
        try:
            url = client.generate_presigned_url('put_object', Params=params,
                                               ExpiresIn=lifetime, HttpMethod='PUT')
        except Exception:
            raise TransferError('SIGNED_UPLOAD_PREPARATION_FAILED') from None
        require(type(url) is str and url.startswith('https://'), 'INVALID_SIGNED_UPLOAD_URL')
        uploads.append({**image, 'key': target, 'url': url, 'method': 'PUT',
                        'headers': {'Content-Type': 'image/png', 'Content-Length': str(image['bytes']),
                                    'If-None-Match': '*', 'x-amz-meta-sha256': image['sha256']}})
    return _seal({'id': EXPERIMENT_ID, 'scope': manifest['scope'], 'jobId': manifest['jobId'],
                  'expiresAt': int(deadline.timestamp()), 'uploads': uploads}, public_key)


def configured_client(environment):
    endpoint = environment.get('ARTIFACT_S3_ENDPOINT')
    require(type(endpoint) is str and endpoint in (STORAGE_ENDPOINT, STORAGE_ENDPOINT + '/')
            and environment.get('ARTIFACT_BUCKET') == STORAGE_BUCKET,
        'WRONG_STORAGE_DESTINATION')
    require(all(type(environment.get(name)) is str and environment[name]
                for name in ('ARTIFACT_ACCESS_KEY_ID', 'ARTIFACT_SECRET_ACCESS_KEY')),
            'STORAGE_CREDENTIALS_UNAVAILABLE')
    import boto3
    from botocore.config import Config
    return boto3.client('s3', endpoint_url=endpoint, region_name='auto',
        aws_access_key_id=environment['ARTIFACT_ACCESS_KEY_ID'],
        aws_secret_access_key=environment['ARTIFACT_SECRET_ACCESS_KEY'],
        config=Config(signature_version='s3v4', connect_timeout=10, read_timeout=20,
                      retries={'total_max_attempts': 1}, s3={'addressing_style': 'path'}))


def write_packet(packet, destination):
    # One output, encrypted throughout. Never create a plaintext URL manifest.
    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w') as stream:
        json.dump(packet, stream)
        stream.write('\n')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('validate', 'prepare_uploads'))
    args = parser.parse_args(argv)
    try:
        require(MANIFEST.is_file() and not MANIFEST.is_symlink()
                and 1 <= MANIFEST.stat().st_size <= 128 * 1024, 'INVALID_TRANSFER_MANIFEST_FILE')
        manifest = json.loads(MANIFEST.read_text())
        now = datetime.now(timezone.utc)
        public_key, lifetime, _ = validate(manifest, now)
        if args.operation == 'validate':
            identity = hashlib.sha256(public_key.public_bytes(
                serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()
            print(json.dumps({'status': 'TRANSFER_MANIFEST_VERIFIED', 'id': EXPERIMENT_ID,
                              'scope': manifest['scope'], 'jobId': manifest['jobId'],
                              'imageCount': 3, 'maximumValiditySeconds': lifetime,
                              'recipientSha256': identity}))
            return 0
        client = configured_client(os.environ)
        packet = create_packet(client, os.environ.get('ARTIFACT_BUCKET'), manifest, now)
        write_packet(packet, 'h100-print-reference-upload.sealed.json')
        print('PRIVATE_H100_UPLOAD_PACKET_READY: three fixed create-only PNG uploads; maximum 900 seconds; no GPU or Astra request.')
        return 0
    except Exception as error:
        code = str(error) if isinstance(error, TransferError) and SAFE_CODE.fullmatch(str(error)) else 'UNEXPECTED_TRANSFER_FAILURE'
        print('H100_REFERENCE_TRANSFER_FAILED:' + code, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
