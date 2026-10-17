"""Publish only reviewed derivatives of the fixed H100 experiment.

This program has no provider mutation, storage write, signed-URL or deployment
API. The workflow alone deploys a composed, pinned application after these
checks. R2 GETs are confined to this job's finite receipts and selected outputs.
Private source files never enter the public package or an Actions artifact.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools/runpod_worker'))
from tools.runpod_h100_print import collect, make_revision
from tools.runpod_h100_print.prepare import config, verify_image_proof, REVIEWED_PRINT_PROFILE
from tools.runpod_h100_print.resume_planner import SERVICE_TIERS, resume_config, validate_resume_receipts
from tools.runpod_h100_print.resume_gpu import gpu_resume_config, validate_gpu_resume_receipts
from tools.runpod_h100_print.transfer import (
    EXPERIMENT_ID, FIXED_SCOPE, FIXED_JOB_ID, configured_client, STORAGE_BUCKET,
)

BASE_COMMIT = '50825a0632979e6e14bd74ff1ba0204eb977226b'
OVERLAY_COMMIT = '34b0a0fe616436e8bd9e436837ba41ba5fd73767'
ORIGIN = 'https://worldifact.xodobrox.workers.dev'
PUBLIC_PATH = 'public/h100-print-experiment'
MARKER = 'ops/RUNPOD_H100_PRINT_PUBLISH_20261017.json'
SOURCE = 'ops/RUNPOD_H100_PRINT_20261017.json'
REVIEW = 'ops/RUNPOD_H100_PRINT_REVIEW_20261017.json'
RUN = 'ops/RUNPOD_H100_PRINT_RUN_20261017.json'
RESUME = 'ops/RUNPOD_H100_PRINT_PLANNER_RESUME_20261017.json'
GPU_RESUME = 'ops/RUNPOD_H100_PRINT_GPU_RESUME_20261017.json'
PRIOR_EXECUTION_RUN = '39063719869'
PRIOR_EXECUTION_SOURCE = '6a1d2b48aae6318c40a8c8f2946641e3f38b8119'
PRIOR_DISPATCH_SHA256 = 'efef49b24541bf65ff64f5a4a526b50f18e6746797af3f422ace2b3704199fb4'
PRIOR_RESPONSE_SHA256 = '311aef1829fc5edfd5812a188198b7a175be2e24282b7944841f246daf9a0bb2'
PRIOR_ASTRA_MICRO_USD = 535680
PRIOR_GPU_EXECUTION_RUN = '39067658200'
PRIOR_GPU_EXECUTION_SOURCE = '4f2f9781994b319a3284f40695001a546fad381f'
MAX_COMBINED_ASTRA_MICRO_USD = 5000000
PLANNER_RECEIPTS = ('astra-dispatch-claim.json', 'astra-response.json',
                    'astra-repair-dispatch-claim.json', 'astra-repair-response.json',
                    'astra-review-receipt.json')
GPU_RESUME_RECEIPTS = (*PLANNER_RECEIPTS, 'prepared-job.json')
GPU_RESUME_FIELDS = (
    'activationSha256', 'sourceManifestSha256', 'reviewManifestSha256', 'image', 'imageReceiptSha256',
    'plannerResumeActivationSha256', 'priorExecutionRunId', 'priorExecutionSourceCommit',
    'priorRepairDispatchClaimSha256', 'priorRepairResponseSha256', 'priorAstraReviewSha256',
    'priorPreparedJobSha256', 'gpuPool', 'plannerResponseId', 'astraCallsAdded',
)
PLANNER_RESUME_FIELDS = (
    'activationSha256', 'priorExecutionRunId', 'priorExecutionSourceCommit',
    'priorDispatchClaimSha256', 'priorResponseSha256', 'priorResponseId', 'priorConservativeMicroUsd',
    'repairDispatchClaimSha256', 'repairResponseSha256', 'repairResponseId', 'repairStatus',
    'repairPromptSha256', 'repairConservativeMicroUsd', 'combinedConservativeMicroUsd',
    'combinedModeledMaximumMicroUsd', 'attempts', 'astraSpeedPolicy',
    'requestedServiceTier', 'observedServiceTier', 'ultrafastObserved',
)
MIB = 1024 * 1024
PART_BYTES = 20 * MIB  # Below the host's 25 MiB individual static-asset limit.
MAX_MODEL = 512 * MIB
MAX_RENDER = 16 * MIB
MAX_PACKAGE = 2 * 1024**3
SHA = re.compile(r'[a-f0-9]{64}')
COMMIT = re.compile(r'[a-f0-9]{40}')
RUN_ID = re.compile(r'[1-9][0-9]{0,24}')
IMAGE = re.compile(r'ghcr.io/teslaeco/worldifact-runpod3d@sha256:[a-f0-9]{64}')
VIEWS = ('three_quarter', 'front', 'side', 'back')
VIEWER_FILES = ('index.html', 'experiment-viewer.js', 'experiment-viewer.css')
GALLERY_FILE = 'src/pages/OwnerModelsPage.tsx'
GALLERY_ADDITION = '<a href="/h100-print-experiment/">H100 robot print experiment ↗</a>'.encode()
GALLERY_PRIOR_BLOB = 'ed38b62dba0dfc27693010d55af6bf4d8bb4867f'
VENDOR_FILES = (
    'apps/iss/vendor/build/three.module.js', 'apps/iss/vendor/build/three.core.js',
    'apps/iss/vendor/examples/jsm/loaders/GLTFLoader.js',
    'apps/iss/vendor/examples/jsm/utils/BufferGeometryUtils.js',
    'apps/iss/vendor/examples/jsm/environments/RoomEnvironment.js', 'apps/iss/vendor/LICENSE',
)
RENDER_NAMES = frozenset(f'outputs/{kind}_{view}.png' for kind in ('pbr', 'clay') for view in VIEWS)
PUBLIC_BASE = frozenset({'outputs/game.glb'}) | RENDER_NAMES
PUBLIC_MAKE = frozenset(f'outputs/make.{extension}' for extension in ('glb', 'stl', '3mf', 'blend'))
EVIDENCE_NAMES = frozenset({'outputs/qa.json', 'outputs/print-qa.json', 'outputs/scene-report.json'})
OVERLAY_FILES = (
    'models/index.html', 'src/owner-models.tsx', 'src/lib/ownerShowcase.ts',
    'src/pages/OwnerModelsPage.tsx', 'src/pages/OwnerModelsPage.css',
    'src/components/PublicModelGallery.tsx', 'src/components/OracleModelPreview.tsx', 'vite.config.ts',
    'scripts/verify-owner-showcase.mjs', 'tests/owner-showcase.test.ts',
    'docs/OWNER_MODEL_RENDER_PROVENANCE_20261017.json', 'tests/owner-unused-points.test.ts',
    'tests/helpers/nativeChromiumRun.mjs', 'tests/studio-native-fetch-browser.test.mjs',
    'public/owner-models/ecomech-v4-b8532d8c.glb',
    'public/owner-models/halloween-music-room-d9f01fa8.glb',
    *(f'public/owner-model-renders/{model}-{view}.jpg'
      for model in ('ecomech-v4', 'halloween-music-room')
      for view in ('three_quarter', 'front', 'side', 'back')),
)
FIXED_NOTES = (
    '8192 × 8192 is the decoded embedded texture size. It does not establish 8K source detail or 8K geometry.',
    'GAME preserves the textured visual model. MAKE is a separate structural candidate and may be refused.',
    'Pilot requirements: 2.5 mm walls, 1.6 mm features, 0.5 mm clearance. No slicer, physical print, exhaustive thickness test or B2B supplier acceptance is claimed.',
)


class PublicationError(ValueError):
    """Only constant, URL-free refusal codes may be logged."""


def require(condition, code):
    if not condition:
        raise PublicationError(code)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def file_digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for data in iter(lambda: stream.read(MIB), b''):
            result.update(data)
    return result.hexdigest()


def regular(path):
    path = Path(path)
    require(path.is_file() and not path.is_symlink(), 'REGULAR_REVIEWED_FILE_REQUIRED')
    require(not any(parent.is_symlink() for parent in path.parents), 'SYMLINK_PATH_REJECTED')
    return path


def json_file(path, maximum=262144):
    path = regular(path)
    require(1 <= path.stat().st_size <= maximum, 'JSON_SIZE_LIMIT')
    try:
        value = json.loads(path.read_bytes(), parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except Exception:
        raise PublicationError('JSON_INVALID') from None
    require(type(value) is dict, 'JSON_OBJECT_REQUIRED')
    return value


def write_json(path, value, *, mode=0o600):
    raw = (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n').encode()
    with Path(path).open('xb') as stream:
        os.fchmod(stream.fileno(), mode)
        stream.write(raw)


def keys(value, expected, code):
    require(type(value) is dict and set(value) == set(expected), code)


def text_value(value, maximum):
    require(type(value) is str and 0 < len(value.strip()) <= maximum
            and all(ord(c) >= 32 or c in '\t\n\r' for c in value), 'PUBLIC_TEXT_INVALID')
    return value


def timestamp(value):
    try:
        require(type(value) is str and len(value) <= 40, 'REVIEW_TIME_INVALID')
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        require(parsed.tzinfo is not None and parsed.utcoffset() is not None, 'REVIEW_TIME_INVALID')
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError):
        raise PublicationError('REVIEW_TIME_INVALID') from None


def specs(values, allowed, *, exact=True):
    require(type(values) is list and 1 <= len(values) <= len(allowed), 'FILE_LIST_INVALID')
    result = {}
    for item in values:
        keys(item, ('name', 'bytes', 'sha256'), 'FILE_FIELDS_INVALID')
        name = item['name']
        require(type(name) is str and name in allowed and name not in result, 'PRIVATE_OR_DUPLICATE_FILE_REJECTED')
        maximum = MAX_RENDER if name in RENDER_NAMES else (262144 if name.endswith('.json') else MAX_MODEL)
        require(type(item['bytes']) is int and 1 <= item['bytes'] <= maximum
                and type(item['sha256']) is str and SHA.fullmatch(item['sha256']), 'FILE_METADATA_INVALID')
        result[name] = dict(item)
    require(not exact or set(result) == set(allowed), 'REQUIRED_FILE_SET_INCOMPLETE')
    require(sum(item['bytes'] for item in result.values()) <= MAX_PACKAGE, 'PACKAGE_SIZE_LIMIT')
    return result


def validate_marker(marker, source_raw, run_raw, viewer_root, *, now=None):
    require(type(marker) is dict and type(marker.get('schemaVersion')) is int
            and marker['schemaVersion'] in (1, 2), 'PUBLICATION_SCHEMA_INVALID')
    extra_fields = ('makeRevision',) if marker['schemaVersion'] == 2 else ()
    keys(marker, ('schemaVersion', 'id', 'enabled', 'scope', 'jobId', 'reviewedCodeCommit',
        'sourceManifestSha256', 'reviewManifestSha256', 'runActivationSha256', 'image', 'imageSourceCommit', 'imageBuildRunId',
        'imageReceiptSha256', 'executionRunId', 'executionSourceCommit', 'resultSha256', 'evidenceFiles',
        'assets', 'viewerFiles', 'galleryEntry', 'publicationReview', 'display', 'qa', 'plannerResume', 'gpuResume',
        *extra_fields),
        'PUBLICATION_MARKER_FIELDS_INVALID')
    require(marker['enabled'] is True and marker['id'] == EXPERIMENT_ID
            and marker['scope'] == FIXED_SCOPE and marker['jobId'] == FIXED_JOB_ID, 'PUBLICATION_IDENTITY_CHANGED')
    for key in ('reviewedCodeCommit', 'imageSourceCommit', 'executionSourceCommit'):
        require(type(marker[key]) is str and COMMIT.fullmatch(marker[key]), 'PUBLICATION_COMMIT_INVALID')
    for key in ('imageBuildRunId', 'executionRunId'):
        require(type(marker[key]) is str and RUN_ID.fullmatch(marker[key]), 'PUBLICATION_RUN_ID_INVALID')
    for key in ('sourceManifestSha256', 'reviewManifestSha256', 'runActivationSha256', 'imageReceiptSha256', 'resultSha256'):
        require(type(marker[key]) is str and SHA.fullmatch(marker[key]), 'PUBLICATION_HASH_INVALID')
    require(marker['sourceManifestSha256'] == digest(source_raw)
            and marker['runActivationSha256'] == digest(run_raw), 'PUBLICATION_SOURCE_OR_RUN_CHANGED')
    review_path = regular(Path(viewer_root) / REVIEW)
    require(1 <= review_path.stat().st_size <= 65536
            and file_digest(review_path) == marker['reviewManifestSha256'], 'PUBLICATION_SOURCE_REVIEW_CHANGED')
    activation = collect.parse_json(run_raw)
    require(type(marker['image']) is str and IMAGE.fullmatch(marker['image'])
            and all(marker[key] == activation.get(key) for key in
                ('id', 'sourceManifestSha256', 'reviewManifestSha256', 'image', 'imageSourceCommit', 'imageBuildRunId'))
            and activation.get('enabled') is True, 'PUBLICATION_IMAGE_BINDING_CHANGED')
    validate_planner_resume(marker, viewer_root)
    validate_gpu_resume(marker, viewer_root)
    local_revision, _ = load_make_revision(marker, viewer_root)
    selected = specs(marker['assets'], PUBLIC_BASE | PUBLIC_MAKE, exact=False)
    require(set(selected) in (PUBLIC_BASE, PUBLIC_BASE | PUBLIC_MAKE), 'PUBLIC_DERIVATIVE_SET_INCOMPLETE')
    require(local_revision is None or set(selected) == PUBLIC_BASE | PUBLIC_MAKE,
            'LOCAL_MAKE_REQUIRES_FOUR_PUBLIC_FORMATS')
    specs(marker['evidenceFiles'], EVIDENCE_NAMES)
    viewer_specs = specs(marker['viewerFiles'], frozenset(VIEWER_FILES))
    for name, item in viewer_specs.items():
        path = regular(Path(viewer_root) / PUBLIC_PATH / name)
        require(path.stat().st_size == item['bytes'] and file_digest(path) == item['sha256'], 'REVIEWED_VIEWER_CHANGED')
    verify_gallery_entry(viewer_root, marker)
    review = marker['publicationReview']
    keys(review, ('accepted', 'reviewedAt', 'reviewedBy', 'reviewedAssetSha256'), 'PUBLICATION_REVIEW_FIELDS_INVALID')
    require(review['accepted'] is True, 'ACTUAL_VISUAL_PUBLICATION_REVIEW_REQUIRED')
    text_value(review['reviewedBy'], 120)
    reviewed_at = timestamp(review['reviewedAt'])
    require(reviewed_at <= (now or datetime.now(timezone.utc)), 'REVIEW_TIME_IS_IN_FUTURE')
    require(type(review['reviewedAssetSha256']) is list
            and sorted(review['reviewedAssetSha256']) == sorted(item['sha256'] for item in selected.values()),
            'VISUAL_REVIEW_DOES_NOT_BIND_ALL_PUBLIC_ASSETS')
    display = marker['display']
    keys(display, ('title', 'summary', 'notes'), 'PUBLIC_DISPLAY_FIELDS_INVALID')
    text_value(display['title'], 100)
    text_value(display['summary'], 500)
    require(type(display['notes']) is list and len(display['notes']) <= 3, 'PUBLIC_NOTES_INVALID')
    for note in display['notes']:
        text_value(note, 500)
    keys(marker['qa'], ('game', 'make'), 'SELECTED_QA_REQUIRED')
    collect.unapproved_flags(marker['qa'])
    return selected


def load_make_revision(marker, root, cfg=None):
    """Bind a separately reviewed local derivative; never reinterpret worker MAKE."""
    binding = marker.get('makeRevision')
    if marker.get('schemaVersion') == 1:
        require('makeRevision' not in marker, 'LOCAL_MAKE_REQUIRES_EXPLICIT_SCHEMA')
        return None, None
    require(marker.get('schemaVersion') == 2, 'LOCAL_MAKE_REQUIRES_EXPLICIT_SCHEMA')
    keys(binding, ('revisionId', 'origin', 'receiptBytes', 'receiptSha256'), 'MAKE_REVISION_BINDING_FIELDS_INVALID')
    require(binding['revisionId'] == make_revision.REVISION_ID and binding['origin'] == make_revision.ORIGIN
            and type(binding['receiptBytes']) is int and 1 <= binding['receiptBytes'] <= make_revision.MAX_JSON
            and type(binding['receiptSha256']) is str and SHA.fullmatch(binding['receiptSha256']),
            'MAKE_REVISION_BINDING_INVALID')
    path = regular(Path(root) / make_revision.RECEIPT_PATH)
    require(path.stat().st_size == binding['receiptBytes'] and file_digest(path) == binding['receiptSha256'],
            'REVIEWED_LOCAL_MAKE_RECEIPT_CHANGED')
    raw = path.read_bytes()
    cfg = cfg or {**{key: marker[key] for key in ('id', 'scope', 'jobId', 'image',
        'sourceManifestSha256', 'reviewManifestSha256')}, 'printProfile': REVIEWED_PRINT_PROFILE}
    value = make_revision.validate_revision_receipt(raw, cfg)
    require(marker['executionRunId'] == value['parent']['executionRunId']
            and marker['executionSourceCommit'] == value['parent']['executionSourceCommit']
            and marker['resultSha256'] == value['parent']['resultSha256']
            and marker.get('gpuResume') is not None and marker.get('plannerResume') is not None,
            'LOCAL_MAKE_PARENT_PUBLICATION_CHANGED')
    require(timestamp(value['manualReview']['reviewedAt']) <= timestamp(marker['publicationReview']['reviewedAt']),
            'LOCAL_MAKE_REVIEW_MUST_PRECEDE_PUBLICATION_REVIEW')
    return value, raw


def validate_planner_resume(marker, root, cfg=None):
    """Bind one explicit completion to the frozen failed first planner attempt."""
    value = marker['plannerResume']
    resume_path = Path(root) / RESUME
    if value is None:
        require(not resume_path.exists(), 'ACTIVATED_PLANNER_RESUME_PROVENANCE_REQUIRED')
        return None
    keys(value, PLANNER_RESUME_FIELDS, 'PUBLICATION_PLANNER_RESUME_FIELDS_INVALID')
    cfg = dict(cfg or config(Path(root) / SOURCE, Path(root) / RUN,
                             review_path=Path(root) / REVIEW, allow_expired=True))
    cfg['imageReceiptSha256'] = marker['imageReceiptSha256']
    activation = resume_config(cfg, root=Path(root))
    require(type(value['astraSpeedPolicy']) is dict
            and value['astraSpeedPolicy'] == activation['astraSpeedPolicy']
            and value['requestedServiceTier'] == activation['astraSpeedPolicy']['serviceTier'] == 'ultrafast',
            'PUBLICATION_ASTRA_SPEED_POLICY_CHANGED')
    require(type(value['observedServiceTier']) is str
            and value['observedServiceTier'] in SERVICE_TIERS | {'unknown'}
            and type(value['ultrafastObserved']) is bool
            and value['ultrafastObserved'] is (value['observedServiceTier'] == 'ultrafast'),
            'PUBLICATION_ASTRA_OBSERVED_TIER_CHANGED')
    for key in ('activationSha256', 'priorDispatchClaimSha256', 'priorResponseSha256',
                'repairDispatchClaimSha256', 'repairResponseSha256', 'repairPromptSha256'):
        require(type(value[key]) is str and SHA.fullmatch(value[key]), 'PUBLICATION_PLANNER_HASH_INVALID')
    pinned = {'activationSha256': activation['activationSha256'],
              'priorExecutionRunId': PRIOR_EXECUTION_RUN, 'priorExecutionSourceCommit': PRIOR_EXECUTION_SOURCE,
              'priorDispatchClaimSha256': PRIOR_DISPATCH_SHA256, 'priorResponseSha256': PRIOR_RESPONSE_SHA256,
              'priorResponseId': activation['priorResponseId'], 'repairPromptSha256': activation['repairPromptSha256'],
              'priorConservativeMicroUsd': PRIOR_ASTRA_MICRO_USD, 'repairStatus': 'completed'}
    require(all(value[key] == expected for key, expected in pinned.items())
            and all(activation.get(key) == expected for key, expected in pinned.items()
                    if key not in ('priorConservativeMicroUsd', 'repairStatus')),
            'PUBLICATION_PLANNER_RESUME_BINDING_CHANGED')
    require(marker['executionRunId'] != PRIOR_EXECUTION_RUN
            and marker['executionSourceCommit'] != PRIOR_EXECUTION_SOURCE,
            'FAILED_PRIOR_RUN_CANNOT_BE_PUBLICATION_EXECUTION')
    require(type(value['repairResponseId']) is str and re.fullmatch(r'resp_[A-Za-z0-9_-]{1,120}', value['repairResponseId'])
            and value['repairResponseId'] != value['priorResponseId'], 'DISTINCT_COMPLETED_PLANNER_RESPONSE_REQUIRED')
    costs = ('priorConservativeMicroUsd', 'repairConservativeMicroUsd',
             'combinedConservativeMicroUsd', 'combinedModeledMaximumMicroUsd')
    require(all(type(value[key]) is int and 0 <= value[key] <= MAX_COMBINED_ASTRA_MICRO_USD for key in costs)
            and value['combinedConservativeMicroUsd'] == value['priorConservativeMicroUsd'] + value['repairConservativeMicroUsd']
            and value['combinedConservativeMicroUsd'] <= value['combinedModeledMaximumMicroUsd'] <= MAX_COMBINED_ASTRA_MICRO_USD,
            'PUBLICATION_COMBINED_ASTRA_ALLOWANCE_CHANGED')
    require(type(value['attempts']) is list and len(value['attempts']) == 2
            and all(type(item) is dict for item in value['attempts']), 'EXACT_TWO_PLANNER_ATTEMPTS_REQUIRED')
    return value


def resumed_planner_evidence(records, cfg, root):
    """Validate raw preserved attempts; provider bodies never enter public assets."""
    require(all(type(records.get(name)) is bytes for name in PLANNER_RECEIPTS),
            'DURABLE_PLANNER_RESUME_PROVENANCE_MISSING')
    configured = dict(cfg)
    configured['imageReceiptSha256'] = json_file(Path(root) / RESUME, 65536)['imageReceiptSha256']
    chain = validate_resume_receipts(records, configured, root=Path(root))
    review = collect.parse_json(records['astra-review-receipt.json'])
    require(type(chain) is dict and chain.get('repairStatus') == 'completed'
            and review.get('plannerResume') == chain and review.get('responseId') == chain.get('repairResponseId')
            and all(review.get(key) == chain.get(key) for key in (
                'astraSpeedPolicy', 'requestedServiceTier', 'observedServiceTier', 'ultrafastObserved'))
            and review.get('status') == 'REVIEW_PLAN_PREPARED', 'COMPLETED_PLANNER_RESUME_REVIEW_REQUIRED')
    return chain


def validate_gpu_resume(marker, root, cfg=None):
    """Bind the first GPU execution to the exact already completed planner."""
    value = marker['gpuResume']
    if value is None:
        require(not (Path(root) / GPU_RESUME).exists(), 'ACTIVATED_GPU_RESUME_PROVENANCE_REQUIRED')
        return None
    keys(value, GPU_RESUME_FIELDS, 'PUBLICATION_GPU_RESUME_FIELDS_INVALID')
    planner = marker.get('plannerResume')
    require(type(planner) is dict, 'GPU_RESUME_REQUIRES_BOTH_PLANNER_ATTEMPTS')
    cfg = dict(cfg or config(Path(root) / SOURCE, Path(root) / RUN,
                             review_path=Path(root) / REVIEW, allow_expired=True))
    cfg['imageReceiptSha256'] = marker['imageReceiptSha256']
    activation = gpu_resume_config(cfg, root=Path(root))
    expected = {name: activation[name] for name in GPU_RESUME_FIELDS
                if name not in ('plannerResponseId', 'astraCallsAdded')}
    expected.update(plannerResponseId=planner.get('repairResponseId'), astraCallsAdded=0)
    require(value == expected and type(value['astraCallsAdded']) is int,
            'PUBLICATION_GPU_RESUME_BINDING_CHANGED')
    require(value['priorExecutionRunId'] == PRIOR_GPU_EXECUTION_RUN
            and value['priorExecutionSourceCommit'] == PRIOR_GPU_EXECUTION_SOURCE
            and value['plannerResumeActivationSha256'] == planner.get('activationSha256')
            and value['priorRepairDispatchClaimSha256'] == planner.get('repairDispatchClaimSha256')
            and value['priorRepairResponseSha256'] == planner.get('repairResponseSha256'),
            'GPU_RESUME_PLANNER_CHAIN_CHANGED')
    require(marker['executionRunId'] not in (PRIOR_EXECUTION_RUN, PRIOR_GPU_EXECUTION_RUN)
            and marker['executionSourceCommit'] not in (PRIOR_EXECUTION_SOURCE, PRIOR_GPU_EXECUTION_SOURCE),
            'FAILED_PRIOR_RUN_CANNOT_BE_PUBLICATION_EXECUTION')
    return value


def gpu_continuation_evidence(records, cfg, root):
    """Reuse all six private planner receipts without any new Astra request."""
    require(all(type(records.get(name)) is bytes for name in GPU_RESUME_RECEIPTS),
            'DURABLE_GPU_RESUME_PROVENANCE_MISSING')
    return validate_gpu_resume_receipts(records, cfg, root=Path(root))


def verify_gallery_entry(reviewed_root, marker, overlay=None):
    """The only new application-source change is this discoverability anchor."""
    item = marker.get('galleryEntry')
    keys(item, ('name', 'bytes', 'sha256'), 'GALLERY_ENTRY_FIELDS_INVALID')
    require(item['name'] == GALLERY_FILE and type(item['bytes']) is int and 1 <= item['bytes'] <= 65536
            and type(item['sha256']) is str and SHA.fullmatch(item['sha256']), 'GALLERY_ENTRY_METADATA_INVALID')
    raw = regular(Path(reviewed_root) / GALLERY_FILE).read_bytes()
    require(len(raw) == item['bytes'] and digest(raw) == item['sha256'], 'REVIEWED_GALLERY_ENTRY_CHANGED')
    require(raw.count(GALLERY_ADDITION) == 1, 'EXACT_ONE_GALLERY_LINK_REQUIRED')
    previous = raw.replace(GALLERY_ADDITION, b'', 1)
    blob = hashlib.sha1(b'blob ' + str(len(previous)).encode() + b'\0' + previous).hexdigest()
    require(blob == GALLERY_PRIOR_BLOB, 'PREVIOUS_OWNER_GALLERY_SOURCE_CHANGED')
    if overlay is not None:
        require(regular(Path(overlay) / GALLERY_FILE).read_bytes() == previous, 'PINNED_OWNER_GALLERY_DIFF_CHANGED')
    return raw


def git(root, *args):
    return subprocess.check_output(['git', *args], cwd=root, stderr=subprocess.DEVNULL)


def activation_gate(environment, root=ROOT):
    require(environment.get('GITHUB_EVENT_NAME') == 'push'
            and environment.get('GITHUB_REPOSITORY') == 'teslaeco/WORLDIFACT'
            and environment.get('GITHUB_REF') == 'refs/heads/main'
            and environment.get('GITHUB_RUN_ATTEMPT') == '1'
            and RUN_ID.fullmatch(environment.get('GITHUB_RUN_ID', '')),
            'FIRST_ATTEMPT_MAIN_PUBLICATION_REQUIRED')
    event = json_file(environment['GITHUB_EVENT_PATH'], 2 * MIB)
    before, after = event.get('before'), event.get('after')
    require(type(before) is str and COMMIT.fullmatch(before) and before != '0' * 40
            and type(after) is str and COMMIT.fullmatch(after) and after == environment.get('GITHUB_SHA'),
            'PUBLICATION_PUSH_HISTORY_REQUIRED')
    require(git(root, 'rev-parse', 'HEAD').decode().strip() == after, 'PUBLICATION_CHECKOUT_CHANGED')
    # A final, reviewable activation is the sole change, after the code is merged.
    require(git(root, 'diff', '--name-status', before, after).decode().strip() == 'A\t' + MARKER,
            'PUBLICATION_MUST_ONLY_ADD_ITS_NEW_MARKER')
    previous = subprocess.run(['git', 'cat-file', '-e', before + ':' + MARKER], cwd=root,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    require(previous.returncode != 0, 'PUBLICATION_MARKER_ALREADY_EXISTED')
    require(git(root, 'ls-tree', after, '--', MARKER).decode().startswith('100644 blob '), 'PUBLICATION_MARKER_NOT_REGULAR')
    marker = json_file(Path(root) / MARKER)
    require(marker.get('reviewedCodeCommit') == before, 'PUBLICATION_CODE_REVIEW_CHANGED')
    validate_marker(marker, regular(Path(root) / SOURCE).read_bytes(),
                    regular(Path(root) / RUN).read_bytes(), root)
    # Image branch commits can be squash-merged. Their exact baked worker bytes
    # are verified independently, rather than requiring that branch's ancestry.
    for commit in (marker['executionSourceCommit'],):
        result = subprocess.run(['git', 'merge-base', '--is-ancestor', commit, before], cwd=root,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        require(result.returncode == 0, 'GENERATION_SOURCE_NOT_IN_REVIEWED_HISTORY')
    if marker['plannerResume'] is not None:
        result = subprocess.run(['git', 'merge-base', '--is-ancestor', PRIOR_EXECUTION_SOURCE,
                                 PRIOR_GPU_EXECUTION_SOURCE if marker['gpuResume'] is not None
                                 else marker['executionSourceCommit']], cwd=root,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        require(result.returncode == 0, 'PRIOR_FAILURE_NOT_IN_RESUME_HISTORY')
    if marker['gpuResume'] is not None:
        result = subprocess.run(['git', 'merge-base', '--is-ancestor', PRIOR_GPU_EXECUTION_SOURCE,
                                 marker['executionSourceCommit']], cwd=root,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        require(result.returncode == 0, 'PRIOR_GPU_ADMISSION_FAILURE_NOT_IN_HISTORY')
    return marker


def validate_workflow_run(value, marker, kind):
    require(kind in ('image', 'execution'), 'RUN_KIND_INVALID')
    image = kind == 'image'
    run_id = marker['imageBuildRunId' if image else 'executionRunId']
    source = marker['imageSourceCommit' if image else 'executionSourceCommit']
    path = '.github/workflows/h100-print-image.yml' if image else (
        '.github/workflows/h100-print-gpu-resume-once.yml' if marker.get('gpuResume') is not None else (
            '.github/workflows/h100-print-resume-once.yml' if marker.get('plannerResume') is not None
            else '.github/workflows/h100-print-execute-once.yml'))
    require(type(value) is dict and str(value.get('id')) == run_id
            and value.get('repository', {}).get('full_name') == 'teslaeco/WORLDIFACT'
            and value.get('head_repository', {}).get('full_name') == 'teslaeco/WORLDIFACT'
            and value.get('head_sha') == source and type(value.get('path')) is str
            and value['path'].split('@', 1)[0] == path
            and value.get('head_branch') == ('codex/h100-print-experiment-v1' if image else 'main')
            and value.get('event') == 'push' and type(value.get('run_attempt')) is int and value['run_attempt'] == 1
            and value.get('status') == 'completed' and value.get('conclusion') == 'success',
            'SUCCESSFUL_SOURCE_BOUND_WORKFLOW_REQUIRED')
    require(timestamp(value.get('updated_at')) <= timestamp(marker['publicationReview']['reviewedAt']),
            'PUBLICATION_REVIEW_PRECEDES_COMPLETED_RUN')


def validate_prior_execution_run(value, marker, resumed_run):
    """Independently preserve the actual first-attempt failure instead of relabeling it."""
    chain = marker.get('plannerResume')
    require(type(chain) is dict, 'PUBLICATION_PLANNER_RESUME_REQUIRED')
    require(type(value) is dict and str(value.get('id')) == PRIOR_EXECUTION_RUN
            and chain.get('priorExecutionRunId') == PRIOR_EXECUTION_RUN
            and value.get('repository', {}).get('full_name') == 'teslaeco/WORLDIFACT'
            and value.get('head_repository', {}).get('full_name') == 'teslaeco/WORLDIFACT'
            and value.get('head_sha') == PRIOR_EXECUTION_SOURCE
            and chain.get('priorExecutionSourceCommit') == PRIOR_EXECUTION_SOURCE
            and type(value.get('path')) is str
            and value['path'].split('@', 1)[0] == '.github/workflows/h100-print-execute-once.yml'
            and value.get('head_branch') == 'main' and value.get('event') == 'push'
            and type(value.get('run_attempt')) is int and value['run_attempt'] == 1
            and value.get('status') == 'completed'
            and value.get('conclusion') == 'failure', 'EXACT_PRIOR_FAILED_WORKFLOW_REQUIRED')
    require(timestamp(value.get('updated_at')) <= timestamp(resumed_run.get('created_at'))
            <= timestamp(marker['publicationReview']['reviewedAt']), 'PRIOR_FAILURE_MUST_PRECEDE_RESUME_AND_REVIEW')


def validate_prior_gpu_execution_run(value, marker, resumed_run):
    """Preserve the failed GPU admission separately from successful generation."""
    chain = marker.get('gpuResume')
    require(type(chain) is dict, 'PUBLICATION_GPU_RESUME_REQUIRED')
    require(type(value) is dict and str(value.get('id')) == PRIOR_GPU_EXECUTION_RUN
            and chain.get('priorExecutionRunId') == PRIOR_GPU_EXECUTION_RUN
            and chain.get('priorExecutionSourceCommit') == PRIOR_GPU_EXECUTION_SOURCE
            and value.get('repository', {}).get('full_name') == 'teslaeco/WORLDIFACT'
            and value.get('head_repository', {}).get('full_name') == 'teslaeco/WORLDIFACT'
            and value.get('head_sha') == PRIOR_GPU_EXECUTION_SOURCE
            and type(value.get('path')) is str
            and value['path'].split('@', 1)[0] == '.github/workflows/h100-print-resume-once.yml'
            and value.get('head_branch') == 'main' and value.get('event') == 'push'
            and type(value.get('run_attempt')) is int and value['run_attempt'] == 1
            and value.get('status') == 'completed' and value.get('conclusion') == 'failure',
            'EXACT_PRIOR_GPU_ADMISSION_FAILURE_REQUIRED')
    require(timestamp(value.get('updated_at')) <= timestamp(resumed_run.get('created_at'))
            <= timestamp(marker['publicationReview']['reviewedAt']),
            'GPU_ADMISSION_FAILURE_MUST_PRECEDE_EXECUTION_AND_REVIEW')


def metadata_spec(relative, item):
    return {'key': collect.PREFIX + relative, 'bytes': item['bytes'],
            'sha256': item['sha256'], 'mime': collect.ARTIFACT_TYPES[relative]}


def verify_receipts(client, marker, cfg, *, root=ROOT):
    names = ('result.json', 'operator-run-claim.json', 'operator-execution.json', 'operator-cleanup.json')
    receipts, raw = {}, {}
    for name in names:
        receipts[name], raw[name] = collect.get_json(client, STORAGE_BUCKET, name)
        require(receipts[name] is not None, 'DURABLE_PUBLICATION_PROVENANCE_MISSING')
    final, claim, execution, cleanup = (receipts[name] for name in names)
    require(digest(raw['result.json']) == marker['resultSha256'], 'REVIEWED_RESULT_CHANGED')
    require(final.get('state') == 'REVIEW_REQUIRED' and final.get('jobId') == FIXED_JOB_ID
            and final.get('revision') == 'astra-runpod-blender-h100-print-v1'
            and final.get('inferenceAttempts') == 1 and final.get('experiment') == 'H100_PRINT_V1'
            and final.get('geometryEngine') == 'microsoft/TRELLIS.2-4B'
            and final.get('printProfile') == cfg['printProfile']
            and final.get('referenceSha256') == next(item['sha256'] for item in cfg['images'] if item['name'] == 'reference.png')
            and all(final.get(flag) is False for flag in collect.APPROVALS), 'FINAL_EXPERIMENT_PROVENANCE_CHANGED')
    collect.unapproved_flags(final)
    for proof in (claim, execution, cleanup):
        require(proof.get('batch') == EXPERIMENT_ID and proof.get('jobId') == FIXED_JOB_ID
                and proof.get('scope') == FIXED_SCOPE, 'OPERATOR_PROVENANCE_IDENTITY_CHANGED')
    for proof in (claim, execution):
        require(proof.get('githubRunId') == marker['executionRunId']
                and proof.get('image') == marker['image']
                and proof.get('fingerprint') == final.get('fingerprint')
                and proof.get('reviewManifestSha256') == marker['reviewManifestSha256']
                and proof.get('printProfile') == cfg['printProfile'], 'OPERATOR_SOURCE_RUN_CHANGED')
    require(type(final.get('fingerprint')) is str and SHA.fullmatch(final['fingerprint'])
            and claim.get('sourceManifestSha256') == marker['sourceManifestSha256']
            and claim.get('imageReceiptSha256') == marker['imageReceiptSha256']
            and execution.get('status') == 'EXPORTED_REVIEW_REQUIRED', 'COMPLETED_OPERATOR_EXECUTION_REQUIRED')
    require(marker.get('gpuResume') is None or type(marker.get('plannerResume')) is dict,
            'GPU_RESUME_REQUIRES_BOTH_PLANNER_ATTEMPTS')
    if marker.get('plannerResume') is not None:
        planner_raw = {}
        for name in (GPU_RESUME_RECEIPTS if marker.get('gpuResume') is not None else PLANNER_RECEIPTS):
            value, raw_value = collect.get_json(client, STORAGE_BUCKET, name)
            require(value is not None, 'DURABLE_PLANNER_RESUME_PROVENANCE_MISSING')
            planner_raw[name] = raw_value
        chain = resumed_planner_evidence(planner_raw, cfg, root)
        require(chain == marker['plannerResume'] and claim.get('plannerResume') == chain
                and execution.get('plannerResume') == chain, 'OPERATOR_AND_PUBLICATION_PLANNER_RESUME_DIFFER')
        planner_run = marker['executionRunId']
        if marker.get('gpuResume') is not None:
            gpu_resume = gpu_continuation_evidence(planner_raw, cfg, root)
            require(gpu_resume == marker['gpuResume'] and claim.get('gpuResume') == gpu_resume
                    and execution.get('gpuResume') == gpu_resume,
                    'OPERATOR_AND_PUBLICATION_GPU_RESUME_DIFFER')
            prepared = collect.parse_json(planner_raw['prepared-job.json'])
            require(final.get('planner') == prepared.get('planner')
                    and final.get('planner', {}).get('responseId') == gpu_resume['plannerResponseId'],
                    'GPU_RESUME_FINAL_PLANNER_CHANGED')
            planner_run = gpu_resume['priorExecutionRunId']
        for name in ('astra-repair-dispatch-claim.json', 'astra-review-receipt.json'):
            planner_receipt = collect.parse_json(planner_raw[name])
            require(planner_receipt.get('githubRunId') == planner_run,
                    'PLANNER_RESUME_EXECUTION_RUN_CHANGED')
    else:
        require(claim.get('plannerResume') is None and execution.get('plannerResume') is None,
                'RESUMED_EXECUTION_REQUIRES_EXPLICIT_PUBLICATION_PROVENANCE')
    if marker.get('gpuResume') is None:
        require(claim.get('gpuResume') is None and execution.get('gpuResume') is None,
                'GPU_RESUMED_EXECUTION_REQUIRES_EXPLICIT_PUBLICATION_PROVENANCE')
    require(all(execution.get(key) == final.get(key) for key in ('gpuEvidence', 'textureEvidence', 'gameTextureEvidence')),
            'EXECUTION_AND_FINAL_GPU_OR_TEXTURE_EVIDENCE_DIFFER')
    identity, deleted = cleanup.get('identity', {}), cleanup.get('cleanup', {})
    require(identity.get('githubRunId') == marker['executionRunId'] and identity.get('image') == marker['image']
            and identity.get('scope') == FIXED_SCOPE and identity.get('jobId') == FIXED_JOB_ID
            and identity.get('endpointId') == execution.get('endpointId') == deleted.get('endpointId')
            and type(identity.get('endpointId')) is str and deleted.get('deleted') is True,
            'H100_ENDPOINT_CLEANUP_NOT_CONFIRMED')
    gpu = final.get('gpuEvidence', {})
    require(gpu.get('source') == 'CUDA_RUNTIME_QUERY' and gpu.get('configuredImage') == marker['image']
            and gpu.get('computeCapability') == [9, 0] and type(gpu.get('name')) is str
            and re.search(r'\bH100\b', gpu['name']) and type(gpu.get('vramBytes')) is int
            and gpu['vramBytes'] >= 75_000_000_000 and gpu.get('kernelPreflight', {}).get('status') == 'PASS',
            'ACTUAL_H100_RUNTIME_EVIDENCE_REQUIRED')
    artifacts = final.get('artifacts')
    require(type(artifacts) is list and len(artifacts) in (18, 22), 'FINAL_ARTIFACT_LIST_INVALID')
    by_name = {}
    for item in artifacts:
        name = collect.check_artifact(item)
        require(name not in by_name, 'DUPLICATE_FINAL_ARTIFACT')
        by_name[name] = item
    exported = final.get('makeArtifactsExported')
    require(type(exported) is bool and final.get('makeStatus') == ('REVIEW_REQUIRED' if exported else 'REFUSED')
            and set(by_name) == (collect.BASE | collect.MAKE if exported else collect.BASE),
            'FINAL_DERIVATIVES_INCOMPLETE')
    local_revision, _ = load_make_revision(marker, root, cfg)
    if local_revision is not None:
        make_revision.validate_parent(local_revision, raw['result.json'], final, by_name, marker)
    selected_make = exported or local_revision is not None
    require(set(item['name'] for item in marker['assets']) == (PUBLIC_BASE | PUBLIC_MAKE if selected_make else PUBLIC_BASE),
            'PUBLIC_SELECTION_DISAGREES_WITH_MAKE_STATUS')
    local_files = {f"outputs/{item['name']}": item for item in local_revision['files']
                   if item['name'] in make_revision.MAKE_NAMES} if local_revision is not None else {}
    for item in marker['assets'] + marker['evidenceFiles']:
        if item['name'] in local_files:
            require(all(item[key] == local_files[item['name']][key] for key in ('bytes', 'sha256')),
                    'REVIEWED_LOCAL_MAKE_FILE_CHANGED')
        else:
            require(by_name[item['name']] == metadata_spec(item['name'], item), 'REVIEWED_PUBLIC_FILE_CHANGED')
    native = final.get('textureEvidence', {})
    require(native.get('status') == 'VERIFIED_EXPORTED_TEXTURE_DIMENSIONS'
            and native.get('expectedWidth') == 8192 and native.get('expectedHeight') == 8192
            and native.get('sourceSha256') == final['referenceSha256']
            and native.get('glbSha256') == by_name['raw/original.glb']['sha256']
            and native.get('detailOrigin') == 'NATIVE_DECODER_PBR_VOLUME_BAKED_TO_UV_ATLAS'
            and native.get('atlasResizedAfterBake') is False
            and native.get('observed8KDetailClaimed') is False and native.get('geometry8KClaimed') is False
            and type(native.get('images')) is list and 1 <= len(native['images']) <= 16
            and all(type(item) is dict and item.get('width') == 8192 and item.get('height') == 8192
                    and item.get('decoded') is True for item in native['images']),
            'NATIVE_BAKE_PROVENANCE_REQUIRED')
    return final, by_name


def topology(report):
    require(type(report) is dict and type(report.get('topologyPassed')) is bool, 'GEOMETRY_SCREEN_MISSING')
    count = report.get('componentCount')
    boundaries = report.get('checks', {}).get('boundaryEdges', {}).get('count')
    require(type(count) is int and 1 <= count <= 6_000_000
            and type(boundaries) is int and 0 <= boundaries <= 6_000_000, 'TOPOLOGY_COUNTS_INVALID')
    require(not report['topologyPassed'] or (count == 1 and boundaries == 0), 'TOPOLOGY_PASS_CONFLICT')
    return {'status': 'PASS' if report['topologyPassed'] else 'FAIL', 'componentCount': count, 'boundaryEdges': boundaries}


def game_scale(evidence, report):
    import numpy as np
    actual = np.asarray(evidence['boundsNativeUnits'], dtype=float) * 1000
    claimed = np.asarray(report.get('boundsMm'), dtype=float)
    require(claimed.shape == (2, 3) and np.isfinite(claimed).all(), 'GAME_QA_BOUNDS_INVALID')
    # glTF uses Y-up; Blender's structural report uses Z-up.
    blender = np.asarray([[actual[0, 0], -actual[1, 2], actual[0, 1]],
                          [actual[1, 0], -actual[0, 2], actual[1, 1]]])
    require(np.allclose(blender, claimed, rtol=0, atol=.01), 'GAME_BYTES_AND_QA_BOUNDS_DIFFER')


def selected_qa(paths, evidence, final, cfg, artifacts):
    """Curated public facts, derived from actual decoded files and bounded QA."""
    require(tuple(cfg.get('printProfile', {}).get(key) for key in ('minWallMm', 'minFeatureMm', 'clearanceMm'))
            == (2.5, 1.6, .5), 'CONFIRMED_B2B_PILOT_PROFILE_REQUIRED')
    reports = {name: json_file(paths[name]) for name in EVIDENCE_NAMES}
    qa, print_qa, scene = (reports['outputs/' + name] for name in ('qa.json', 'print-qa.json', 'scene-report.json'))
    for report in reports.values():
        collect.unapproved_flags(report)
        require(all(report.get(flag) is False for flag in collect.APPROVALS)
                and report.get('sourceSha256') == artifacts['raw/original.glb']['sha256'], 'QA_SOURCE_BINDING_CHANGED')
    require(qa.get('renderStatus') == 'COMPLETE' and qa.get('printProfile') == cfg['printProfile']
            and print_qa.get('printProfile') == cfg['printProfile']
            and scene.get('sourceTopologyChangedForGame') is False
            and scene.get('targetHeightMm') == 200 and scene.get('supplierScaleConfirmed') is False,
            'GAME_QA_PROFILE_CHANGED')
    game = evidence['outputs/game.glb']
    require(qa.get('triangles') == game['triangles']
            and final.get('gameTextureEvidence') == game.get('textures'), 'GAME_GEOMETRY_OR_TEXTURE_RECEIPT_CHANGED')
    game_scale(game, qa.get('gameGeometry', {}))
    texture = game['textures']
    require(texture.get('expectedWidth') == 8192 and texture.get('expectedHeight') == 8192
            and texture.get('status') == 'VERIFIED_EXPORTED_TEXTURE_DIMENSIONS'
            and texture.get('images') and all(item.get('width') == 8192 and item.get('height') == 8192
                and item.get('decoded') is True for item in texture['images']), 'ACTUAL_8192_TEXTURES_REQUIRED')
    for name in RENDER_NAMES:
        record = qa.get('views', {}).get(Path(name).stem, {})
        require(record.get('sha256') == artifacts[name]['sha256'] and record.get('bytes') == artifacts[name]['bytes']
                and evidence[name].get('width') == 768 and evidence[name].get('height') == 960
                and evidence[name].get('pixelsDecoded') is True, 'ACTUAL_RENDER_QA_MISMATCH')
    for view in VIEWS:
        require(artifacts[f'outputs/pbr_{view}.png']['sha256'] != artifacts[f'outputs/clay_{view}.png']['sha256'],
                'PBR_AND_CLAY_RENDERS_IDENTICAL')
    exported = final['makeArtifactsExported']
    require(print_qa.get('makeArtifactsExported') is exported and print_qa.get('status') == final['makeStatus']
            and qa.get('makeArtifactsExported') is exported and qa.get('makeStatus') == final['makeStatus'],
            'MAKE_STATUS_RECEIPTS_CONFLICT')
    make = {'status': final['makeStatus'], 'reason': '', 'triangles': None, 'dimensionsMm': None,
            'topology': {'status': 'UNKNOWN', 'componentCount': None, 'boundaryEdges': None},
            'thickness': {'status': 'UNKNOWN', 'minimumSampledMm': None}}
    if exported:
        measured = print_qa.get('makeGeometry', {})
        make['topology'] = topology(measured)
        require(make['topology']['status'] == 'PASS', 'MAKE_TOPOLOGY_NOT_PASSED')
        collect.make_geometry_evidence(evidence, measured, cfg['printProfile']['heightMm'])
        counts = [evidence[name]['triangles'] for name in ('outputs/make.glb', 'outputs/make.stl', 'outputs/make.3mf')]
        require(len(set(counts)) == 1, 'MAKE_TRIANGLE_COUNTS_DIFFER')
        claimed = print_qa.get('files')
        require(type(claimed) is list and len(claimed) == 4
                and {item.get('filename') for item in claimed} == {Path(name).name for name in PUBLIC_MAKE},
                'MAKE_FILE_RECEIPTS_INCOMPLETE')
        for item in claimed:
            actual = artifacts['outputs/' + item['filename']]
            require(item.get('bytes') == actual['bytes'] and item.get('sha256') == actual['sha256'], 'MAKE_QA_FILE_CHANGED')
        thickness = print_qa.get('wallThickness', {})
        minimum = thickness.get('minimumSampledMm')
        require(thickness.get('status') in ('FAIL_SAMPLED', 'UNKNOWN') and thickness.get('exhaustive') is False
                and (minimum is None or type(minimum) in (int, float) and math.isfinite(minimum) and 0 <= minimum <= 10000),
                'MAKE_THICKNESS_SCREEN_INVALID')
        make.update(triangles=counts[0], dimensionsMm=evidence['outputs/make.glb']['dimensionsMm'],
            reason='Experimental structural candidate. Slicer, supports, exhaustive wall-thickness and supplier review remain required.',
            thickness={'status': thickness['status'], 'minimumSampledMm': minimum})
    else:
        reason = print_qa.get('refusalReason')
        require(type(reason) is str and re.fullmatch(r'[A-Z0-9_]{1,100}', reason), 'MAKE_REFUSAL_REASON_MISSING')
        make['reason'] = 'Structural export refused: ' + reason + '. No MAKE manufacturing files are published.'
    return {'game': {'triangles': game['triangles'], 'dimensionsMm': game['dimensionsMm'],
        'topology': topology(qa['gameGeometry']),
        'texture': {'width': 8192, 'height': 8192, 'sizeVerified': True, 'origin': 'NATIVE_BAKE'}}, 'make': make}


def public_filename(name, sha256):
    require(name in PUBLIC_BASE | PUBLIC_MAKE and SHA.fullmatch(sha256), 'PRIVATE_PUBLIC_FILENAME_REJECTED')
    source = Path(name)
    return source.stem + '-' + sha256 + source.suffix


def package_asset(source, spec, destination, *, part_bytes=PART_BYTES):
    """Stream exact bytes; chunking is transport only, never mesh/texture rewriting."""
    source = regular(source)
    require(type(part_bytes) is int and 1 <= part_bytes <= PART_BYTES, 'PART_SIZE_LIMIT')
    name = spec['name']
    require(name in PUBLIC_BASE | PUBLIC_MAKE and source.stat().st_size == spec['bytes'], 'PUBLIC_ASSET_SIZE_CHANGED')
    require(name not in RENDER_NAMES or spec['bytes'] <= min(MAX_RENDER, part_bytes), 'RENDER_CANNOT_BE_CHUNKED')
    filename = public_filename(name, spec['sha256'])
    destination = Path(destination)
    require(destination.is_dir() and not destination.is_symlink(), 'PUBLIC_ASSET_DIRECTORY_REQUIRED')
    whole, count, parts = hashlib.sha256(), 0, []
    chunked = spec['bytes'] > part_bytes
    require(spec['bytes'] <= MAX_MODEL and math.ceil(spec['bytes'] / part_bytes) <= 32, 'PUBLIC_MODEL_SIZE_LIMIT')
    with source.open('rb') as stream:
        for index in range(math.ceil(spec['bytes'] / part_bytes)):
            relative = filename + (f'.part-{index:04}' if chunked else '')
            target = destination / relative
            part, length = hashlib.sha256(), 0
            with target.open('xb') as output:
                os.fchmod(output.fileno(), 0o644)
                while length < part_bytes and count < spec['bytes']:
                    data = stream.read(min(MIB, part_bytes - length, spec['bytes'] - count))
                    require(bool(data), 'PUBLIC_ASSET_TRUNCATED')
                    output.write(data)
                    length += len(data)
                    count += len(data)
                    whole.update(data)
                    part.update(data)
            parts.append({'path': 'assets/' + relative, 'bytes': length, 'sha256': part.hexdigest()})
        require(stream.read(1) == b'' and count == spec['bytes'] and whole.hexdigest() == spec['sha256'],
                'PUBLIC_ASSET_HASH_CHANGED')
    result = {'filename': filename, 'bytes': count, 'sha256': whole.hexdigest()}
    if chunked:
        result['parts'] = parts
    else:
        result['path'] = parts[0]['path']
    return result


def manifest_from(marker, assets, actual_qa):
    require(actual_qa == marker['qa'], 'REVIEWED_QA_VALUES_CHANGED')
    game = {'asset': assets['outputs/game.glb'], **actual_qa['game']}
    make = dict(actual_qa['make'])
    if make['status'] == 'REVIEW_REQUIRED':
        make.update(asset=assets['outputs/make.glb'], downloads={
            'stl': assets['outputs/make.stl'], 'threeMf': assets['outputs/make.3mf'], 'blend': assets['outputs/make.blend']})
    else:
        make.update(asset=None, downloads=None)
    notes = FIXED_NOTES
    if marker.get('makeRevision') is not None:
        notes = (FIXED_NOTES[0],
            'GAME is the original H100 result. MAKE is local CPU repair make-v1 after the worker refused structural export. '
            'Its reviewed receipt SHA-256 is ' + marker['makeRevision']['receiptSha256'] + '.',
            'Pilot targets: 2.5 mm walls, 1.6 mm features, 0.5 mm clearance. MAKE was sliced for assessment; '
            'physical print, exhaustive thickness and supplier acceptance remain unverified. The displayed PBR/clay renders show GAME.')
    return {'schemaVersion': 1, 'id': EXPERIMENT_ID, 'title': marker['display']['title'],
        'summary': marker['display']['summary'], 'publishedAt': marker['publicationReview']['reviewedAt'],
        'profile': {'process': 'FDM', 'material': 'PLA', 'heightMm': 200},
        'approvals': {flag: False for flag in collect.APPROVALS}, 'models': {'game': game, 'make': make},
        'renders': [{'view': view, 'pbr': assets[f'outputs/pbr_{view}.png'],
                     'clay': assets[f'outputs/clay_{view}.png']} for view in VIEWS],
        'notes': [*notes, *marker['display']['notes']]}


def validate_viewer_manifest(root):
    script = """import {readFile} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
