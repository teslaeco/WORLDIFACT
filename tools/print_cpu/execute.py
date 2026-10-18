"""One bounded CPU candidate: immutable checkpoints, real slice/render, no GPU API."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools/runpod_worker'))
from storage import S3Store, digest
from tools.print_cpu.process_group import run_bounded
from tools.runpod_h100_print.collect import download, inspect_png
from tools.runpod_h100_print.prepare_four_view_masks import seal
from tools.runpod_h100_print.slice_front_print import PROFILE, gcode_metrics

ACTIVATION = ROOT / 'ops/OVERNIGHT_FDM_CPU_RUN_20261019.json'
SOURCE_PREFIX = 'jobs/e80449858e15a35a78db978aad3d442f7c7c596a73c488e2631acfeaaa9c3e2d/d64ab0c5-d386-4ac4-8171-18d5b4d13d48/'
SOURCE_SHA = 'a3c41ef62a160415de67458b0015a76350a1d58bab9d6880589bd039dd6377e5'
SOURCE_BYTES = 195601732
REVISION = 'overnight-fdm-20261019-v1'
DEADLINE = 1792378800
MAX_RUNTIME = 3600
MAX_STORAGE = 2 * 1024**3
VARIANTS = {
    'robot-core-detail-200': {'backingMm': .35, 'handBackingMm': .7, 'scaleFactor': 1.0},
    'robot-core-strong-240': {'backingMm': .55, 'handBackingMm': .9, 'scaleFactor': 1.2},
}
CODE_PATHS = (
    'tools/print_cpu/execute.py', 'tools/print_cpu/neutral_glb.py', 'tools/print_cpu/render.py',
    'tools/print_cpu/verify_exports.py', 'tools/print_cpu/process_group.py', 'tools/print_overnight/section_core.py',
    'tools/print_audit/audit.py', 'tools/print_audit/robot_front_fdm_detail135_profile.json',
    'tools/runpod_worker/print_artifacts.py', 'tools/runpod_worker/storage.py',
    'tools/runpod_h100_print/collect.py', 'tools/runpod_h100_print/prepare_four_view_masks.py',
    'tools/runpod_h100_print/slice_front_print.py',
    'tools/print_toolpath/audit.py', '.github/workflows/overnight-fdm-cpu.yml',
    'ops/ROBOT_FRONT_PRINT_RUN_20261018.json',
)


def require(value, code):
    if not value:
        raise ValueError(code)


def read_json(store, key):
    raw = store.read(key, 262144)
    return None if raw is None else json.loads(raw)


def activation_template():
    return {'id': REVISION, 'cpuOnly': True, 'sourceSha256': SOURCE_SHA, 'sourceBytes': SOURCE_BYTES,
        'deadlineUnix': DEADLINE, 'maxRuntimeSeconds': MAX_RUNTIME, 'maxRefinementPasses': 2,
        'variants': VARIANTS, 'codeSha256': {name: digest(ROOT / name) for name in CODE_PATHS},
        'printReady': False, 'gpuRequestsAllowed': False}


def validate_configuration(cfg, *, now=None, code_hashes=None):
    now = time.time() if now is None else now
    require(type(cfg) is dict and cfg.get('id') == REVISION and cfg.get('cpuOnly') is True, 'EXACT_CPU_REVISION_REQUIRED')
    require(cfg.get('sourceSha256') == SOURCE_SHA and cfg.get('sourceBytes') == SOURCE_BYTES, 'SOURCE_IDENTITY_CHANGED')
    require(cfg.get('variants') == VARIANTS and cfg.get('maxRefinementPasses') == 2, 'UNREVIEWED_CPU_VARIANTS')
    require(cfg.get('printReady') is False and cfg.get('gpuRequestsAllowed') is False, 'CPU_APPROVAL_OR_GPU_CHANGED')
    require(cfg.get('deadlineUnix') == DEADLINE and cfg.get('maxRuntimeSeconds') == MAX_RUNTIME, 'CPU_BOUNDS_CHANGED')
    require(now + MAX_RUNTIME + 300 <= DEADLINE, 'INSUFFICIENT_TIME_BEFORE_OWNER_DEADLINE')
    expected = code_hashes if code_hashes is not None else {name: digest(ROOT / name) for name in CODE_PATHS}
    require(set(expected) == set(CODE_PATHS) and cfg.get('codeSha256') == expected, 'CPU_CODE_CHANGED_AFTER_ACTIVATION')
    return cfg


class EvidenceStore:
    """Content-addressed, write-once files; every phase keeps immutable receipts."""
    def __init__(self, store, prefix):
        self.store, self.prefix = store, prefix
        self.items = {}
        self.attempted = set()
        self.errors = []
        self.latest = {}
        self.total = 0
        self.reserved_total = 0

    def preserve(self, path):
        require(path.is_file() and not path.is_symlink() and re.fullmatch(r'[A-Za-z0-9_.-]+', path.name), 'UNSAFE_CPU_FILE')
        size, sha = path.stat().st_size, digest(path)
        require(0 < size <= 256 * 1024**2, 'CPU_ARTIFACT_SIZE_LIMIT')
        identity = (sha, path.name)
        if identity not in self.items:
            require(identity not in self.attempted, 'CPU_UPLOAD_PREVIOUSLY_UNKNOWN_NO_RETRY')
            require(self.reserved_total + size <= MAX_STORAGE, 'CPU_TOTAL_STORAGE_LIMIT')
            mime = {'.json': 'application/json', '.png': 'image/png', '.glb': 'model/gltf-binary', '.stl': 'model/stl', '.3mf': 'model/3mf'}.get(path.suffix, 'application/octet-stream')
            self.attempted.add(identity)
            self.reserved_total += size
            item = self.store.put_file(self.prefix + 'objects/' + sha + '/' + path.name, path, mime)
            require(item['sha256'] == sha and item['bytes'] == size, 'CPU_PRESERVE_IDENTITY_MISMATCH')
            self.items[identity] = item
            self.total += size
        self.latest[(path.parent.name, path.name)] = self.items[identity]
        return self.items[identity]

    def phase(self, directory, name, *, strict=True):
        files, errors = {}, []
        if directory.exists():
            for path in sorted(directory.iterdir()):
                if path.is_file() and not path.name.endswith('.tmp') and path.stat().st_size:
                    try:
                        files[path.name] = self.preserve(path)
                    except Exception as error:
                        errors.append({'file': path.name, 'errorType': type(error).__name__})
        self.errors.extend({'candidate': directory.name, 'phase': name, **error} for error in errors)
        checkpoint = {'candidate': directory.name, 'phase': name, 'sourceSha256': SOURCE_SHA,
            'cpuOnly': True, 'printReady': False, 'files': files, 'preservationErrors': errors}
        require(self.store.create_json(self.prefix + 'checkpoints/' + directory.name + '/' + name + '.json', checkpoint), 'CPU_PHASE_ALREADY_EXISTS')
        if strict:
            require(not errors, 'CPU_PHASE_PRESERVATION_INCOMPLETE')
        return files


def run_command(command, *, root, log_name, end, timeout, allowed=(0,)):
    remaining = int(end - time.monotonic())
    require(remaining >= 30, 'CPU_RUNTIME_EXHAUSTED')
    root.mkdir(parents=True, exist_ok=True)
    with (root / log_name).open('w') as log:
        result = run_bounded(command, stdout=log, stderr=subprocess.STDOUT,
            timeout=min(timeout, remaining))
    require(result.returncode in allowed, 'CPU_STAGE_PROCESS_FAILED')
    return result.returncode


def run_geometry(source, destination, phase, parameters, end, evidence, *, parent=None, radius=None):
    # grid/refine require a new directory; keep their diagnostic log outside it.
    command = [sys.executable, str(ROOT / 'tools/print_overnight/section_core.py'), str(source), str(destination), '--phase', phase]
    if phase == 'grid':
        command.extend(['--backing-mm', str(parameters['backingMm']), '--hand-backing-mm', str(parameters['handBackingMm']), '--scale-factor', str(parameters['scaleFactor'])])
    if phase == 'refine':
        command.extend(['--parent-candidate', str(parent), '--reinforcement-radius-mm', str(radius)])
    log_path = destination.parent / (destination.name + '-' + phase + '.log')
    remaining = int(end - time.monotonic())
    require(remaining >= 30, 'CPU_RUNTIME_EXHAUSTED')
    try:
        with log_path.open('w') as log:
            result = run_bounded(command, stdout=log, stderr=subprocess.STDOUT, timeout=min(900, remaining))
        require(result.returncode == 0, 'CPU_GEOMETRY_STAGE_FAILED')
    finally:
        destination.mkdir(exist_ok=True)
        if log_path.exists():
            log_path.replace(destination / (phase + '.log'))
        evidence.phase(destination, phase)


def slice_candidate(directory, end, evidence):
    requested = directory / 'requested.ini'
    requested.write_text(PROFILE)
    resolved = directory / 'resolved.ini'
    tool = ['xvfb-run', '-a', 'prusa-slicer']
    version = run_bounded(tool + ['--help'], capture_output=True, text=True, timeout=60)
    version_text = version.stdout + version.stderr
    require('2.7.2' in version_text[:1000], 'REVIEWED_PRUSA_2_7_2_REQUIRED')
    run_command(tool + ['--load', str(requested), '--save', str(resolved)], root=directory,
        log_name='slicer-config.log', end=end, timeout=60)
    require(resolved.is_file(), 'SLICER_RESOLVED_PROFILE_MISSING')
    evidence.phase(directory, 'slicer-profile')
    gcode = directory / 'make-ASSESSMENT_ONLY.gcode'
    report = {'sliceCompleted': False, 'printReady': False, 'physicalPrintVerified': False,
        'supplierAccepted': False, 'slicerMayRepairInternally': True,
        'versionHelpFirstLines': version_text.splitlines()[:5], 'slicerVersion': '2.7.2',
        'requestedProfileSha256': digest(requested), 'resolvedProfileSha256': digest(resolved),
        'sourceStlSha256': digest(directory / 'make.stl'),
        'profile': 'PROVISIONAL_GENERIC_FDM_PLA_220X220X250_0.4_NOZZLE'}
    try:
        code = run_command(tool + ['--load', str(resolved), '--export-gcode', '--center', '110,110',
            '--output', str(gcode), str(directory / 'make.stl')], root=directory,
            log_name='slicer.log', end=end, timeout=1200, allowed=tuple(range(256)))
        report['returnCode'] = code
        if code == 0 and gcode.is_file():
            metrics = gcode_metrics(gcode.read_bytes())
            report.update(toolpath=metrics, sliceCompleted=metrics['nonemptyToolpath'], gcodeSha256=digest(gcode))
    finally:
        (directory / 'slicer-qa.json').write_text(json.dumps(report, indent=2) + '\n')
        evidence.phase(directory, 'slicer')
    return report


def audit_candidate(directory, end, evidence):
    repair = json.loads((directory / 'repair-qa.json').read_text())
    scale = repair['exportedScaleFactor']
    command = [sys.executable, '-m', 'tools.print_audit.audit', str(directory / 'make.glb'),
        '--profile', str(ROOT / 'tools/print_audit/robot_front_fdm_detail135_profile.json'),
        '--region-scale', str(scale), '--region-offset-mm', '0', '0', str(repair['floorTranslationMm'] * scale),
        '--output', str(directory / 'independent-audit.json')]
    try:
        run_command(command, root=directory, log_name='independent-audit.log', end=end, timeout=600, allowed=(0, 2))
    finally:
        evidence.phase(directory, 'independent-audit')
    return json.loads((directory / 'independent-audit.json').read_text())


def toolpath_candidate(directory, end, evidence):
    try:
        run_command([sys.executable, '-m', 'tools.print_toolpath.audit', '--candidate-dir', str(directory),
            '--output', str(directory / 'toolpath-audit.json')], root=directory,
            log_name='toolpath-audit.log', end=end, timeout=600, allowed=(0, 2))
    finally:
        evidence.phase(directory, 'toolpath-audit')
    return json.loads((directory / 'toolpath-audit.json').read_text())


def render_candidate(directory, end, evidence):
    code = None
    try:
        code = run_command(['blender', '--background', '--threads', '2', '--python', str(ROOT / 'tools/print_cpu/render.py'), '--', str(directory)],
            root=directory, log_name='blender.log', end=end, timeout=900, allowed=tuple(range(256)))
    finally:
        files = evidence.phase(directory, 'render-files')
        names = ['make.blend', 'make_front.png', 'make_three_quarter.png', 'make_back.png', 'render-qa.json']
        completed = code == 0 and all(name in files for name in names)
        if completed:
            for name in names[1:4]:
                inspect_png(directory / name, dimensions=(768, 960))
            qa = json.loads((directory / 'render-qa.json').read_text())
            require(qa.get('sourceGlbSha256') == digest(directory / 'make.glb') and qa.get('geometryRegenerated') is False, 'RENDER_GEOMETRY_IDENTITY_CHANGED')
        receipt = {'sourceRevision': REVISION + '/' + directory.name,
            'sourceGlbSha256': digest(directory / 'make.glb'), 'geometryRegenerated': False,
            'cpuOnly': True, 'renderReturnCode': code, 'renderCompleted': completed,
            'printReady': False, 'files': [files[name] for name in names if name in files]}
        (directory / 'visual-result.json').write_text(json.dumps(receipt, indent=2) + '\n')
        evidence.phase(directory, 'render-receipt')
    return receipt


def make_delivery(directory, receipt, public_key, output):
    """Only ciphertext leaves Actions; source models remain in their original R2 keys."""
    output.mkdir(parents=True, exist_ok=True)
    final = receipt.get('finalFiles', {})
    model_names = {'make.glb', 'make.stl', 'make.3mf', 'make.blend'}
    for name in sorted(final):
        path = directory / name
        if not path.is_file() or name in ('core-grid.npz', 'thin-samples.json', 'local-reinforcement.json'):
            continue
        require(digest(path) == final[name]['sha256'], 'CPU_DELIVERY_HASH_CHANGED')
        group = 'models' if name in model_names else 'evidence'
        target = output / group
        target.mkdir(exist_ok=True)
        # Distinct artifact upload slots keep each file and resulting artifact bounded.
        if path.stat().st_size > 128 * 1024**2:
            group = 'gcode' if path.suffix == '.gcode' else 'large'
            target = output / group
            target.mkdir(exist_ok=True)
        seal(path.read_bytes(), public_key, target / (name + '.sealed'))
    encoded = json.dumps(receipt, indent=2).encode()
    seal(encoded, public_key, output / 'result.json.sealed')


def execute(variant):
    require(variant in VARIANTS, 'UNKNOWN_CPU_VARIANT')
    require(os.environ.get('GITHUB_REPOSITORY') == 'teslaeco/WORLDIFACT' and os.environ.get('GITHUB_RUN_ATTEMPT') == '1'
        and os.environ.get('GITHUB_REF') == 'refs/heads/codex/robot-four-view-adapter'
        and os.environ.get('GITHUB_EVENT_NAME') == 'push', 'FIRST_REVIEWED_REPOSITORY_RUN_REQUIRED')
    cfg = validate_configuration(json.loads(ACTIVATION.read_text()))
    public_key = json.loads((ROOT / 'ops/ROBOT_FRONT_PRINT_RUN_20261018.json').read_text())['recipientPublicKeyPem']
    store = S3Store.from_env()
    cleanup = read_json(store, SOURCE_PREFIX + 'independent-cleanup.json')
    require(cleanup and cleanup.get('deleted') is True, 'SOURCE_GPU_CLEANUP_REQUIRED')
    checkpoint = read_json(store, SOURCE_PREFIX + 'checkpoints/outputs/game.glb.json')
    require(type(checkpoint) is dict, 'SOURCE_CHECKPOINT_MISSING')
    source_item = checkpoint.get('artifact', {})
    require(source_item.get('key') == SOURCE_PREFIX + 'outputs/game.glb' and source_item.get('sha256') == SOURCE_SHA and source_item.get('bytes') == SOURCE_BYTES, 'SOURCE_CHECKPOINT_IDENTITY_CHANGED')
    prefix = SOURCE_PREFIX + 'manufacturing/' + REVISION + '/' + variant + '/'
    require(store.create_json(prefix + 'claim.json', {'variantId': variant, 'sourceSha256': SOURCE_SHA,
        'githubRunId': os.environ['GITHUB_RUN_ID'], 'githubSha': os.environ['GITHUB_SHA'],
        'cpuOnly': True, 'gpuRequestsAllowed': False, 'deadlineUnix': DEADLINE}), 'CPU_VARIANT_ALREADY_CLAIMED')
    started = time.monotonic()
    end = started + cfg['maxRuntimeSeconds'] - 120
    evidence = EvidenceStore(store, prefix)
    failures, repair, audit, slicing, toolpath, rendering, final = [], {}, {}, {}, {}, {}, None
    receipt = {'id': variant, 'variantId': variant, 'revision': REVISION, 'sourceSha256': SOURCE_SHA,
        'sourceBytes': SOURCE_BYTES, 'cpuOnly': True, 'gpuRequests': 0, 'newAiInference': False,
        'printReady': False, 'physicalPrintVerified': False, 'supplierAccepted': False,
        'parameters': VARIANTS[variant], 'githubRunId': os.environ['GITHUB_RUN_ID'],
        'githubSha': os.environ['GITHUB_SHA'], 'codeSha256': cfg['codeSha256']}
    delivery = ROOT / 'overnight-fdm-cpu-delivery' / variant
    with tempfile.TemporaryDirectory(prefix='overnight-fdm-cpu-') as temporary:
        root = Path(temporary)
        source = root / 'original-game.glb'
        groups = []
        try:
            download(store.client, store.bucket, source_item, source)
            require(digest(source) == SOURCE_SHA and source.stat().st_size == SOURCE_BYTES, 'SOURCE_DOWNLOAD_CHANGED')
            final = root / 'initial'
            groups.append(final)
            for phase in ('grid', 'surface', 'thickness'):
                run_geometry(source, final, phase, VARIANTS[variant], end, evidence)
            repair = json.loads((final / 'repair-qa.json').read_text())
            for iteration, radius in enumerate((.9, 1.1), 1):
                if repair.get('wallThickness', {}).get('status') != 'FAIL_SAMPLED':
                    break
                parent = final
                candidate = root / ('refined-' + str(iteration))
                groups.append(candidate)
                for phase in ('refine', 'surface', 'thickness'):
                    run_geometry(source, candidate, phase, VARIANTS[variant], end, evidence, parent=parent, radius=radius)
                final = candidate
                repair = json.loads((final / 'repair-qa.json').read_text())
            require(repair.get('topologyPassed') is True and (final / 'make.glb').is_file(), 'NO_CLOSED_CPU_CANDIDATE')
            try:
                run_command([sys.executable, '-m', 'tools.print_cpu.verify_exports', str(final)], root=final,
                    log_name='export-qa.log', end=end, timeout=300)
            finally:
                evidence.phase(final, 'export-readback')
            # Audit rejection is evidence, not permission to discard the candidate.
            for name, action in [('audit', audit_candidate), ('slice', slice_candidate), ('toolpath', toolpath_candidate), ('render', render_candidate)]:
                try:
                    result = action(final, end, evidence)
                    if name == 'audit': audit = result
                    elif name == 'slice': slicing = result
                    elif name == 'toolpath':
                        toolpath = result
                        if result.get('complete') is not True:
                            failures.append({'stage': 'toolpath', 'errorType': 'IncompleteAssessment'})
                    else: rendering = result
                except Exception as error:
                    failures.append({'stage': name, 'errorType': type(error).__name__})
            require(digest(source) == SOURCE_SHA, 'ORIGINAL_SOURCE_MODIFIED')
        except Exception as error:
            failures.append({'stage': 'generation-or-preservation', 'errorType': type(error).__name__})
        finally:
            # Phase helpers have already checkpointed partial output before failure.
            if final and final.exists():
                final_files = evidence.phase(final, 'final', strict=False)
                if (final / 'repair-qa.json').exists():
                    repair = json.loads((final / 'repair-qa.json').read_text())
            else:
                final_files = {}
            if evidence.errors:
                failures.append({'stage': 'preservation', 'errorType': 'IncompleteDurableFiles'})
            receipt.update(finalCandidate=final.name if final else None, finalFiles=final_files,
                files=list(evidence.items.values()), persistedBytes=evidence.total, attemptedStorageBytes=evidence.reserved_total, failures=failures, preservationErrors=evidence.errors,
                sourceUnchanged=source.exists() and digest(source) == SOURCE_SHA,
                topologyPassed=repair.get('topologyPassed', False), wallThickness=repair.get('wallThickness'),
                independentAuditSummary={key: audit.get(key) for key in ('complete', 'configuredChecksPass', 'status', 'failureReasons')},
                toolpathAssessmentSummary={key: toolpath.get(key) for key in ('complete', 'status', 'pass', 'flags', 'reason')},
                sliceCompleted=slicing.get('sliceCompleted', False), renderCompleted=rendering.get('renderCompleted', False),
                elapsedSeconds=round(time.monotonic() - started, 3),
                state='COMPLETED_REVIEW_REQUIRED' if not failures and slicing.get('sliceCompleted') and rendering.get('renderCompleted') else 'PARTIAL_REVIEW_REQUIRED')
            require(store.create_json(prefix + 'result.json', receipt), 'CPU_RESULT_ALREADY_EXISTS')
            if final and final.exists():
                make_delivery(final, receipt, public_key, delivery)
            else:
                delivery.mkdir(parents=True, exist_ok=True)
                seal(json.dumps(receipt, indent=2).encode(), public_key, delivery / 'result.json.sealed')
            print(json.dumps({key: receipt[key] for key in ('variantId', 'state', 'topologyPassed', 'sliceCompleted', 'renderCompleted', 'failures', 'elapsedSeconds', 'printReady')}))
        require(not failures and receipt['sliceCompleted'] and receipt['renderCompleted'], 'CPU_EVIDENCE_INCOMPLETE')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--variant', choices=sorted(VARIANTS))
    parser.add_argument('--activation-template', action='store_true')
    args = parser.parse_args()
    if args.activation_template:
        print(json.dumps(activation_template(), indent=2))
    else:
        require(args.variant is not None, 'VARIANT_REQUIRED')
        execute(args.variant)


if __name__ == '__main__':
    main()
