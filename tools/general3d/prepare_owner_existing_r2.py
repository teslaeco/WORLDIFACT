"""Prepare the owner's existing private Rapper reference; no inference or billing.

The trusted caller must authenticate the owner before supplying the pinned
account commitment. Source archive hashes are content identities, not account
identities. Only the existing front image conditions General3D; other views are
validated source evidence, not claimed multi-view conditioning.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import stat
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.general3d import prepare_private
from tools.native_multiview.receive_sealed_owner_sources import (
    PREFIX, SOURCE_NAME, SOURCE_SHA, SOURCE_SIZE as SOURCE_BYTES,
    MASK_NAME, MASK_SHA, MASK_SIZE as MASK_BYTES,
)

# SHA-256 of the owner account ID, already pinned by the account maintenance
# route. Neither the source content hash nor the historical operator batch scope.
OWNER_ACCOUNT_SHA256 = '55055d5f79ce5573d5fb08fb0b0ca7295fe32385ba172872dc2843b51d5d7249'
DESCRIPTION = ('Original friendly sandstone character wearing a backward black cap, '
               'dark green hoodie, black cargo trousers, green sneakers and gold accessories. '
               'Preserve the supplied front silhouette. Single-image conditioning; '
               'unseen surfaces are inferred. Digital GAME asset; manufacturing unvalidated.')
CLAIMS = ('operator-run-claim.json', 'operator-dispatch-claim.json',
          'operator-accepted.json', 'operator-completion.json', 'claim.json', 'result.json')
PREPARATION_CLAIM = 'operator-preparation-claim.json'


class PreparationRefused(ValueError):
    pass


def require(value, reason):
    if not value:
        raise PreparationRefused(reason)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def verified_owner_status(path, owner_scope, env, *, now_ms=None):
    """Accept only this protected job's freshly completed private account read."""
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o600
            and info.st_nlink == 1 and 1 <= info.st_size <= 16384,
            'PRIVATE_OWNER_READ_STATUS_REQUIRED')
    value = json.loads(path.read_bytes())
    fields = {'revision', 'verified', 'ownerScopeSha256', 'snapshotComplete', 'readAt',
              'githubRunId', 'githubRepository', 'githubRef', 'githubSha'}
    require(type(value) is dict and set(value) == fields
            and value['revision'] == 'worldifact-owner-account-read-status-v1'
            and value['verified'] is True and value['snapshotComplete'] is True
            and value['ownerScopeSha256'] == owner_scope == OWNER_ACCOUNT_SHA256
            and isinstance(value['githubRunId'], str)
            and re.fullmatch(r'[0-9]{4,20}', value['githubRunId']) is not None
            and isinstance(value['githubRef'], str) and value['githubRef'].startswith('refs/heads/')
            and isinstance(value['githubSha'], str)
            and re.fullmatch(r'[a-f0-9]{40}', value['githubSha']) is not None
            and value['githubRepository'] == env.get('GITHUB_REPOSITORY') == 'teslaeco/WORLDIFACT'
            and value['githubRunId'] == env.get('GITHUB_RUN_ID')
            and value['githubRef'] == env.get('GITHUB_REF')
            and value['githubSha'] == env.get('GITHUB_SHA')
            and env.get('GITHUB_RUN_ATTEMPT') == '1',
            'VERIFIED_OWNER_READ_IDENTITY_REQUIRED')
    require(isinstance(value['readAt'], str) and value['readAt'].endswith('Z'),
            'VERIFIED_OWNER_READ_TIME_REQUIRED')
    read_at = datetime.fromisoformat(value['readAt'].replace('Z', '+00:00'))
    require(read_at.tzinfo == timezone.utc, 'VERIFIED_OWNER_READ_TIME_REQUIRED')
    now = int(time.time() * 1000) if now_ms is None else now_ms
    age = now - int(read_at.timestamp() * 1000)
    require(-30000 <= age <= 300000, 'VERIFIED_OWNER_READ_EXPIRED')