const root=process.argv[1];
const {validateManifest}=await import(pathToFileURL(root+'/experiment-viewer.js'));
validateManifest(JSON.parse(await readFile(root+'/manifest.json','utf8')));
"""
    result = subprocess.run(['node', '--input-type=module', '-e', script, str(Path(root).resolve())],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    require(result.returncode == 0, 'PUBLIC_VIEWER_MANIFEST_CONTRACT_FAILED')


def public_inventory(root):
    root = Path(root)
    require(root.is_dir() and not root.is_symlink(), 'PUBLIC_PACKAGE_DIRECTORY_INVALID')
    result = []
    for path in sorted(root.rglob('*')):
        require(not path.is_symlink(), 'PUBLIC_PACKAGE_SYMLINK_REJECTED')
        if path.is_dir():
            require(path == root / 'assets', 'PUBLIC_PACKAGE_DIRECTORY_NOT_ALLOWED')
            continue
        regular(path)
        name = str(path.relative_to(root))
        require(name in (*VIEWER_FILES, 'manifest.json') or re.fullmatch(
            r'assets/(?:game|make|pbr_(?:front|three_quarter|side|back)|clay_(?:front|three_quarter|side|back))'
            r'-[a-f0-9]{64}\.(?:glb|stl|3mf|blend|png)(?:\.part-[0-9]{4})?', name), 'PRIVATE_PACKAGE_FILE_REJECTED')
        require(0 < path.stat().st_size <= PART_BYTES, 'STATIC_ASSET_SIZE_LIMIT')
        result.append({'path': name, 'bytes': path.stat().st_size, 'sha256': file_digest(path)})
    require(len(result) <= 180 and sum(item['bytes'] for item in result) <= MAX_PACKAGE, 'PUBLIC_PACKAGE_LIMIT')
    return result


def build_package(client, marker, cfg, destination, viewer_root=ROOT):
    destination = Path(destination)
    require(not destination.exists() and not destination.is_symlink(), 'PUBLIC_PACKAGE_ALREADY_EXISTS')
    final, artifacts = verify_receipts(client, marker, cfg, root=viewer_root)
    local_revision, local_raw = load_make_revision(marker, viewer_root, cfg)
    selected = specs(marker['assets'], PUBLIC_BASE | PUBLIC_MAKE, exact=False)
    private_evidence = specs(marker['evidenceFiles'], EVIDENCE_NAMES)
    try:
        with tempfile.TemporaryDirectory(prefix='h100-publication-private-') as folder:
            private = Path(folder)
            paths, evidence = {}, {}
            # This exact allowlist never contains source images, native NPZ/GLB,
            # source.blend, planner output or provider response bodies.
            original_selected = set(selected) - (PUBLIC_MAKE if local_revision is not None else frozenset())
            for name in sorted(original_selected | set(private_evidence)):
                path = private / name
                path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                collect.download(client, STORAGE_BUCKET, artifacts[name], path)
                evidence[name] = collect.validate_file(path, name, cfg)
                paths[name] = path
            actual_qa = selected_qa(paths, evidence, final, cfg, artifacts)
            local_proof = None
            if local_revision is not None:
                local_root = private / 'local-make'
                local_root.mkdir(mode=0o700)
                receipt_path = local_root / make_revision.RECEIPT_NAME
                collect.download(client, STORAGE_BUCKET, {'key': make_revision.PREFIX + make_revision.RECEIPT_NAME,
                    'bytes': len(local_raw), 'sha256': digest(local_raw), 'mime': 'application/json'}, receipt_path)
                require(receipt_path.read_bytes() == local_raw, 'PRIVATE_AND_REVIEWED_MAKE_RECEIPT_DIFFER')
                local_paths = {}
                for item in local_revision['files']:
                    path = local_root / item['name']
                    collect.download(client, STORAGE_BUCKET, make_revision.storage_spec(item), path)
                    local_paths[item['name']] = path
                local_proof = make_revision.inspect_revision_files(local_revision, local_paths, cfg)
                actual_qa['make'] = local_proof['make']
                paths.update({f'outputs/{name}': local_paths[name] for name in make_revision.MAKE_NAMES})
            require(actual_qa == marker['qa'], 'REVIEWED_QA_VALUES_CHANGED')
            destination.mkdir(mode=0o755)
            (destination / 'assets').mkdir(mode=0o755)
            assets = {name: package_asset(paths[name], selected[name], destination / 'assets') for name in sorted(selected)}
            for name in VIEWER_FILES:
                shutil.copyfile(regular(Path(viewer_root) / PUBLIC_PATH / name), destination / name)
            manifest = manifest_from(marker, assets, actual_qa)
            write_json(destination / 'manifest.json', manifest, mode=0o644)
            validate_viewer_manifest(destination)
            inventory = public_inventory(destination)
            verify_package(destination, inventory)
        receipt = {'schemaVersion': 1, 'result': 'PUBLIC_DERIVATIVES_PACKAGED', 'id': EXPERIMENT_ID,
            'publicationMarkerSha256': file_digest(Path(viewer_root) / MARKER),
            'reviewedCodeCommit': marker['reviewedCodeCommit'], 'image': marker['image'],
            'reviewManifestSha256': marker['reviewManifestSha256'],
            'imageBuildRunId': marker['imageBuildRunId'], 'executionRunId': marker['executionRunId'],
            'plannerResume': marker['plannerResume'], 'gpuResume': marker['gpuResume'],
            'applicationBase': BASE_COMMIT, 'ownerOverlay': OVERLAY_COMMIT,
            'files': inventory, 'privateSourcesPublished': False, 'paidGenerationCalls': 0,
            **{flag: False for flag in collect.APPROVALS}}
        if local_revision is not None:
            receipt.update(makeRevision=marker['makeRevision'], parentWorkerMakeStatus=final['makeStatus'],
                localMakeOrigin=make_revision.ORIGIN, localMakeEvidence=local_proof)
        return receipt
    except Exception:
        if destination.is_dir() and not destination.is_symlink():
            shutil.rmtree(destination)
        raise


def manifest_assets(value):
    result = [value['models']['game']['asset']]
    make = value['models']['make']
    if make['asset'] is not None:
        result += [make['asset'], *make['downloads'].values()]
    result += [render[kind] for render in value['renders'] for kind in ('pbr', 'clay') if kind in render]
    return result


def verify_package(root, expected):
    root = Path(root)
    require(public_inventory(root) == expected, 'PUBLIC_PACKAGE_BYTES_CHANGED')
    validate_viewer_manifest(root)
    manifest = json_file(root / 'manifest.json', 65536)
    expected_paths = set(VIEWER_FILES) | {'manifest.json'}
    for asset in manifest_assets(manifest):
        whole, size = hashlib.sha256(), 0
        parts = asset.get('parts', [asset])
        for part in parts:
            path = regular(root / part['path'])
            require(path.stat().st_size == part['bytes'] and file_digest(path) == part['sha256'], 'PUBLIC_PART_CHANGED')
            with path.open('rb') as stream:
                for data in iter(lambda: stream.read(MIB), b''):
                    whole.update(data)
                    size += len(data)
            expected_paths.add(part['path'])
        require(size == asset['bytes'] and whole.hexdigest() == asset['sha256'], 'PUBLIC_WHOLE_FILE_CHANGED')
    require(expected_paths == {item['path'] for item in expected}, 'UNLISTED_PUBLIC_ASSET_REJECTED')
    return manifest


def verify_vendor(release):
    """Resolve the viewer's deferred runtime imports against preserved ISS pins."""
    release = Path(release)
    manifest = json_file(release / 'config/foundation-assets.json', 262144)
    require(type(manifest.get('files')) is list and len(manifest['files']) <= 1500, 'PINNED_ISS_RUNTIME_MANIFEST_REQUIRED')
    by_path = {item.get('path'): item for item in manifest['files'] if type(item) is dict}
    for name in VENDOR_FILES:
        entry = by_path.get('public/' + name, {})
        require(type(entry.get('bytes')) is int and 1 <= entry['bytes'] <= PART_BYTES
                and type(entry.get('sha256')) is str and SHA.fullmatch(entry['sha256']),
                'PINNED_VIEWER_RUNTIME_ENTRY_MISSING')
        actual = regular(release / 'dist' / name)
        require(actual.stat().st_size == entry['bytes'] and file_digest(actual) == entry['sha256'],
                'PINNED_VIEWER_RUNTIME_BYTES_CHANGED')
    return {'sameOriginRuntimeFilesVerified': len(VENDOR_FILES)}


