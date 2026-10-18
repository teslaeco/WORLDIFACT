"""Read and encrypt bounded same-decoder outputs after owned GPU cleanup.

This collector has no provider or storage mutation path. Detailed manifests,
object keys and model files are encrypted; the plaintext summary contains only
counts, statuses and encrypted delivery sizes. Partial checkpoints are useful
evidence and never become a printing approval.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools/runpod_worker'))
from storage import S3Store, MAX_ARTIFACT, digest
from tools.print_generation.decoder_remesh import SOURCE, validate_spec
from tools.print_ops.execute_remesh import SPEC, prefix
from tools.runpod_h100_print.collect import download
from tools.runpod_h100_print.prepare_four_view_masks import seal

RECIPIENT = ROOT / 'ops/ROBOT_FRONT_PRINT_RUN_20261018.json'
OUT = ROOT / 'overnight-remesh-delivery'
MIB = 1024 * 1024
MAX_GROUP_BYTES = 500 * MIB
MAX_TOTAL_BYTES = 2 * 1024**3
MAX_JSON_BYTES = 262144
SEAL_OVERHEAD_RESERVE = 8192
VARIANTS = ('project-0', 'project-03')
GROUPS = ('review', 'project-0-raw', 'project-0-geometry', 'project-0-pbr',
          'project-03-raw', 'project-03-geometry', 'project-03-pbr')
FILES = {
    'source-verified.json': ('review', 'application/json', MAX_JSON_BYTES),
    'gpu.json': ('review', 'application/json', MAX_JSON_BYTES),
}
for variant in VARIANTS:
    FILES.update({
        f'{variant}/remeshed.npz': (variant + '-raw', 'application/octet-stream', MAX_ARTIFACT),
        f'{variant}/simplified.npz': (variant + '-geometry', 'application/octet-stream', MAX_ARTIFACT),
        f'{variant}/geometry.glb': (variant + '-geometry', 'model/gltf-binary', MAX_ARTIFACT),
        f'{variant}/geometry-report.json': ('review', 'application/json', MAX_JSON_BYTES),
        f'{variant}/pbr.glb': (variant + '-pbr', 'model/gltf-binary', MAX_ARTIFACT),
        f'{variant}/texture-report.json': ('review', 'application/json', MAX_JSON_BYTES),
    })
DIRECT_FILES = ('result.json', 'failure.json', 'operator-execution.json',
    'operator-run-claim.json', 'operator-dispatch-claim.json', 'operator-endpoint.json',
    'operator-provider-job.json', 'operator-cleanup.json', 'independent-cleanup.json')


class CollectionError(ValueError):
    pass


def require(value, code):
    if not value:
        raise CollectionError(code)


def read_json(store, key):
    raw = store.read(key, MAX_JSON_BYTES)
    if raw is None:
        return None
    require(type(raw) is bytes and 0 < len(raw) <= MAX_JSON_BYTES, 'INVALID_PRIVATE_JSON_LENGTH')
    try:
        value = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise CollectionError('INVALID_PRIVATE_JSON') from None
    require(type(value) is dict, 'INVALID_PRIVATE_JSON_OBJECT')
    return value


def checked_checkpoint(spec, relative, checkpoint):
    require(relative in FILES, 'UNAPPROVED_REMESH_FILE')
    require(type(checkpoint) is dict and checkpoint.get('jobId') == spec['jobId']
            and checkpoint.get('sourceDecoderSha256') == SOURCE['decoder']['sha256'],
            'CHECKPOINT_SOURCE_OR_JOB_CHANGED')
    item = checkpoint.get('artifact')
    group, mime, limit = FILES[relative]
    require(type(item) is dict and set(item) == {'key', 'bytes', 'sha256', 'mime'}
            and item.get('key') == prefix(spec) + relative
            and type(item.get('bytes')) is int and 0 < item['bytes'] <= limit
            and isinstance(item.get('sha256'), str)
            and re.fullmatch(r'[a-f0-9]{64}', item['sha256'])
            and item.get('mime') == mime, 'CHECKPOINT_ARTIFACT_CHANGED')
    return item, group


def check_terminal(name, value, spec):
    if name in ('result.json', 'failure.json', 'operator-execution.json',
                'operator-run-claim.json', 'operator-endpoint.json'):
        require(value.get('jobId') == spec['jobId'] and value.get('scope') == spec['scope'],
                'PRIVATE_RECEIPT_IDENTITY_CHANGED')
    if name in ('result.json', 'failure.json'):
        require(value.get('inferenceAttempts') == 0 and value.get('printReady') is False
                and value.get('productionEnabled') is False, 'UNEXPECTED_REMESH_APPROVAL')
        expected = 'QUALIFICATION_REVIEW_REQUIRED' if name == 'result.json' else 'FAILED_RECONCILE_PARTIAL_OUTPUTS'
        require(value.get('state') == expected, 'INVALID_TERMINAL_REMESH_STATE')
        if name == 'result.json':
            require(value.get('purpose') == 'SAME_DECODER_REMESH_QUALIFICATION'
                    and value.get('source') == SOURCE, 'TERMINAL_REMESH_SOURCE_CHANGED')


def collect(store, spec, public_pem, out, expected_run_id=None):
    validate_spec(spec)
    out = Path(out)
    p = prefix(spec)
    if expected_run_id is not None:
        require(isinstance(expected_run_id, str) and re.fullmatch(r'[1-9][0-9]{0,24}', expected_run_id),
                'CURRENT_WORKFLOW_ID_REQUIRED')
    cleanup_name = ('independent-cleanup/' + expected_run_id + '.json'
                    if expected_run_id is not None else 'independent-cleanup.json')
    independent = read_json(store, p + cleanup_name)
    operator_cleanup = read_json(store, p + 'operator-cleanup.json')
    cleanup = independent if independent is not None else operator_cleanup
    if expected_run_id is not None:
        require(isinstance(independent, dict) and independent.get('githubRunId') == expected_run_id
                and independent.get('jobId') == spec['jobId'] and independent.get('scope') == spec['scope'],
                'CURRENT_RUN_INDEPENDENT_CLEANUP_REQUIRED')
    require(type(cleanup) is dict and cleanup.get('deleted') is True,
            'GPU_CLEANUP_REQUIRED_BEFORE_COLLECTION')
    require(not out.exists() and not out.is_symlink(), 'DELIVERY_DIRECTORY_ALREADY_EXISTS')
    out.mkdir(parents=True, mode=0o700)
    for group in GROUPS:
        (out / group).mkdir(mode=0o700)
    group_bytes = {group: 0 for group in GROUPS}
    group_counts = {group: 0 for group in GROUPS}

    def encrypt(raw, group, filename):
        require(group in GROUPS and '/' not in filename and '\\' not in filename
                and filename.endswith('.sealed'), 'INVALID_DELIVERY_FILENAME')
        require(group_bytes[group] + len(raw) + SEAL_OVERHEAD_RESERVE <= MAX_GROUP_BYTES,
                'ENCRYPTED_DELIVERY_GROUP_LIMIT')
        path = out / group / filename
        seal(raw, public_pem, path)
        size = path.stat().st_size
        require(group_bytes[group] + size <= MAX_GROUP_BYTES, 'ENCRYPTED_DELIVERY_GROUP_LIMIT')
        group_bytes[group] += size
        group_counts[group] += 1
        return {'relativePath': group + '/' + filename, 'bytes': size, 'sha256': digest(path)}

    report = {'jobId': spec['jobId'], 'scope': spec['scope'], 'source': SOURCE,
              'cleanup': cleanup, 'independentCleanupPresent': independent is not None,
              'artifacts': [], 'privateReceipts': [], 'missingCheckpoints': [],
              'printReady': False, 'productionEnabled': False, 'inferenceAttempts': 0}
    terminal = {}
    for name in DIRECT_FILES:
        value = independent if name == 'independent-cleanup.json' else read_json(store, p + name)
        if value is None:
            continue
        check_terminal(name, value, spec)
        terminal[name] = value
        raw = (json.dumps(value, sort_keys=True, indent=2) + '\n').encode()
        delivery = encrypt(raw, 'review', name + '.sealed')
        report['privateReceipts'].append({'name': name, 'delivery': delivery})

    total = 0
    with tempfile.TemporaryDirectory(prefix='private-remesh-collection-') as temp:
        for relative in sorted(FILES):
            checkpoint = read_json(store, p + 'checkpoints/' + relative + '.json')
            if checkpoint is None:
                report['missingCheckpoints'].append(relative)
                continue
            item, group = checked_checkpoint(spec, relative, checkpoint)
            total += item['bytes']
            require(total <= MAX_TOTAL_BYTES, 'TOTAL_PRIVATE_DELIVERY_LIMIT')
            require(group_bytes[group] + item['bytes'] + SEAL_OVERHEAD_RESERVE <= MAX_GROUP_BYTES,
                    'ENCRYPTED_DELIVERY_GROUP_LIMIT')
            path = Path(temp) / relative
            download(store.client, store.bucket, item, path)
            require(digest(path) == item['sha256'], 'INDEPENDENT_ARTIFACT_HASH_FAILED')
            delivery = encrypt(path.read_bytes(), group, relative.replace('/', '__') + '.sealed')
            report['artifacts'].append({**item, 'actualBytesVerified': True, 'delivery': delivery})
            path.unlink()
    report['verifiedBytes'] = total
    encrypt((json.dumps(report, sort_keys=True, indent=2) + '\n').encode(),
            'review', 'verified-manifest.json.sealed')
    verified_names = {item['key'][len(p):] for item in report['artifacts']}
    complete_geometry = [variant for variant in VARIANTS if all(
        variant + '/' + name in verified_names for name in ('remeshed.npz', 'simplified.npz',
                                                            'geometry.glb', 'geometry-report.json'))]
    summary = {'state': 'PRIVATE_REMESH_CHECKPOINTS_VERIFIED' if report['artifacts'] else 'NO_REMESH_CHECKPOINTS_AVAILABLE',
        'jobId': spec['jobId'], 'artifactCount': len(report['artifacts']), 'verifiedBytes': total,
        'finalResultPresent': 'result.json' in terminal, 'failureResultPresent': 'failure.json' in terminal,
        'completeGeometryVariants': complete_geometry, 'cleanupConfirmed': True,
        'independentCleanupPresent': independent is not None, 'inferenceAttempts': 0,
        'printReady': False, 'productionEnabled': False,
        'groups': {group: {'files': group_counts[group], 'encryptedBytes': group_bytes[group]}
                   for group in GROUPS}}
    (out / 'review' / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    return summary


def main():
    spec = json.loads(SPEC.read_bytes())
    recipient = json.loads(RECIPIENT.read_bytes())['recipientPublicKeyPem']
    require(os.environ.get('GITHUB_RUN_ID'), 'CURRENT_WORKFLOW_ID_REQUIRED')
    summary = collect(S3Store.from_env(), spec, recipient, OUT, os.environ['GITHUB_RUN_ID'])
    print(json.dumps(summary))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        reason = str(error) if isinstance(error, CollectionError) and re.fullmatch(r'[A-Z0-9_]{1,100}', str(error)) else type(error).__name__
        print(json.dumps({'state': 'PRIVATE_COLLECTION_INCOMPLETE', 'reason': reason,
                          'printReady': False, 'durableSourceObjectsUnchanged': True}))
        raise SystemExit(1) from None
