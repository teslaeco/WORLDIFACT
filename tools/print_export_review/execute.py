"""Four exact saved exports: read, assess, render, checkpoint; never generate."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.print_cpu import execute as control
from tools.print_generation.decoder_remesh import SOURCE

require, digest = control.require, control.digest
REVISION = 'decoder-export-preview-20261019-v1'
ACTIVATION = ROOT / 'ops/OVERNIGHT_DECODER_PREVIEW_RUN_20261019.json'
JOB_ID = '7ad7715c-b67b-488d-a264-c6af91a7367d'
SCOPE = '4839dd92e1aa49e8c2c2bd3a701ccdc7aa471fb6ddfed41bcf34afe6d587c045'
SOURCE_RUN = '39175914342'
PREFIX = f'jobs/{SCOPE}/{JOB_ID}/'
RESULT_SHA = '80d98cd37cd8db9d5e483377662d0fda751e380b7b0af478ae0772b0c44dbc63'
CLEANUP_SHA = 'd3e586731f0f945924de372f8285e3ffaa3c1a447be19bf36df9e4a8a09f0633'
MAX_RUNTIME = 2400
MAX_RENDER_SECONDS = 1800
VARIANTS = {f'remesh-{variant}-{appearance}': {'variant': variant, 'appearance': appearance}
    for variant in ('project-0', 'project-03') for appearance in ('neutral', 'pbr')}
# These are the actual, independently downloaded/checksummed run 39175914342 bytes.
INPUTS = {
    'project-0/geometry.glb': (34474504, 'ae5aa4c35720ba56e98c48eee041dfe9de0bba3b430622c83a2b4952905cc4bd'),
    'project-0/geometry-report.json': (2029, 'a35ddad12d9ecf68b8f8141c95bcd240a7f67e63308c4aaa3e0e527aa8728d4c'),
    'project-0/pbr.glb': (233147448, '745991582c8ef81cf7d067fc314232306c3db26046073b87ec89da583bf2fcf5'),
    'project-0/texture-report.json': (1944, '48f911a08b2379b309b64003e323075117dc6d29ed3f20993a94a34cb74da2c7'),
    'project-03/geometry.glb': (33756340, '8fff58e1ab8e98e3eb65cbb7716480d3593dac26da1887dc12f1e3e87a82fa58'),
    'project-03/geometry-report.json': (2033, 'e118e5a98b90ba690e3d6d15e5092ffe9c5fa01daf6892d257be5a5286453b0a'),
    'project-03/pbr.glb': (241299656, 'c5f1e941ca0d8c5f525d81cbae784acb83da5407caf328017875531ac349af57'),
    'project-03/texture-report.json': (1945, 'bc727f3bed2fcd2e25c0dff3eb2286fea910334718d4ea97dc3b2b1affeb52fc'),
}
CODE_PATHS = (*control.CODE_PATHS, 'tools/print_generation/decoder_remesh.py',
    'tools/print_generation/review_outputs.py', 'tools/print_generation/render_review.py',
    'tools/print_export_review/execute.py', '.github/workflows/overnight-decoder-preview.yml')
PNG_NAMES = ('make_front.png', 'make_three_quarter.png', 'make_back.png')


def canonical_sha(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
        ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def descriptor(relative):
    size, sha = INPUTS[relative]
    return {'key': PREFIX + relative, 'bytes': size, 'sha256': sha,
        'mime': 'model/gltf-binary' if relative.endswith('.glb') else 'application/json'}


def validate_source(result, cleanup):
    require(type(cleanup) is dict and cleanup.get('deleted') is True and cleanup.get('githubRunId') == SOURCE_RUN
        and cleanup.get('jobId') == JOB_ID and cleanup.get('scope') == SCOPE, 'CURRENT_RUN_GPU_CLEANUP_REQUIRED')
    require(canonical_sha(cleanup) == CLEANUP_SHA, 'CLEANUP_EVIDENCE_CHANGED')
    require(type(result) is dict and result.get('jobId') == JOB_ID and result.get('scope') == SCOPE
        and result.get('source') == SOURCE and result.get('state') == 'QUALIFICATION_REVIEW_REQUIRED'
        and result.get('purpose') == 'SAME_DECODER_REMESH_QUALIFICATION'
        and result.get('inferenceAttempts') == 0 and result.get('printReady') is False
        and result.get('productionEnabled') is False and result.get('visualAccepted') is False,
        'EXACT_SAVED_EXPORT_RESULT_REQUIRED')
    require(canonical_sha(result) == RESULT_SHA, 'SOURCE_TERMINAL_RECEIPT_CHANGED')
    items = result.get('artifacts', [])
    require(type(items) is list and len(items) == 14 and len({x['key'] for x in items}) == 14,
        'COMPLETE_UNIQUE_TERMINAL_INVENTORY_REQUIRED')
    for relative in INPUTS:
        require(descriptor(relative) in items, 'SOURCE_EXPORT_INVENTORY_CHANGED')


def activation_template(review_directory):
    review = Path(review_directory)
    result = json.loads((review / 'result.json').read_text())
    cleanup = json.loads((review / 'independent-cleanup.json').read_text())
    validate_source(result, cleanup)
    manifest = json.loads((review / 'verified-manifest.json').read_text())
    require(manifest.get('jobId') == JOB_ID and manifest.get('scope') == SCOPE and manifest.get('source') == SOURCE
        and manifest.get('cleanup') == cleanup and manifest.get('independentCleanupPresent') is True
        and manifest.get('missingCheckpoints') == [], 'VERIFIED_SOURCE_COLLECTION_REQUIRED')
    for relative in INPUTS:
        matches = [item for item in manifest['artifacts'] if item.get('key') == PREFIX + relative]
        require(len(matches) == 1 and matches[0].get('actualBytesVerified') is True
            and all(matches[0].get(key) == value for key, value in descriptor(relative).items()),
            'SOURCE_EXPORT_NOT_PREVIOUSLY_VERIFIED')
    return {'id': REVISION, 'cpuOnly': True, 'sourceJobId': JOB_ID, 'sourceScope': SCOPE,
        'sourceRunId': SOURCE_RUN, 'sourceSha256': control.SOURCE_SHA, 'sourceDecoderSha256': SOURCE['decoder']['sha256'],
        'sourceResultCanonicalSha256': RESULT_SHA, 'sourceCleanupCanonicalSha256': CLEANUP_SHA,
        'inputs': {name: descriptor(name) for name in INPUTS}, 'variants': VARIANTS,
        'deadlineUnix': control.DEADLINE, 'maxRuntimeSeconds': MAX_RUNTIME, 'maxConcurrentCpuJobs': 2,
        'codeSha256': {name: digest(ROOT / name) for name in CODE_PATHS},
        'normalizedCoordinatesUnscaled': True, 'printReady': False, 'gpuRequestsAllowed': False,
        'newAiInference': False, 'geometryModificationAllowed': False}


def validate_configuration(cfg, *, now=None, code_hashes=None):
    now = time.time() if now is None else now
    require(type(cfg) is dict and cfg.get('id') == REVISION and cfg.get('cpuOnly') is True,
        'EXACT_EXPORT_CPU_REVISION_REQUIRED')
    require(cfg.get('sourceJobId') == JOB_ID and cfg.get('sourceScope') == SCOPE and cfg.get('sourceRunId') == SOURCE_RUN
        and cfg.get('sourceSha256') == control.SOURCE_SHA and cfg.get('sourceDecoderSha256') == SOURCE['decoder']['sha256']
        and cfg.get('sourceResultCanonicalSha256') == RESULT_SHA and cfg.get('sourceCleanupCanonicalSha256') == CLEANUP_SHA,
        'EXACT_VERIFIED_EXPORT_SOURCE_REQUIRED')
    require(cfg.get('inputs') == {name: descriptor(name) for name in INPUTS} and cfg.get('variants') == VARIANTS,
        'EXACT_FOUR_EXPORTS_REQUIRED')
    require(cfg.get('normalizedCoordinatesUnscaled') is True and all(cfg.get(name) is False for name in
        ('printReady', 'gpuRequestsAllowed', 'newAiInference', 'geometryModificationAllowed')), 'READ_ONLY_UNSCALED_TEST_POLICY_REQUIRED')
    require(cfg.get('deadlineUnix') == control.DEADLINE and cfg.get('maxRuntimeSeconds') == MAX_RUNTIME
        and cfg.get('maxConcurrentCpuJobs') == 2, 'CPU_BOUNDS_CHANGED')
    require(now + MAX_RUNTIME + 300 <= control.DEADLINE, 'INSUFFICIENT_TIME_BEFORE_OWNER_DEADLINE')
    expected = code_hashes if code_hashes is not None else {name: digest(ROOT / name) for name in CODE_PATHS}
    require(set(expected) == set(CODE_PATHS) and cfg.get('codeSha256') == expected, 'CPU_CODE_CHANGED_AFTER_ACTIVATION')
    return cfg


def selected_inputs(variant_id):
    parameters = VARIANTS[variant_id]
    variant = parameters['variant']
    names = {'make.glb': variant + ('/geometry.glb' if parameters['appearance'] == 'neutral' else '/pbr.glb'),
        'geometry-report.json': variant + '/geometry-report.json'}
    if parameters['appearance'] == 'pbr': names['texture-report.json'] = variant + '/texture-report.json'
    return names


def remote_source(store, variant_id):
    result = control.read_json(store, PREFIX + 'result.json')
    cleanup = control.read_json(store, PREFIX + 'independent-cleanup/' + SOURCE_RUN + '.json')
    validate_source(result, cleanup)
    checkpoints = {}
    for relative in selected_inputs(variant_id).values():
        checkpoint = control.read_json(store, PREFIX + 'checkpoints/' + relative + '.json')
        require(type(checkpoint) is dict and checkpoint.get('jobId') == JOB_ID
            and checkpoint.get('sourceDecoderSha256') == SOURCE['decoder']['sha256']
            and checkpoint.get('artifact') == descriptor(relative), 'SOURCE_CHECKPOINT_IDENTITY_CHANGED')
        checkpoints[relative] = checkpoint
    return result, cleanup, checkpoints


def assess(inputs, output, parameters, end, evidence):
    command = [sys.executable, str(ROOT / 'tools/print_generation/review_outputs.py'),
        '--source-glb', str(inputs / 'make.glb'), '--geometry-report', str(inputs / 'geometry-report.json'),
        '--appearance', parameters['appearance'], '--variant', parameters['variant'], '--output-dir', str(output)]
    if parameters['appearance'] == 'pbr': command += ['--texture-report', str(inputs / 'texture-report.json')]
    try:
        control.run_command(command, root=inputs, log_name='assessment.log', end=end, timeout=600)
    finally:
        # A failed parser/assessment still leaves the exact input checkpoint intact.
        evidence.phase(inputs, 'assessment-log')
        evidence.phase(output, 'assessment')
    return json.loads((output / 'test-qa.json').read_text())


def validate_review(directory, parameters, expected):
    qa = json.loads((directory / 'test-qa.json').read_text())
    require(qa.get('kind') == 'TEST' and qa.get('appearance') == parameters['appearance'] and qa.get('variant') == parameters['variant']
        and qa.get('sourceGlbSha256') == expected['sha256'] and qa.get('sourceGlbBytes') == expected['bytes']
        and qa.get('sourceDecoderSha256') == SOURCE['decoder']['sha256'] and qa.get('sourceOriginalPreserved') is True
        and qa.get('coordinateSystem') == 'GLTF_Y_UP_NORMALIZED_NO_PHYSICAL_PRINT_SCALE'
        and qa.get('geometryModified') is False and qa.get('geometryRegenerated') is False
        and qa.get('sliceCompleted') is False and qa.get('printReady') is False and qa.get('visualAccepted') is False,
        'EXACT_UNSCALED_TEST_REPORT_REQUIRED')
    require(qa.get('status') in ('UNSLICED', 'FAILED_GEOMETRY') and type(qa.get('topologyPassed')) is bool
        and qa['status'] == ('UNSLICED' if qa['topologyPassed'] else 'FAILED_GEOMETRY'), 'TEST_TOPOLOGY_STATUS_CHANGED')
    require(digest(directory / 'make.glb') == expected['sha256'] and (directory / 'make.glb').stat().st_size == expected['bytes'],
        'EXPORTED_SOURCE_BYTES_CHANGED')
    return qa


def render(directory, parameters, expected, end, evidence):
    try:
        control.run_command(['blender', '--background', '--threads', '2', '--factory-startup', '--disable-autoexec',
            '--python-exit-code', '3', '--python', str(ROOT / 'tools/print_generation/render_review.py'), '--', str(directory)],
            root=directory, log_name='blender.log', end=end, timeout=MAX_RENDER_SECONDS)
    finally:
        evidence.phase(directory, 'render-files')
    qa = validate_review(directory, parameters, expected)
    receipt = json.loads((directory / 'visual-result.json').read_text())
    require(receipt.get('sourceGlbSha256') == expected['sha256'] and receipt.get('appearance') == parameters['appearance']
        and receipt.get('variant') == parameters['variant'] and receipt.get('renderCompleted') is True
        and receipt.get('geometryRegenerated') is False and receipt.get('geometryModified') is False
        and receipt.get('sourceBytesUnchanged') is True and receipt.get('printReady') is False
        and receipt.get('textureStatus') == qa.get('textureStatus') and receipt.get('matchesNeutralGeometry') == qa.get('matchesNeutralGeometry')
        and receipt.get('engine') == 'CYCLES' and receipt.get('device') == 'CPU' and receipt.get('denoising') is False,
        'EXACT_ACTUAL_RENDER_RECEIPT_REQUIRED')
    require(type(receipt.get('files')) is list and len(receipt['files']) == 3, 'THREE_ACTUAL_RENDER_FILES_REQUIRED')
    for name in PNG_NAMES:
        control.inspect_png(directory / name, dimensions=(768, 960))
        require({'key': name, 'bytes': (directory / name).stat().st_size, 'sha256': digest(directory / name), 'mime': 'image/png'}
            in receipt['files'], 'ACTUAL_RENDER_FILE_IDENTITY_CHANGED')
    return receipt


def execute(variant_id):
    require(variant_id in VARIANTS, 'UNKNOWN_EXPORT_VARIANT')
    require(os.environ.get('GITHUB_REPOSITORY') == 'teslaeco/WORLDIFACT' and os.environ.get('GITHUB_RUN_ATTEMPT') == '1'
        and os.environ.get('GITHUB_REF') == 'refs/heads/codex/robot-four-view-adapter'
        and os.environ.get('GITHUB_EVENT_NAME') == 'push', 'FIRST_REVIEWED_REPOSITORY_RUN_REQUIRED')
    cfg = validate_configuration(json.loads(ACTIVATION.read_text()))
    public_key = json.loads((ROOT / 'ops/ROBOT_FRONT_PRINT_RUN_20261018.json').read_text())['recipientPublicKeyPem']
    store = control.S3Store.from_env()
    result, cleanup, checkpoints = remote_source(store, variant_id)
    prefix = PREFIX + 'manufacturing/' + REVISION + '/' + variant_id + '/'
    parameters = VARIANTS[variant_id]
    chosen = selected_inputs(variant_id)
    source_item = descriptor(chosen['make.glb'])
    require(store.create_json(prefix + 'claim.json', {'id': variant_id, 'revision': REVISION,
        'sourceGlbSha256': source_item['sha256'], 'sourceRunId': SOURCE_RUN,
        'githubRunId': os.environ['GITHUB_RUN_ID'], 'githubSha': os.environ['GITHUB_SHA'],
        'cpuOnly': True, 'deadlineUnix': control.DEADLINE}), 'EXPORT_REVIEW_ALREADY_CLAIMED')
    started = time.monotonic(); end = started + MAX_RUNTIME - 120
    evidence = control.EvidenceStore(store, prefix)
    failures, qa, visual = [], {}, {}
    receipt = {'id': variant_id, 'variantId': variant_id, 'revision': REVISION, 'kind': 'TEST',
        'sourceSha256': control.SOURCE_SHA, 'sourceGlbSha256': source_item['sha256'], 'sourceGlbBytes': source_item['bytes'],
        'sourceDecoderSha256': SOURCE['decoder']['sha256'], 'sourceRunId': SOURCE_RUN,
        'sourceResultCanonicalSha256': RESULT_SHA, 'sourceCleanupCanonicalSha256': CLEANUP_SHA,
        'cpuOnly': True, 'gpuRequests': 0, 'newAiInference': False, 'geometryRegenerated': False,
        'geometryModified': False, 'normalizedCoordinatesUnscaled': True, 'sliceCompleted': False,
        'printReady': False, 'physicalPrintVerified': False, 'parameters': parameters,
        'githubRunId': os.environ['GITHUB_RUN_ID'], 'githubSha': os.environ['GITHUB_SHA'], 'codeSha256': cfg['codeSha256']}
    delivery = ROOT / 'overnight-decoder-preview-delivery' / variant_id
    with tempfile.TemporaryDirectory(prefix='saved-export-preview-') as temporary:
        root = Path(temporary); inputs = root / 'inputs'; inputs.mkdir(); output = root / 'final'
        try:
            for name, value in [('source-result.json', result), ('source-cleanup.json', cleanup), ('source-checkpoints.json', checkpoints)]:
                (inputs / name).write_text(json.dumps(value, indent=2) + '\n')
            evidence.phase(inputs, 'source-receipts')
            for name, relative in chosen.items():
                control.download(store.client, store.bucket, descriptor(relative), inputs / name)
                evidence.phase(inputs, 'download-' + name)
            assess(inputs, output, parameters, end, evidence)
            qa = validate_review(output, parameters, source_item)
            visual = render(output, parameters, source_item, end, evidence)
            require(digest(inputs / 'make.glb') == source_item['sha256'], 'ORIGINAL_SOURCE_MODIFIED')
        except Exception as error:
            # Never print SDK exceptions, object keys, signed URLs or material bytes.
            failures.append({'stage': 'read-assess-render', 'errorType': type(error).__name__})
        finally:
            input_files = evidence.phase(inputs, 'final', strict=False)
            files = evidence.phase(output, 'final', strict=False) if output.exists() else {}
            if evidence.errors: failures.append({'stage': 'preservation', 'errorType': 'IncompleteDurableFiles'})
            receipt.update(finalFiles=files, inputFiles=input_files, files=list(evidence.items.values()),
                persistedBytes=evidence.total, attemptedStorageBytes=evidence.reserved_total, preservationErrors=evidence.errors,
                failures=failures, sourceUnchanged=(inputs / 'make.glb').is_file() and digest(inputs / 'make.glb') == source_item['sha256'],
                status=qa.get('status', 'UNASSESSED'), topologyPassed=qa.get('topologyPassed', False),
                textureStatus=qa.get('textureStatus'), matchesNeutralGeometry=qa.get('matchesNeutralGeometry'),
                renderCompleted=visual.get('renderCompleted', False), elapsedSeconds=round(time.monotonic() - started, 3),
                state='COMPLETED_REVIEW_REQUIRED' if not failures and visual.get('renderCompleted') else 'PARTIAL_REVIEW_REQUIRED')
            require(store.create_json(prefix + 'result.json', receipt), 'EXPORT_PREVIEW_RESULT_ALREADY_EXISTS')
            if output.exists(): control.make_delivery(output, receipt, public_key, delivery)
            else:
                delivery.mkdir(parents=True, exist_ok=True)
                control.seal(json.dumps(receipt, indent=2).encode(), public_key, delivery / 'result.json.sealed')
            print(json.dumps({key: receipt[key] for key in ('id', 'state', 'status', 'renderCompleted', 'textureStatus', 'failures', 'elapsedSeconds', 'printReady')}))
        require(not failures and receipt['renderCompleted'], 'EXPORT_PREVIEW_EVIDENCE_INCOMPLETE')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--variant', choices=sorted(VARIANTS))
    parser.add_argument('--activation-template', type=Path, metavar='VERIFIED_REVIEW_DIRECTORY')
    args = parser.parse_args()
    if args.activation_template:
        print(json.dumps(activation_template(args.activation_template), indent=2))
    else:
        require(args.variant is not None, 'VARIANT_REQUIRED')
        execute(args.variant)


if __name__ == '__main__':
    main()