def read_exact(store, key, size, checksum):
    raw = store.read(key, size)
    require(type(raw) is bytes and len(raw) == size and digest(raw) == checksum,
            'PRIVATE_SOURCE_OR_READBACK_MISMATCH')
    return raw


def validated_front_images(source_raw, masks_raw):
    from tools.native_multiview.source_contract import prepare_archive, prepare_mask_bundle
    source = prepare_archive(source_raw, expected_sha256=SOURCE_SHA)
    masks = prepare_mask_bundle(source, masks_raw)
    # Reuse only pixel/mask validation. The native-multiview contract's model
    # metadata is unrelated to the existing General3D engine and is not copied.
    return (next(record.pixels for record in source.views if record.view == 'front'),
            next(record.pixels for record in masks if record.view == 'front'))


class CapturePreparation:
    """Build the existing preparation contract without storage or network."""
    def __init__(self):
        self.job = None

    def read(self, key, limit):
        return None

    def put_file(self, key, path, mime):
        return {'key': key, 'bytes': path.stat().st_size,
                'sha256': digest(path.read_bytes()), 'mime': mime}

    def create_json(self, key, value):
        require(self.job is None, 'MULTIPLE_PREPARATIONS_REFUSED')
        self.job = value
        return True


class VerifiedPreparationStore:
    """Retain conditional writes and add complete byte/receipt readback."""
    def __init__(self, store, prefix, images, expected_job):
        self.store, self.prefix = store, prefix
        self.images, self.expected_job = images, expected_job

    def read(self, key, limit):
        return self.store.read(key, limit)

    def put_file(self, key, path, mime):
        require(key in self.images and mime == 'image/png'
                and path.read_bytes() == self.images[key], 'PREPARATION_SCOPE_CHANGED')
        raw = self.images[key]
        receipt = self.store.put_file(key, path, mime)
        expected = {'key': key, 'bytes': len(raw), 'sha256': digest(raw), 'mime': mime}
        require(receipt == expected, 'UPLOAD_RECEIPT_MISMATCH')
        read_exact(self.store, key, len(raw), expected['sha256'])
        return receipt

    def create_json(self, key, value):
        require(key == self.prefix + 'prepared-general3d.json'
                and value == self.expected_job, 'PREPARATION_SCOPE_CHANGED')
        require(self.store.create_json(key, value), 'PREPARATION_RECEIPT_CONFLICT')
        raw = self.store.read(key, 262144)
        require(raw is not None and json.loads(raw) == value,
                'PREPARATION_RECEIPT_READBACK_UNCONFIRMED')
        return True