def assert_composition(release, overlay, reviewed_root=ROOT, marker=None):
    release, overlay = Path(release), Path(overlay)
    marker = marker or json_file(Path(reviewed_root) / MARKER)
    require(git(release, 'rev-parse', 'HEAD').decode().strip() == BASE_COMMIT
            and git(overlay, 'rev-parse', 'HEAD').decode().strip() == OVERLAY_COMMIT, 'PRESERVED_APPLICATION_REVISION_CHANGED')
    changed = set(git(release, 'diff', '--name-only', BASE_COMMIT).decode().splitlines())
    require(changed <= set(OVERLAY_FILES), 'PROTECTED_APPLICATION_SOURCE_CHANGED')
    require(not git(release, 'diff', '--name-only', '--diff-filter=DT', BASE_COMMIT).strip(), 'PROTECTED_SOURCE_REMOVED_OR_TYPE_CHANGED')
    gallery = verify_gallery_entry(reviewed_root, marker, overlay)
    require(regular(release / GALLERY_FILE).read_bytes() == gallery, 'PUBLISHED_GALLERY_ENTRY_CHANGED')
    for name in OVERLAY_FILES:
        expected_root = Path(reviewed_root) if name == GALLERY_FILE else overlay
        require(file_digest(regular(release / name)) == file_digest(regular(expected_root / name)), 'OWNER_OVERLAY_BYTES_CHANGED')
    # This inventory includes every preserved tracked source outside the old
    # reviewed overlay. It is saved as a nonsecret deployment receipt.
    files = git(release, 'ls-files', '-z').decode().split('\0')
    protected = [{'path': name, 'sha256': file_digest(regular(release / name))}
                 for name in sorted(files) if name and name not in OVERLAY_FILES]
    return {'applicationBase': BASE_COMMIT, 'ownerOverlay': OVERLAY_COMMIT,
            'galleryEntrySha256': digest(gallery),
            'protectedTrackedFiles': len(protected),
            'protectedSourceSetSha256': digest(json.dumps(protected, separators=(',', ':')).encode())}


