"""Seal one finite, create-only upload packet for the local CPU MAKE revision.

Only metadata and encrypted capabilities leave the protected runner. The original
reference, worker outputs and GAME remain outside this distinct upload prefix.
This module performs HEAD checks and local signing; it never writes to storage.
"""
from __future__ import annotations

import argparse
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import parse_qs, urlsplit

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.runpod_h100_print import prepare as prep, transfer as source_transfer
from tools.runpod_h100_print.make_revision import (
    PREFIX, RECEIPT_NAME, REVISION_ID, RevisionError, validate_revision_receipt,
)

MARKER = 'ops/RUNPOD_H100_PRINT_MAKE_TRANSFER_20261017.json'
REVISION = 'ops/RUNPOD_H100_PRINT_MAKE_REVISION_20261017.json'
PARENT_RUN = '39069183817'
PARENT_SOURCE = 'ba7ea6f434fadc1cee8a3ae22c6e1c09b8ad803e'
CONFIRMATION = 'H100-LOCAL-MAKE-PRIVATE-UPLOAD-ONCE'
AAD = b'WORLDIFACT-h100-print-local-make-transfer-v1'
OUTPUT = 'h100-print-make-upload.sealed.json'
MAX_JSON = 262144
MAX_TRANSFER_BYTES = 2 * 1024**3
LIFETIME_SECONDS = 900
MARKER_FIELDS = {'schemaVersion', 'id', 'enabled', 'revisionId',
    'sourceManifestSha256', 'reviewManifestSha256', 'parentExecutionRunId',
    'parentExecutionSourceCommit', 'makeRevisionSha256', 'makeRevisionBytes',
    'recipientSha256', 'expiresBefore'}
require = source_transfer.require
TransferError = source_transfer.TransferError