def prepare_existing(store, owner_scope, job_id, *, timestamp_ms=None):
    """One fresh preparation, or exact read-only reconciliation of the same ID.

    Partial or ambiguous uploads are preserved. This function never fills in a
    partial attempt, creates a replacement ID, or overwrites an existing object.
    """
    require(owner_scope == OWNER_ACCOUNT_SHA256
            and isinstance(job_id, str) and prepare_private.UUID.fullmatch(job_id),
            'AUTHENTICATED_OWNER_JOB_REQUIRED')
    require(store.bucket == 'worldifact-artifacts', 'WRONG_PRIVATE_BUCKET')
    now = int(time.time() * 1000) if timestamp_ms is None else timestamp_ms
    require(type(now) is int and now > 0, 'INVALID_PREPARATION_TIME')
    source_raw = read_exact(store, PREFIX + SOURCE_NAME, SOURCE_BYTES, SOURCE_SHA)
    masks_raw = read_exact(store, PREFIX + MASK_NAME, MASK_BYTES, MASK_SHA)
    reference, mask = validated_front_images(source_raw, masks_raw)
    prefix = f'jobs/{owner_scope}/{job_id}/'
    require(all(store.read(prefix + name, 262144) is None for name in CLAIMS),
            'PROVIDER_OPERATION_RECONCILE_FIRST')
    images = {prefix + 'reference.png': reference, prefix + 'mask.png': mask}
    prior_images = {key: store.read(key, len(raw)) for key, raw in images.items()}
    prior_raw = store.read(prefix + 'prepared-general3d.json', 262144)
    prior_claim = store.read(prefix + PREPARATION_CLAIM, 262144)
    has_prior = prior_claim is not None or prior_raw is not None or any(raw is not None for raw in prior_images.values())
    if has_prior:
        require(prior_claim is not None and prior_raw is not None
                and all(raw is not None for raw in prior_images.values()),
                'PARTIAL_PREPARATION_RECONCILE_ONLY')
        prior = json.loads(prior_raw)
        expiry = prior.get('budget', {}).get('expiresAt') if type(prior) is dict else None
        require(type(expiry) is int and 3600000 < expiry <= now + 3600000,
                'PREPARATION_TIMESTAMP_CONFLICT')
        # Reconcile immutable historical terms, without extending their expiry.
        prepared_at = expiry - 3600000
    else:
        prepared_at = now

    with tempfile.TemporaryDirectory(prefix='worldifact-owner-reference-') as directory:
        reference_file, mask_file = Path(directory) / 'reference.png', Path(directory) / 'mask.png'
        for path, raw in ((reference_file, reference), (mask_file, mask)):
            with path.open('xb') as file:
                os.chmod(path, 0o600)
                file.write(raw)
        capture = CapturePreparation()
        receipt = prepare_private.prepare(capture, owner_scope, job_id, reference_file,
                                          mask_file, 'person', DESCRIPTION,
                                          timestamp_ms=prepared_at)
        claim = {'revision': 'general3d-owner-preparation-v1', 'scope': owner_scope,
                 'jobId': job_id, 'sourceArchiveSha256': SOURCE_SHA,
                 'maskArchiveSha256': MASK_SHA, 'selectedView': 'front',
                 'fingerprint': receipt['fingerprint']}
        if has_prior:
            require(prior == capture.job and prior_images == images
                    and json.loads(prior_claim) == claim,
                    'IMMUTABLE_PREPARATION_CONFLICT')
        else:
            require(store.create_json(prefix + PREPARATION_CLAIM, claim),
                    'PREPARATION_ALREADY_CLAIMED_RECONCILE_ONLY')
            saved_claim = store.read(prefix + PREPARATION_CLAIM, 262144)
            require(saved_claim is not None and json.loads(saved_claim) == claim,
                    'PREPARATION_CLAIM_READBACK_UNCONFIRMED')
            verified = VerifiedPreparationStore(store, prefix, images, capture.job)
            actual = prepare_private.prepare(verified, owner_scope, job_id, reference_file,
                                             mask_file, 'person', DESCRIPTION,
                                             timestamp_ms=prepared_at)
            require(actual == receipt, 'PREPARATION_RECEIPT_CHANGED')
    return {**receipt, 'readOnlyReconciliation': has_prior, 'r2Writes': 0 if has_prior else 4,
            'sourceArchiveSha256': SOURCE_SHA, 'maskArchiveSha256': MASK_SHA,
            'selectedView': 'front', 'maskAdmission': 'AI_VISUAL_QA_NOT_MANUFACTURING_APPROVED',
            'budgetAdmissionGranted': False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--owner-scope', required=True)
    parser.add_argument('--job-id', required=True)
    parser.add_argument('--owner-read-status', required=True, type=Path)
    args = parser.parse_args()
    try:
        verified_owner_status(args.owner_read_status, args.owner_scope, os.environ)
        receipt = prepare_existing(prepare_private.S3Store.from_env(), args.owner_scope, args.job_id)
        print(json.dumps(receipt, sort_keys=True))
    except Exception as error:
        code = str(error)
        print(json.dumps({'status': 'PREPARATION_REQUIRES_READ_ONLY_RECONCILIATION',
                          'reason': code if isinstance(error, PreparationRefused) else 'PRIVATE_PREPARATION_UNCONFIRMED',
                          'r2Writes': 'UNKNOWN', 'gpuStarted': False,
                          'automaticRetry': False, 'budgetAdmissionGranted': False}))
        raise SystemExit(2)


if __name__ == '__main__':
    main()