def compose(release, overlay, package, receipt, reviewed_root=ROOT, marker=None):
    release, overlay, package = Path(release), Path(overlay), Path(package)
    marker = marker or json_file(Path(reviewed_root) / MARKER)
    require(git(release, 'rev-parse', 'HEAD').decode().strip() == BASE_COMMIT
            and git(overlay, 'rev-parse', 'HEAD').decode().strip() == OVERLAY_COMMIT, 'PRESERVED_APPLICATION_REVISION_CHANGED')
    require(not git(release, 'status', '--porcelain').strip(), 'BASE_CHECKOUT_NOT_PRISTINE')
    target = release / PUBLIC_PATH
    require(not target.exists() and not target.is_symlink(), 'EXPERIMENT_PUBLIC_PATH_ALREADY_EXISTS')
    verify_package(package, receipt['files'])
    gallery = verify_gallery_entry(reviewed_root, marker, overlay)
    for name in OVERLAY_FILES:
        original = regular(overlay / name)
        destination = release / name
        require(not destination.is_symlink() and not any(parent.is_symlink() for parent in destination.parents), 'OVERLAY_SYMLINK_REJECTED')
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original, destination)
    (release / GALLERY_FILE).write_bytes(gallery)
    shutil.copytree(package, target)
    return assert_composition(release, overlay, reviewed_root, marker)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def verify_live(root, expected, *, opener=None):
    """GET only the exact public page/files, then verify joined derivative hashes."""
    root = Path(root)
    manifest = verify_package(root, expected)
    expected_by_path = {item['path']: item for item in expected}
    request = opener or urllib.request.build_opener(NoRedirect()).open

    def fetch(relative, update=None):
        require(relative in expected_by_path, 'UNAPPROVED_PUBLIC_READ')
        item = expected_by_path[relative]
        path = '/h100-print-experiment/' + ('' if relative == 'index.html' else relative)
        req = urllib.request.Request(ORIGIN + path, method='GET', headers={'Cache-Control': 'no-cache'})
        hasher, size = hashlib.sha256(), 0
        with request(req, timeout=45) as response:
            require(response.status == 200 and response.geturl() == ORIGIN + path, 'PUBLIC_GET_NOT_EXACT')
            while True:
                data = response.read(min(MIB, item['bytes'] - size + 1))
                if not data:
                    break
                size += len(data)
                require(size <= item['bytes'], 'PUBLIC_GET_SIZE_CHANGED')
                hasher.update(data)
                if update:
                    update(data)
        require(size == item['bytes'] and hasher.hexdigest() == item['sha256'], 'PUBLIC_GET_HASH_CHANGED')

    for name in (*VIEWER_FILES, 'manifest.json'):
        fetch(name)
    for asset in manifest_assets(manifest):
        whole = hashlib.sha256()
        for part in asset.get('parts', [asset]):
            fetch(part['path'], whole.update)
        require(whole.hexdigest() == asset['sha256'], 'PUBLIC_JOINED_MODEL_CHANGED')
    return {'result': 'H100_PRINT_EXPERIMENT_LIVE', 'page': ORIGIN + '/h100-print-experiment/',
        'verifiedExperimentFiles': len(expected), 'joinedDerivativeHashesVerified': True,
        'privateSourcesPublished': False, 'paidGenerationCalls': 0,
        **{flag: False for flag in collect.APPROVALS}}