def json_value(raw):
    def unique_pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, 'DUPLICATE_TRANSFER_JSON_FIELD')
            result[key] = value
        return result
    try:
        return json.loads(raw, object_pairs_hook=unique_pairs,
            parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except TransferError:
        raise
    except (ValueError, TypeError, UnicodeError):
        raise TransferError('INVALID_TRANSFER_JSON') from None


def read_file(path, limit):
    path = Path(path)
    require(path.is_file() and not path.is_symlink()
        and not any(parent.is_symlink() for parent in path.parents)
        and 1 <= path.stat().st_size <= limit, 'INVALID_MAKE_TRANSFER_METADATA_FILE')
    return path.read_bytes()


def recipient_sha256(key):
    return hashlib.sha256(key.public_bytes(serialization.Encoding.DER,
        serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()


def validate(marker, receipt_raw, cfg, now):
    prep.checked_config(cfg, allow_expired=True)
    require(type(marker) is dict and set(marker) == MARKER_FIELDS
        and type(marker.get('schemaVersion')) is int and marker['schemaVersion'] == 1
        and marker.get('id') == prep.BATCH and marker.get('enabled') is True
        and marker.get('revisionId') == REVISION_ID, 'INVALID_MAKE_TRANSFER_ACTIVATION')
    require(marker['sourceManifestSha256'] == cfg['sourceManifestSha256']
        and marker['reviewManifestSha256'] == cfg['reviewManifestSha256'],
        'MAKE_TRANSFER_SOURCE_OR_REVIEW_CHANGED')
    require(marker['parentExecutionRunId'] == PARENT_RUN
        and marker['parentExecutionSourceCommit'] == PARENT_SOURCE,
        'MAKE_TRANSFER_PARENT_EXECUTION_CHANGED')
    require(type(receipt_raw) is bytes and 1 <= len(receipt_raw) <= MAX_JSON
        and type(marker['makeRevisionBytes']) is int
        and marker['makeRevisionBytes'] == len(receipt_raw)
        and marker['makeRevisionSha256'] == hashlib.sha256(receipt_raw).hexdigest(),
        'MAKE_TRANSFER_REVISION_BYTES_CHANGED')
    receipt = validate_revision_receipt(receipt_raw, cfg)
    require(receipt['parent']['executionRunId'] == PARENT_RUN
        and receipt['parent']['executionSourceCommit'] == PARENT_SOURCE,
        'MAKE_TRANSFER_RECEIPT_PARENT_CHANGED')
    public_key, _ = source_transfer.validate_identity(cfg)
    require(marker['recipientSha256'] == recipient_sha256(public_key),
        'MAKE_TRANSFER_RECIPIENT_CHANGED')
    require(isinstance(now, datetime) and now.tzinfo is not None
        and now.utcoffset() is not None, 'CURRENT_TIME_TIMEZONE_REQUIRED')
    expiry = source_transfer._expiry(marker['expiresBefore'])
    require(int((expiry - now).total_seconds()) >= 1, 'TRANSFER_AUTHORIZATION_EXPIRED')
    return public_key, receipt, min(expiry, now + timedelta(seconds=LIFETIME_SECONDS))


def authorization(root=ROOT, now=None):
    root = Path(root)
    now = datetime.now(timezone.utc) if now is None else now
    cfg = prep.config(root/'ops/RUNPOD_H100_PRINT_20261017.json',
        root/'ops/RUNPOD_H100_PRINT_RUN_20261017.json',
        review_path=root/'ops/RUNPOD_H100_PRINT_REVIEW_20261017.json', allow_expired=True)
    marker = json_value(read_file(root/MARKER, 16384))
    receipt_raw = read_file(root/REVISION, MAX_JSON)
    validate(marker, receipt_raw, cfg, now)
    return cfg, marker, receipt_raw


def verify_parent_run(run):
    require(type(run) is dict and type(run.get('id')) is int and str(run['id']) == PARENT_RUN
        and run.get('head_sha') == PARENT_SOURCE and run.get('head_branch') == 'main'
        and run.get('event') == 'push' and type(run.get('run_attempt')) is int
        and run['run_attempt'] == 1 and run.get('status') == 'completed'
        and run.get('conclusion') == 'success'
        and run.get('path') == '.github/workflows/h100-print-gpu-resume-once.yml'
        and type(run.get('repository')) is dict
        and run['repository'].get('full_name') == 'teslaeco/WORLDIFACT'
        and type(run.get('head_repository')) is dict
        and run['head_repository'].get('full_name') == 'teslaeco/WORLDIFACT',
        'SUCCESSFUL_H100_PARENT_EXECUTION_REQUIRED')


def new_activation_push(environment, root=ROOT):
    require(environment.get('GITHUB_EVENT_NAME') == 'push'
        and environment.get('GITHUB_REF') == 'refs/heads/main'
        and environment.get('GITHUB_REPOSITORY') == 'teslaeco/WORLDIFACT'
        and environment.get('GITHUB_RUN_ATTEMPT') == '1'
        and prep.RUN_ID.fullmatch(environment.get('GITHUB_RUN_ID', '')) is not None
        and prep.COMMIT.fullmatch(environment.get('GITHUB_SHA', '')) is not None
        and environment.get('H100_MAKE_TRANSFER_CONFIRMATION') == CONFIRMATION,
        'TRUSTED_MAKE_TRANSFER_MAIN_FIRST_ATTEMPT_REQUIRED')
    event = json_value(read_file(environment.get('GITHUB_EVENT_PATH', ''), 2*1024*1024))
    require(type(event) is dict, 'MAKE_TRANSFER_PUSH_HISTORY_REQUIRED')
    before, after = event.get('before'), event.get('after')
    require(type(before) is str and prep.COMMIT.fullmatch(before) is not None
        and before != '0'*40 and after == environment['GITHUB_SHA'],
        'MAKE_TRANSFER_PUSH_HISTORY_REQUIRED')
    require(subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip() == after,
        'MAKE_TRANSFER_CHECKOUT_CHANGED')
    subprocess.run(['git', 'cat-file', '-e', before+'^{commit}'], cwd=root, check=True,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    previous = subprocess.run(['git', 'cat-file', '-e', before+':'+MARKER], cwd=root,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    require(previous.returncode != 0, 'MAKE_TRANSFER_ACTIVATION_ALREADY_EXISTED')
    changed = subprocess.check_output(['git', 'diff', '--name-status', before, after, '--', MARKER],
        cwd=root, text=True).strip()
    require(changed == 'A\t'+MARKER, 'MAKE_TRANSFER_ACTIVATION_MUST_BE_ADDED_ONCE')
    ancestor = subprocess.run(['git', 'merge-base', '--is-ancestor', PARENT_SOURCE, after],
        cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    require(ancestor.returncode == 0, 'MAKE_TRANSFER_PARENT_ANCESTRY_REQUIRED')
    return environment['GITHUB_RUN_ID']


def _require_missing(client, bucket, key):
    try:
        source_transfer._require_missing(client, bucket, key)
    except TransferError as error:
        if str(error) == 'SOURCE_OBJECT_ALREADY_EXISTS':
            raise TransferError('MAKE_OBJECT_ALREADY_EXISTS') from None
        raise


def _seal(payload, public_key):
    symmetric = AESGCM.generate_key(bit_length=256)
    nonce = os.urandom(12)
    wrapped = public_key.encrypt(symmetric, padding.OAEP(
        mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=AAD))
    encoded = lambda value: base64.b64encode(value).decode()
    plain = json.dumps(payload, separators=(',', ':'), ensure_ascii=False).encode()
    return {'version': 1, 'key': encoded(wrapped), 'nonce': encoded(nonce),
        'ciphertext': encoded(AESGCM(symmetric).encrypt(nonce, plain, AAD))}


def create_packet(client, bucket, cfg, marker, receipt_raw, now, *, github_run_id,
                  clock=lambda: datetime.now(timezone.utc)):
    public_key, receipt, deadline = validate(marker, receipt_raw, cfg, now)
    require(bucket == source_transfer.STORAGE_BUCKET, 'WRONG_STORAGE_DESTINATION')
    require(type(github_run_id) is str and prep.RUN_ID.fullmatch(github_run_id) is not None
        and github_run_id != PARENT_RUN, 'MAKE_TRANSFER_RUN_ID_REQUIRED')
    files = [*receipt['files'], {'name': RECEIPT_NAME, 'bytes': len(receipt_raw),
        'sha256': hashlib.sha256(receipt_raw).hexdigest(), 'mime': 'application/json'}]
    require(sum(spec['bytes'] for spec in files) <= MAX_TRANSFER_BYTES,
        'MAKE_TRANSFER_TOTAL_SIZE_LIMIT')
    # Every absence check finishes before any URL exists. Signed If-None-Match
    # additionally rejects a concurrent upload, including a partial prior packet.
    for spec in files:
        _require_missing(client, bucket, PREFIX + spec['name'])
    uploads = []
    for spec in files:
        current = clock()
        require(isinstance(current, datetime) and current.tzinfo is not None
            and current.utcoffset() is not None and current >= now, 'INVALID_UPLOAD_CLOCK')
        lifetime = int((deadline - current).total_seconds())
        require(1 <= lifetime <= LIFETIME_SECONDS, 'TRANSFER_AUTHORIZATION_EXPIRED')
        key = PREFIX + spec['name']
        params = {'Bucket': bucket, 'Key': key, 'ContentType': spec['mime'],
            'ContentLength': spec['bytes'], 'IfNoneMatch': '*',
            'Metadata': {'sha256': spec['sha256']}}
        try:
            url = client.generate_presigned_url('put_object', Params=params,
                ExpiresIn=lifetime, HttpMethod='PUT')
        except Exception:
            raise TransferError('SIGNED_UPLOAD_PREPARATION_FAILED') from None
        parsed = urlsplit(url) if type(url) is str else None
        query = parse_qs(parsed.query) if parsed else {}
        require(parsed is not None and parsed.scheme == 'https'
            and parsed.netloc == urlsplit(source_transfer.STORAGE_ENDPOINT).netloc
            and parsed.path == '/'+bucket+'/'+key and not parsed.fragment
            and query.get('X-Amz-Expires') == [str(lifetime)]
            and len(query.get('X-Amz-Signature', [])) == 1
            and set(query.get('X-Amz-SignedHeaders', [''])[0].split(';')) >= {
                'host', 'content-type', 'content-length', 'if-none-match', 'x-amz-meta-sha256'},
            'INVALID_SIGNED_UPLOAD_URL')
        uploads.append({**spec, 'key': key, 'url': url, 'method': 'PUT',
            'headers': {'Content-Type': spec['mime'], 'Content-Length': str(spec['bytes']),
                'If-None-Match': '*', 'x-amz-meta-sha256': spec['sha256']}})
    return _seal({'id': prep.BATCH, 'scope': prep.SCOPE, 'jobId': prep.JOB_ID,
        'revisionId': REVISION_ID, 'origin': 'LOCAL_CPU_REPAIR', 'githubRunId': github_run_id,
        'makeRevisionSha256': marker['makeRevisionSha256'],
        'makeRevisionBytes': marker['makeRevisionBytes'], 'recipientSha256': marker['recipientSha256'],
        'expiresAt': int(deadline.timestamp()), 'uploads': uploads}, public_key)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('gate', 'prepare_uploads'))
    parser.add_argument('--parent-run', required=True)
    args = parser.parse_args(argv)
    try:
        run_id = new_activation_push(os.environ)
        verify_parent_run(json_value(read_file(args.parent_run, MAX_JSON)))
        now = datetime.now(timezone.utc)
        cfg, marker, receipt_raw = authorization(now=now)
        if args.operation == 'gate':
            print(json.dumps({'status': 'LOCAL_MAKE_TRANSFER_VERIFIED', 'revisionId': REVISION_ID,
                'parentExecutionRunId': PARENT_RUN, 'makeRevisionSha256': marker['makeRevisionSha256'],
                'makeRevisionBytes': marker['makeRevisionBytes'], 'recipientSha256': marker['recipientSha256']}))
            return 0
        client = source_transfer.configured_client(os.environ)
        packet = create_packet(client, os.environ.get('ARTIFACT_BUCKET'), cfg, marker, receipt_raw,
            now, github_run_id=run_id)
        source_transfer.write_packet(packet, OUTPUT)
        print('PRIVATE_LOCAL_MAKE_UPLOAD_PACKET_READY: fixed create-only files; maximum 900 seconds.')
        return 0
    except Exception as error:
        code = str(error) if isinstance(error, (TransferError, RevisionError)) and source_transfer.SAFE_CODE.fullmatch(str(error)) else prep.safe_error(error)
        print('H100_MAKE_TRANSFER_FAILED:'+code, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
