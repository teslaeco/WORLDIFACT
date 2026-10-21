"""Stage the owner's existing private reference, then commit after reservation.

The trusted caller must authenticate the owner before supplying the pinned
account commitment. Source archive hashes are content identities, not account
identities. Only the existing front image conditions General3D; other views are
validated source evidence, not claimed multi-view conditioning.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
import copy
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
IMAGE = ('ghcr.io/teslaeco/worldifact-runpod3d@sha256:'
         '71ef1ee205d5ca4704650a73b6a463323d20b261dd578e15170a93fc9a991299')


class PreparationRefused(ValueError):
    pass


def require(value, reason):
    if not value:
        raise PreparationRefused(reason)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def admission_intent(owner_scope, job_id):
    """Pure immutable intent: reserve before any provider or private R2 read.

    The account-ledger fingerprint identifies this admission intent. The later
    worker fingerprint separately binds the verified pixels, rate and expiry.
    Storage reservation includes operations, retrieval, temporary disk and
    account-service overhead; retention is funded for 30 days, with continuing
    storage a disclosed residual cost rather than an invented lifetime cap.
    """
    require(owner_scope == OWNER_ACCOUNT_SHA256
            and isinstance(job_id, str) and prepare_private.UUID.fullmatch(job_id),
            'AUTHENTICATED_OWNER_JOB_REQUIRED')
    return {'revision': 'general3d-owner-admission-v1', 'scope': owner_scope,
            'jobId': job_id, 'image': IMAGE,
            'sourceArchive': {'key': PREFIX + SOURCE_NAME, 'sha256': SOURCE_SHA, 'bytes': SOURCE_BYTES},
            'maskArchive': {'key': PREFIX + MASK_NAME, 'sha256': MASK_SHA, 'bytes': MASK_BYTES},
            'selectedView': 'front', 'subject': 'person', 'description': DESCRIPTION,
            'settings': {'seed': 42, 'resolution': 1536, 'textureSize': 8192, 'targetFaces': 1000000},
            'fundingMode': 'operator-funded', 'pointDebit': 0, 'pointHold': 0, 'capCents': 2000,
            'breakdown': {'planningCents': 0, 'imageCents': 0, 'gpuCents': 600,
                          'storageCents': 1400, 'transferCents': 0},
            'execution': {'maxGpuMicroUsd': 6000000, 'executionSeconds': 1800,
                          'coldStartAllowanceSeconds': 600, 'idleSeconds': 5}}


def admission_fingerprint(owner_scope, job_id):
    return digest(json.dumps(admission_intent(owner_scope, job_id), sort_keys=True,
                             separators=(',', ':')).encode('utf-8'))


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


@dataclass(frozen=True)
class StagedSource:
    job: dict
    reference_file: Path
    mask_file: Path
    receipt: dict
    source_archive_sha256: str
    mask_archive_sha256: str
    immutable_job_json: str


def require_owner_job(store, owner_scope, job_id):
    require(owner_scope == OWNER_ACCOUNT_SHA256
            and isinstance(job_id, str) and prepare_private.UUID.fullmatch(job_id),
            'AUTHENTICATED_OWNER_JOB_REQUIRED')
    require(store.bucket == 'worldifact-artifacts', 'WRONG_PRIVATE_BUCKET')


@contextmanager
def stage_existing_source(store, owner_scope, job_id, *, budget_authority, timestamp_ms=None):
    """Validate existing objects into private temporary files, without R2 writes.

    The caller accounts for storage reads; read-only does not promise that an
    external storage request is free. Files exist only inside this context.
    No claim, upload, provider request or replacement job ID is created here.
    """
    require_owner_job(store, owner_scope, job_id)
    verified_budget_authority(budget_authority, owner_scope, job_id)
    now = int(time.time() * 1000) if timestamp_ms is None else timestamp_ms
    require(type(now) is int and now > 0, 'INVALID_PREPARATION_TIME')
    source_raw = read_exact(store, PREFIX + SOURCE_NAME, SOURCE_BYTES, SOURCE_SHA)
    masks_raw = read_exact(store, PREFIX + MASK_NAME, MASK_BYTES, MASK_SHA)
    reference, mask = validated_front_images(source_raw, masks_raw)
    prefix = f'jobs/{owner_scope}/{job_id}/'
    require(all(store.read(prefix + name, 262144) is None for name in CLAIMS),
            'PROVIDER_OPERATION_RECONCILE_FIRST')
    with tempfile.TemporaryDirectory(prefix='worldifact-owner-reference-') as directory:
        reference_file, mask_file = Path(directory) / 'reference.png', Path(directory) / 'mask.png'
        for path, raw in ((reference_file, reference), (mask_file, mask)):
            with path.open('xb') as file:
                os.chmod(path, 0o600)
                file.write(raw)
        capture = CapturePreparation()
        receipt = prepare_private.prepare(capture, owner_scope, job_id, reference_file,
                                          mask_file, 'person', DESCRIPTION,
                                          timestamp_ms=now)
        yield StagedSource(copy.deepcopy(capture.job), reference_file, mask_file,
                           {**receipt, 'stage': 'PRIVATE_SOURCE_VALIDATED_LOCALLY',
                            'r2Writes': 0, 'budgetAdmissionGranted': True,
                            'admissionFingerprint': admission_fingerprint(owner_scope, job_id)},
                           SOURCE_SHA, MASK_SHA, json.dumps(capture.job, sort_keys=True))


def verified_budget_authority(authority, owner_scope, job_id, *, runtime_fingerprint=None):
    """Bind the runner's already verified authoritative reservation to this job.

    This is an internal handoff, not authentication of a user-supplied JSON.
    Only the protected runner verifies the real account-object receipt; the
    standalone CLI deliberately has no write mode or authority-file option.
    """
    expected = {'revision': 'general3d-verified-budget-v1', 'jobId': job_id,
                'scope': owner_scope, 'admissionFingerprint': admission_fingerprint(owner_scope, job_id),
                'capCents': 2000, 'gpuCents': 600, 'storageCents': 1400}
    if runtime_fingerprint is not None:
        expected['runtimeFingerprint'] = runtime_fingerprint
    require(type(authority) is dict and authority == expected
            and all(type(authority.get(key)) is int for key in ('capCents', 'gpuCents', 'storageCents')),
            'AUTHORITATIVE_BUDGET_RESERVATION_REQUIRED')


def commit_staged_source(store, staged, final_job, *, budget_authority, timestamp_ms=None):
    """Commit exactly the reserved envelope once, or reconcile a complete one.

    Only the reviewed budget may differ from the locally validated envelope.
    Existing partial/ambiguous writes and changed immutable terms are retained
    without filling in, overwriting, re-uploading or extending expiry.
    """
    require(type(staged) is StagedSource and type(final_job) is dict,
            'VALIDATED_PRIVATE_STAGE_REQUIRED')
    job = copy.deepcopy(final_job)
    original = json.loads(staged.immutable_job_json)
    require_owner_job(store, original.get('scope'), original.get('jobId'))
    require({key: value for key, value in job.items() if key != 'budget'} ==
            {key: value for key, value in original.items() if key != 'budget'}
            and staged.source_archive_sha256 == SOURCE_SHA
            and staged.mask_archive_sha256 == MASK_SHA, 'PREPARATION_SCOPE_CHANGED')
    expected_execution = admission_intent(job['scope'], job['jobId'])['execution']
    require(type(job.get('budget')) is dict and
            {key: value for key, value in job['budget'].items()
             if key not in ('rateMicroUsdPerSecond', 'expiresAt')} == expected_execution,
            'RESERVED_EXECUTION_BOUNDS_CHANGED')
    verified_budget_authority(budget_authority, job['scope'], job['jobId'],
                              runtime_fingerprint=prepare_private.fingerprint(job))
    prefix = f"jobs/{job['scope']}/{job['jobId']}/"
    images = {}
    for kind, path in (('reference', staged.reference_file), ('mask', staged.mask_file)):
        info = path.lstat()
        require(stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o600
                and info.st_nlink == 1 and 1 <= info.st_size <= 12 * 1024 * 1024,
                'PRIVATE_STAGED_IMAGE_REQUIRED')
        raw = path.read_bytes()
        require(digest(raw) == job[kind]['sha256'], 'STAGED_IMAGE_CHANGED')
        images[job[kind]['key']] = raw
    require(all(store.read(prefix + name, 262144) is None for name in CLAIMS),
            'PROVIDER_OPERATION_RECONCILE_FIRST')
    prior_images = {key: store.read(key, len(raw)) for key, raw in images.items()}
    prior_raw = store.read(prefix + 'prepared-general3d.json', 262144)
    prior_claim = store.read(prefix + PREPARATION_CLAIM, 262144)
    has_prior = prior_claim is not None or prior_raw is not None or any(raw is not None for raw in prior_images.values())
    claim = {'revision': 'general3d-owner-preparation-v2', 'scope': job['scope'],
             'jobId': job['jobId'], 'sourceArchiveSha256': SOURCE_SHA,
             'maskArchiveSha256': MASK_SHA, 'selectedView': 'front',
             'admissionFingerprint': admission_fingerprint(job['scope'], job['jobId']),
             'fingerprint': prepare_private.fingerprint(job)}
    if has_prior:
        require(prior_claim is not None and prior_raw is not None
                and all(raw is not None for raw in prior_images.values()),
                'PARTIAL_PREPARATION_RECONCILE_ONLY')
        require(json.loads(prior_raw) == job and prior_images == images
                and json.loads(prior_claim) == claim, 'IMMUTABLE_PREPARATION_CONFLICT')
    else:
        # Validate freshness only before a new write. Exact historical readback
        # is allowed after expiry but never makes an expired job dispatchable.
        prepare_private.validate_job(job, timestamp_ms)
        require(store.create_json(prefix + PREPARATION_CLAIM, claim),
                'PREPARATION_ALREADY_CLAIMED_RECONCILE_ONLY')
        saved_claim = store.read(prefix + PREPARATION_CLAIM, 262144)
        require(saved_claim is not None and json.loads(saved_claim) == claim,
                'PREPARATION_CLAIM_READBACK_UNCONFIRMED')
        verified = VerifiedPreparationStore(store, prefix, images, job)
        verified.put_file(job['reference']['key'], staged.reference_file, 'image/png')
        verified.put_file(job['mask']['key'], staged.mask_file, 'image/png')
        verified.create_json(prefix + 'prepared-general3d.json', job)
    return {**staged.receipt, 'stage': 'PRIVATE_PREPARED_SOURCE_DURABLE',
            'fingerprint': claim['fingerprint'], 'readOnlyReconciliation': has_prior,
            'r2Writes': 0 if has_prior else 4,
            'sourceArchiveSha256': SOURCE_SHA, 'maskArchiveSha256': MASK_SHA,
            'selectedView': 'front', 'maskAdmission': 'AI_VISUAL_QA_NOT_MANUFACTURING_APPROVED',
            'budgetAdmissionGranted': True}


def prepare_existing(*args, **kwargs):
    """Retired write entry point: never bypass the protected budgeted runner."""
    raise PreparationRefused('BUDGETED_STAGED_COMMIT_REQUIRED')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--owner-scope', required=True)
    parser.add_argument('--job-id', required=True)
    parser.add_argument('--owner-read-status', required=True, type=Path)
    args = parser.parse_args()
    try:
        # The protected paid runner authenticates and reserves the account
        # budget first. A local JSON or CLI flag cannot substitute for that.
        prepare_existing(args.owner_scope, args.job_id)
    except Exception as error:
        code = str(error)
        print(json.dumps({'status': 'PREPARATION_REQUIRES_READ_ONLY_RECONCILIATION',
                          'reason': code if isinstance(error, PreparationRefused) else 'PRIVATE_PREPARATION_UNCONFIRMED',
                          'r2Writes': 0, 'gpuStarted': False,
                          'automaticRetry': False, 'budgetAdmissionGranted': False}))
        raise SystemExit(2)


if __name__ == '__main__':
    main()