def derive_local(private_root, cfg, *, root=ROOT, make_root=None):
    """Produce review data from recovered bytes; never manufacture acceptance."""
    private_root = Path(private_root)
    final_path = private_root / 'receipts/result.json'
    final = json_file(final_path)
    require(final.get('state') == 'REVIEW_REQUIRED', 'SUCCESSFUL_RECOVERED_RESULT_REQUIRED')
    planner_resume = None
    gpu_resume = None
    raw_receipts = {}
    if (Path(root) / RESUME).exists():
        for name in PLANNER_RECEIPTS:
            path = regular(private_root / 'receipts' / name)
            require(1 <= path.stat().st_size <= 262144, 'JSON_SIZE_LIMIT')
            raw_receipts[name] = path.read_bytes()
        planner_resume = resumed_planner_evidence(raw_receipts, cfg, root)
    if (Path(root) / GPU_RESUME).exists():
        require(planner_resume is not None, 'GPU_RESUME_REQUIRES_BOTH_PLANNER_ATTEMPTS')
        path = regular(private_root / 'receipts/prepared-job.json')
        require(1 <= path.stat().st_size <= 262144, 'JSON_SIZE_LIMIT')
        raw_receipts['prepared-job.json'] = path.read_bytes()
        gpu_resume = gpu_continuation_evidence(raw_receipts, cfg, root)
    artifacts = {collect.check_artifact(item): item for item in final['artifacts']}
    selected = PUBLIC_BASE | (PUBLIC_MAKE if final.get('makeArtifactsExported') else frozenset())
    paths, evidence = {}, {}
    for name in sorted(selected | EVIDENCE_NAMES):
        path = regular(private_root / name)
        item = artifacts[name]
        require(path.stat().st_size == item['bytes'] and file_digest(path) == item['sha256'], 'RECOVERED_BYTES_CHANGED')
        paths[name] = path
        evidence[name] = collect.validate_file(path, name, cfg)
    metadata = lambda names: [{'name': name, 'bytes': artifacts[name]['bytes'], 'sha256': artifacts[name]['sha256']} for name in sorted(names)]
    result = {'resultSha256': file_digest(final_path), 'assets': metadata(selected),
        'plannerResume': planner_resume, 'gpuResume': gpu_resume,
        'evidenceFiles': metadata(EVIDENCE_NAMES), 'qa': selected_qa(paths, evidence, final, cfg, artifacts),
        'publicationReview': {'accepted': False, 'reviewedAt': None, 'reviewedBy': None,
                             'reviewedAssetSha256': [artifacts[name]['sha256'] for name in sorted(selected)]}}
    if make_root is not None:
        make_root = Path(make_root)
        path = regular(make_root / make_revision.RECEIPT_NAME)
        require(1 <= path.stat().st_size <= make_revision.MAX_JSON, 'LOCAL_MAKE_RECEIPT_SIZE_INVALID')
        raw = path.read_bytes()
        local = make_revision.validate_revision_receipt(raw, cfg)
        parent_marker = {**result, 'executionRunId': local['parent']['executionRunId'],
                         'executionSourceCommit': local['parent']['executionSourceCommit']}
        make_revision.validate_parent(local, final_path.read_bytes(), final, artifacts, parent_marker)
        proof = make_revision.inspect_revision_files(local,
            {name: make_root/name for name in make_revision.FILE_TYPES}, cfg)
        result['qa']['make'] = proof['make']
        result['schemaVersion'] = 2
        result['makeRevision'] = {'revisionId': make_revision.REVISION_ID, 'origin': make_revision.ORIGIN,
                                  'receiptBytes': len(raw), 'receiptSha256': digest(raw)}
        result['assets'] = metadata(PUBLIC_BASE) + [{'name': 'outputs/' + item['name'],
            'bytes': item['bytes'], 'sha256': item['sha256']} for item in local['files']
            if item['name'] in make_revision.MAKE_NAMES]
        result['publicationReview']['reviewedAssetSha256'] = [item['sha256'] for item in result['assets']]
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=('gate', 'runs', 'package', 'compose', 'verify', 'live', 'derive'))
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--package', type=Path)
    parser.add_argument('--receipt', type=Path)
    parser.add_argument('--release', type=Path)
    parser.add_argument('--overlay', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--image-run', type=Path)
    parser.add_argument('--execution-run', type=Path)
    parser.add_argument('--prior-run', type=Path)
    parser.add_argument('--prior-gpu-run', type=Path)
    parser.add_argument('--private-root', type=Path)
    parser.add_argument('--make-root', type=Path)
    args = parser.parse_args()
    try:
        root = args.root.resolve()
        if args.command == 'gate':
            marker = activation_gate(os.environ, root)
            config(root / SOURCE, root / RUN, review_path=root / REVIEW, allow_expired=True)
            if os.environ.get('GITHUB_OUTPUT'):
                with open(os.environ['GITHUB_OUTPUT'], 'a') as stream:
                    for key in ('imageBuildRunId', 'executionRunId'):
                        stream.write(key + '=' + marker[key] + '\n')
                    stream.write('priorExecutionRunId=' + (PRIOR_EXECUTION_RUN if marker['plannerResume'] is not None else '') + '\n')
                    stream.write('priorGpuExecutionRunId=' + (PRIOR_GPU_EXECUTION_RUN if marker['gpuResume'] is not None else '') + '\n')
                    stream.write('imageArtifact=h100-print-image-proof-' + marker['imageSourceCommit'] + '\n')
            result = {'result': 'NEW_REVIEWED_PUBLICATION_ACTIVATION', 'id': EXPERIMENT_ID}
        elif args.command == 'runs':
            marker = activation_gate(os.environ, root)
            validate_workflow_run(json_file(args.image_run), marker, 'image')
            execution_run = json_file(args.execution_run)
            validate_workflow_run(execution_run, marker, 'execution')
            prior_gpu_run = None
            if marker['gpuResume'] is not None:
                require(args.prior_gpu_run is not None, 'PRIOR_GPU_ADMISSION_WORKFLOW_RECEIPT_REQUIRED')
                prior_gpu_run = json_file(args.prior_gpu_run)
                validate_prior_gpu_execution_run(prior_gpu_run, marker, execution_run)
            if marker['plannerResume'] is not None:
                require(args.prior_run is not None, 'PRIOR_FAILED_WORKFLOW_RECEIPT_REQUIRED')
                validate_prior_execution_run(json_file(args.prior_run), marker, prior_gpu_run or execution_run)
            cfg = config(root / SOURCE, root / RUN, review_path=root / REVIEW, allow_expired=True)
            local_revision, _ = load_make_revision(marker, root, cfg)
            if local_revision is not None:
                require(timestamp(execution_run.get('updated_at'))
                        <= timestamp(local_revision['manualReview']['reviewedAt']),
                        'LOCAL_MAKE_REVIEW_MUST_FOLLOW_PARENT_COMPLETION')
            require(verify_image_proof(cfg, root / 'h100-print-image-proof/image-receipt.json', root)
                    == marker['imageReceiptSha256'], 'REVIEWED_IMAGE_RECEIPT_CHANGED')
            result = {'result': 'GENERATION_RUNS_AND_IMAGE_VERIFIED', 'gpuProvisionedByPublication': False}
        elif args.command == 'derive':
            result = derive_local(args.private_root, config(root / SOURCE, root / RUN,
                                  review_path=root / REVIEW, allow_expired=True), root=root, make_root=args.make_root)
        elif args.command == 'package':
            marker = activation_gate(os.environ, root)
            cfg = config(root / SOURCE, root / RUN, review_path=root / REVIEW, allow_expired=True)
            # Recheck proof in the storage step rather than trusting an output flag.
            require(verify_image_proof(cfg, root / 'h100-print-image-proof/image-receipt.json', root)
                    == marker['imageReceiptSha256'], 'REVIEWED_IMAGE_RECEIPT_CHANGED')
            result = build_package(configured_client(os.environ), marker, cfg, args.package, root)
        elif args.command == 'compose':
            result = compose(args.release, args.overlay, args.package, json_file(args.receipt), root)
        elif args.command == 'verify':
            receipt = json_file(args.receipt)
            verify_package(args.package, receipt['files'])
            result = assert_composition(args.release, args.overlay, root)
            result.update(verify_vendor(args.release))
            result['result'] = 'PRESERVED_SOURCE_AND_PUBLIC_BYTES_VERIFIED'
        else:
            result = verify_live(args.package, json_file(args.receipt)['files'])
        if args.output:
            write_json(args.output, result)
        # Derive data can contain selected numerical QA, never private payloads.
        print(json.dumps(result if args.command == 'derive' else {
            key: value for key, value in result.items() if key != 'files'}, ensure_ascii=False, allow_nan=False))
    except Exception as error:
        code = str(error)
        if not isinstance(error, ValueError) or not re.fullmatch(r'[A-Z0-9_]{1,100}', code):
            code = 'PUBLICATION_NOT_VERIFIED'
        print(code, file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == '__main__':
    main()
