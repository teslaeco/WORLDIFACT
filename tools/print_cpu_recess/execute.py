"""Recessed-core CPU evidence using the frozen audited CPU evidence primitives."""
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
from tools.print_cpu import execute as control
from tools.print_cpu.neutral_glb import read_neutral

require, digest = control.require, control.digest
REVISION = 'overnight-fdm-recess-20261019-v1'
ACTIVATION = ROOT / 'ops/OVERNIGHT_FDM_RECESS_RUN_20261019.json'
GENERATOR = 'tools/print_overnight/recess_core.py'
VARIANTS = {
    'recessed-core-09-200': {'coreSetbackMm': .9, 'backingMm': .35, 'handBackingMm': .7, 'scaleFactor': 1.0},
    'recessed-core-15-200': {'coreSetbackMm': 1.5, 'backingMm': .35, 'handBackingMm': .7, 'scaleFactor': 1.0},
}
JOINT_POLICY = {'method': 'EXPLICIT_SOURCE_BOUND_WRIST_LOAD_PATHS', 'sourceCentersXYMm': [[-40, -1], [40, -1]],
    'sourceZRangeMm': [107.5, 115.5], 'nominalMinimumCoreDiameterMm': 4.0, 'declaredRadiusBeforeScaleMm': 2.35}
CODE_PATHS = (*control.CODE_PATHS, GENERATOR, 'tools/print_cpu_recess/execute.py', '.github/workflows/overnight-fdm-recess.yml')
SHA = re.compile(r'[a-f0-9]{64}')


def selection_identity(variant, directory):
    """Read actual local model/audit bytes; a selection is not an acceptance."""
    require(variant in VARIANTS, 'UNKNOWN_RECESSED_VARIANT')
    directory = Path(directory)
    names = ('make.glb', 'repair-qa.json', 'independent-audit.json')
    require(all((directory / name).is_file() and not (directory / name).is_symlink() for name in names), 'ACTUAL_CANDIDATE_AND_AUDIT_REQUIRED')
    require(all((directory / name).stat().st_size <= 1024**2 for name in names[1:]), 'SELECTION_REPORT_SIZE_LIMIT')
    repair = json.loads((directory / 'repair-qa.json').read_text())
    audit = json.loads((directory / 'independent-audit.json').read_text())
    glb_sha = digest(directory / 'make.glb')
    joints = repair.get('wristLoadPaths', {})
    definitions = joints.get('definitions', [])
    require(joints.get('method') == JOINT_POLICY['method'] and joints.get('independentJointContinuityRequired') is True
        and joints.get('physicalStrengthVerified') is False and len(definitions) == 2
        and repair.get('automaticThinRepairPassesAlreadyUsed') == 2, 'EXPLICIT_FINAL_WRIST_SUPPORT_EVIDENCE_REQUIRED')
    require(sorted(item.get('sourceCenterXYMm', []) for item in definitions) == JOINT_POLICY['sourceCentersXYMm']
        and all(item.get('sourceZRangeMm') == JOINT_POLICY['sourceZRangeMm']
            and item.get('nominalMinimumCoreDiameterMm') == JOINT_POLICY['nominalMinimumCoreDiameterMm']
            and item.get('declaredRadiusBeforeScaleMm') == JOINT_POLICY['declaredRadiusBeforeScaleMm'] for item in definitions), 'WRIST_SUPPORT_PARAMETERS_CHANGED')
    glb = next((item for item in repair.get('files', []) if item.get('name') == 'make.glb'), {})
    require(repair.get('sourceSha256') == control.SOURCE_SHA and repair.get('sourceUnchanged') is True and repair.get('printReady') is False, 'LOCAL_CANDIDATE_SOURCE_CHANGED')
    require(repair.get('method') == 'INSET_SECTION_CORE_WITH_BOUNDED_INWARD_SURFACE_RIBS' and repair.get('recessAttachment', {}).get('coreSetbackRequestedMm') == VARIANTS[variant]['coreSetbackMm'], 'LOCAL_RECESS_SETTINGS_MISMATCH')
    require(glb.get('sha256') == glb_sha and glb.get('bytes') == (directory / 'make.glb').stat().st_size, 'LOCAL_GEOMETRY_RECEIPT_CHANGED')
    vertices, faces = read_neutral(directory / 'make.glb', glb_sha, repair['triangles'])
    del vertices, faces
    require(audit.get('complete') is True and audit.get('printReady') is False and audit.get('input', {}).get('sha256') == glb_sha, 'COMPLETE_EXACT_INDEPENDENT_DIAGNOSIS_REQUIRED')
    require(audit['input'].get('profileSha256') == digest(ROOT / 'tools/print_audit/robot_front_fdm_detail135_profile.json') and audit['input'].get('auditorSha256') == digest(ROOT / 'tools/print_audit/audit.py'), 'LOCAL_DIAGNOSIS_NOT_CURRENT_FROZEN_AUDIT')
    require(audit.get('profile', {}).get('regionScale', 1) == repair.get('exportedScaleFactor') and audit['profile'].get('regionOffsetMm') == [0, 0, repair['floorTranslationMm'] * repair['exportedScaleFactor']], 'LOCAL_DIAGNOSIS_REGISTRATION_CHANGED')
    return {'selectedForCpuEvidenceOnly': True, 'localGlbSha256': glb_sha,
        'localGeometryReportSha256': digest(directory / 'repair-qa.json'),
        'localIndependentAuditSha256': digest(directory / 'independent-audit.json'),
        'sourceSha256': control.SOURCE_SHA, 'localRefinementPass': repair.get('refinementPass', 0),
        'localConfiguredChecksPass': audit.get('configuredChecksPass'), 'localFailureReasons': audit.get('failureReasons'),
        'localFailedRegions': [region['id'] for region in audit.get('regions', {}).get('regions', []) if not region.get('pass')],
        'localTopologyPassed': repair.get('topologyPassed'), 'localComponentCount': repair.get('componentCount'),
        'localWallStatus': repair.get('wallThickness', {}).get('status'), 'localWristLoadPaths': joints,
        'remoteByteEqualityAssumed': False, 'remoteAuditRequired': True, 'printReady': False}


def activation_template(candidates):
    require(1 <= len(candidates) <= 2 and set(candidates) <= set(VARIANTS), 'ONE_OR_TWO_SELECTED_CANDIDATES_REQUIRED')
    return {'id': REVISION, 'cpuOnly': True, 'sourceSha256': control.SOURCE_SHA, 'sourceBytes': control.SOURCE_BYTES,
        'deadlineUnix': control.DEADLINE, 'maxRuntimeSeconds': control.MAX_RUNTIME, 'maxRefinementPasses': 2,
        'maxJointSupportPasses': 1, 'jointSupportPolicy': JOINT_POLICY,
        'variants': {name: VARIANTS[name] for name in sorted(candidates)},
        'selectionEvidence': {name: selection_identity(name, candidates[name]) for name in sorted(candidates)},
        'codeSha256': {name: digest(ROOT / name) for name in CODE_PATHS},
        'printReady': False, 'gpuRequestsAllowed': False}


def validate_configuration(cfg, *, now=None, code_hashes=None):
    now = time.time() if now is None else now
    require(type(cfg) is dict and cfg.get('id') == REVISION and cfg.get('cpuOnly') is True, 'EXACT_RECESSED_CPU_REVISION_REQUIRED')
    require(cfg.get('sourceSha256') == control.SOURCE_SHA and cfg.get('sourceBytes') == control.SOURCE_BYTES, 'SOURCE_IDENTITY_CHANGED')
    selected = cfg.get('variants')
    require(type(selected) is dict and 1 <= len(selected) <= 2 and set(selected) <= set(VARIANTS) and all(value == VARIANTS[name] for name, value in selected.items()), 'UNREVIEWED_RECESS_SETTINGS')
    require(cfg.get('maxJointSupportPasses') == 1 and cfg.get('jointSupportPolicy') == JOINT_POLICY, 'JOINT_SUPPORT_SCOPE_CHANGED')
    require(cfg.get('maxRefinementPasses') == 2 and cfg.get('maxRuntimeSeconds') == control.MAX_RUNTIME and cfg.get('deadlineUnix') == control.DEADLINE, 'CPU_BOUNDS_CHANGED')
    require(cfg.get('printReady') is False and cfg.get('gpuRequestsAllowed') is False, 'CPU_APPROVAL_OR_GPU_CHANGED')
    require(now + control.MAX_RUNTIME + 300 <= control.DEADLINE, 'INSUFFICIENT_TIME_BEFORE_OWNER_DEADLINE')
    evidence = cfg.get('selectionEvidence', {})
    require(type(evidence) is dict and set(evidence) == set(selected), 'SELECTED_LOCAL_DIAGNOSIS_REQUIRED')
    for item in evidence.values():
        require(item.get('sourceSha256') == control.SOURCE_SHA and item.get('selectedForCpuEvidenceOnly') is True
            and item.get('remoteByteEqualityAssumed') is False and item.get('remoteAuditRequired') is True and item.get('printReady') is False, 'SELECTION_MUST_NOT_PREAPPROVE_REMOTE_GEOMETRY')
        require(all(type(item.get(key)) is str and SHA.fullmatch(item[key]) for key in ('localGlbSha256', 'localGeometryReportSha256', 'localIndependentAuditSha256')), 'LOCAL_EVIDENCE_IDENTITIES_REQUIRED')
        require(type(item.get('localConfiguredChecksPass')) is bool and type(item.get('localFailureReasons')) is list and type(item.get('localFailedRegions')) is list, 'LOCAL_FAILURE_ACCOUNTING_REQUIRED')
    expected = code_hashes if code_hashes is not None else {name: digest(ROOT / name) for name in CODE_PATHS}
    require(set(expected) == set(CODE_PATHS) and cfg.get('codeSha256') == expected, 'CPU_CODE_CHANGED_AFTER_ACTIVATION')
    return cfg


def geometry(source, directory, phase, parameters, end, evidence, *, parent=None, radius=None):
    command = [sys.executable, str(ROOT / GENERATOR), str(source), str(directory), '--phase', phase]
    if phase == 'grid':
        command += ['--core-setback-mm', str(parameters['coreSetbackMm']), '--backing-mm', str(parameters['backingMm']), '--hand-backing-mm', str(parameters['handBackingMm']), '--scale-factor', str(parameters['scaleFactor'])]
    if phase == 'joints':
        command += ['--parent-candidate', str(parent)]
    if phase == 'refine':
        command += ['--parent-candidate', str(parent), '--reinforcement-radius-mm', str(radius)]
    log_path = directory.parent / (directory.name + '-' + phase + '.log')
    remaining = int(end - time.monotonic())
    require(remaining >= 30, 'CPU_RUNTIME_EXHAUSTED')
    try:
        with log_path.open('w') as log:
            result = control.run_bounded(command, stdout=log, stderr=subprocess.STDOUT, timeout=min(900, remaining))
        require(result.returncode == 0, 'RECESS_GEOMETRY_STAGE_FAILED')
    finally:
        directory.mkdir(exist_ok=True)
        if log_path.exists(): log_path.replace(directory / (phase + '.log'))
        evidence.phase(directory, phase)


def render(directory, end, evidence):
    # Reuse the frozen exact-GLB renderer, but bind this new revision's receipt.
    code = None
    try:
        code = control.run_command(['blender', '--background', '--threads', '2', '--python', str(ROOT / 'tools/print_cpu/render.py'), '--', str(directory)],
            root=directory, log_name='blender.log', end=end, timeout=900, allowed=tuple(range(256)))
    finally:
        files = evidence.phase(directory, 'render-files')
        names = ['make.blend', 'make_front.png', 'make_three_quarter.png', 'make_back.png', 'render-qa.json']
        completed = code == 0 and all(name in files for name in names)
        if completed:
            for name in names[1:4]: control.inspect_png(directory / name, dimensions=(768, 960))
            qa = json.loads((directory / 'render-qa.json').read_text())
            require(qa.get('sourceGlbSha256') == digest(directory / 'make.glb') and qa.get('geometryRegenerated') is False, 'RENDER_GEOMETRY_IDENTITY_CHANGED')
        receipt = {'sourceRevision': REVISION + '/' + directory.name, 'sourceGlbSha256': digest(directory / 'make.glb'),
            'geometryRegenerated': False, 'cpuOnly': True, 'renderReturnCode': code, 'renderCompleted': completed,
            'printReady': False, 'files': [files[name] for name in names if name in files]}
        (directory / 'visual-result.json').write_text(json.dumps(receipt, indent=2) + '\n')
        evidence.phase(directory, 'render-receipt')
    return receipt


def execute(variant):
    require(os.environ.get('GITHUB_REPOSITORY') == 'teslaeco/WORLDIFACT' and os.environ.get('GITHUB_RUN_ATTEMPT') == '1'
        and os.environ.get('GITHUB_REF') == 'refs/heads/codex/robot-four-view-adapter' and os.environ.get('GITHUB_EVENT_NAME') == 'push', 'FIRST_REVIEWED_REPOSITORY_RUN_REQUIRED')
    cfg = validate_configuration(json.loads(ACTIVATION.read_text()))
    require(variant in cfg['variants'], 'VARIANT_NOT_SELECTED_FOR_THIS_REVISION')
    public_key = json.loads((ROOT / 'ops/ROBOT_FRONT_PRINT_RUN_20261018.json').read_text())['recipientPublicKeyPem']
    store = control.S3Store.from_env()
    cleanup = control.read_json(store, control.SOURCE_PREFIX + 'independent-cleanup.json')
    require(cleanup and cleanup.get('deleted') is True, 'SOURCE_GPU_CLEANUP_REQUIRED')
    checkpoint = control.read_json(store, control.SOURCE_PREFIX + 'checkpoints/outputs/game.glb.json')
    source_item = checkpoint.get('artifact', {}) if type(checkpoint) is dict else {}
    require(source_item.get('key') == control.SOURCE_PREFIX + 'outputs/game.glb' and source_item.get('sha256') == control.SOURCE_SHA and source_item.get('bytes') == control.SOURCE_BYTES, 'SOURCE_CHECKPOINT_IDENTITY_CHANGED')
    prefix = control.SOURCE_PREFIX + 'manufacturing/' + REVISION + '/' + variant + '/'
    require(store.create_json(prefix + 'claim.json', {'variantId': variant, 'revision': REVISION, 'sourceSha256': control.SOURCE_SHA,
        'githubRunId': os.environ['GITHUB_RUN_ID'], 'githubSha': os.environ['GITHUB_SHA'], 'cpuOnly': True,
        'selectedLocalGlbSha256': cfg['selectionEvidence'][variant]['localGlbSha256'], 'deadlineUnix': control.DEADLINE}), 'RECESS_VARIANT_ALREADY_CLAIMED')
    started = time.monotonic(); end = started + control.MAX_RUNTIME - 120
    evidence = control.EvidenceStore(store, prefix)
    final, repair, results, failures = None, {}, {}, []
    receipt = {'id': variant, 'variantId': variant, 'revision': REVISION, 'sourceSha256': control.SOURCE_SHA,
        'sourceBytes': control.SOURCE_BYTES, 'cpuOnly': True, 'gpuRequests': 0, 'newAiInference': False,
        'printReady': False, 'physicalPrintVerified': False, 'supplierAccepted': False,
        'parameters': cfg['variants'][variant], 'selectionEvidence': cfg['selectionEvidence'][variant],
        'githubRunId': os.environ['GITHUB_RUN_ID'], 'githubSha': os.environ['GITHUB_SHA'], 'codeSha256': cfg['codeSha256']}
    delivery = ROOT / 'overnight-fdm-recess-delivery' / variant
    with tempfile.TemporaryDirectory(prefix='recess-fdm-cpu-') as temporary:
        root = Path(temporary); source = root / 'original-game.glb'
        try:
            control.download(store.client, store.bucket, source_item, source)
            require(digest(source) == control.SOURCE_SHA, 'SOURCE_DOWNLOAD_CHANGED')
            final = root / 'initial'
            for phase in ('grid', 'surface', 'thickness'): geometry(source, final, phase, cfg['variants'][variant], end, evidence)
            repair = json.loads((final / 'repair-qa.json').read_text())
            for iteration, radius in enumerate((.9, 1.1), 1):
                if repair.get('wallThickness', {}).get('status') != 'FAIL_SAMPLED': break
                candidate = root / ('refined-' + str(iteration))
                for phase in ('refine', 'surface', 'thickness'): geometry(source, candidate, phase, cfg['variants'][variant], end, evidence, parent=final, radius=radius)
                final = candidate; repair = json.loads((final / 'repair-qa.json').read_text())
            joint_candidate = root / 'joint-supported'
            for phase in ('joints', 'surface', 'thickness'):
                geometry(source, joint_candidate, phase, cfg['variants'][variant], end, evidence, parent=final)
            final = joint_candidate; repair = json.loads((final / 'repair-qa.json').read_text())
            require(repair.get('topologyPassed') is True, 'NO_CLOSED_RECESS_CANDIDATE')
            try:
                control.run_command([sys.executable, '-m', 'tools.print_cpu.verify_exports', str(final)], root=final,
                    log_name='export-qa.log', end=end, timeout=300)
            finally: evidence.phase(final, 'export-readback')
            for name, action in [('audit', control.audit_candidate), ('slice', control.slice_candidate), ('toolpath', control.toolpath_candidate), ('render', render)]:
                try:
                    results[name] = action(final, end, evidence)
                    if name == 'toolpath' and results[name].get('complete') is not True:
                        failures.append({'stage': name, 'errorType': 'IncompleteAssessment'})
                except Exception as error: failures.append({'stage': name, 'errorType': type(error).__name__})
            require(digest(source) == control.SOURCE_SHA, 'ORIGINAL_SOURCE_MODIFIED')
        except Exception as error: failures.append({'stage': 'generation-or-preservation', 'errorType': type(error).__name__})
        finally:
            files = evidence.phase(final, 'final', strict=False) if final and final.exists() else {}
            if final and (final / 'repair-qa.json').exists(): repair = json.loads((final / 'repair-qa.json').read_text())
            if evidence.errors: failures.append({'stage': 'preservation', 'errorType': 'IncompleteDurableFiles'})
            audit, toolpath = results.get('audit', {}), results.get('toolpath', {})
            complete = not failures and results.get('slice', {}).get('sliceCompleted') and results.get('render', {}).get('renderCompleted')
            receipt.update(finalCandidate=final.name if final else None, finalFiles=files, files=list(evidence.items.values()),
                persistedBytes=evidence.total, attemptedStorageBytes=evidence.reserved_total, preservationErrors=evidence.errors,
                failures=failures, sourceUnchanged=source.exists() and digest(source) == control.SOURCE_SHA,
                topologyPassed=repair.get('topologyPassed', False), wallThickness=repair.get('wallThickness'),
                independentAuditSummary={key: audit.get(key) for key in ('complete', 'configuredChecksPass', 'status', 'failureReasons')},
                toolpathAssessmentSummary={key: toolpath.get(key) for key in ('complete', 'status', 'pass', 'flags', 'reason')},
                sliceCompleted=results.get('slice', {}).get('sliceCompleted', False), renderCompleted=results.get('render', {}).get('renderCompleted', False),
                remoteMatchesSelectedLocalGlb=files.get('make.glb', {}).get('sha256') == cfg['selectionEvidence'][variant]['localGlbSha256'],
                elapsedSeconds=round(time.monotonic() - started, 3), state='COMPLETED_REVIEW_REQUIRED' if complete else 'PARTIAL_REVIEW_REQUIRED')
            require(store.create_json(prefix + 'result.json', receipt), 'RECESS_RESULT_ALREADY_EXISTS')
            if final and final.exists(): control.make_delivery(final, receipt, public_key, delivery)
            else:
                delivery.mkdir(parents=True, exist_ok=True)
                control.seal(json.dumps(receipt, indent=2).encode(), public_key, delivery / 'result.json.sealed')
            print(json.dumps({key: receipt[key] for key in ('variantId', 'state', 'topologyPassed', 'sliceCompleted', 'renderCompleted', 'failures', 'elapsedSeconds', 'printReady')}))
        require(complete, 'RECESS_CPU_EVIDENCE_INCOMPLETE')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--variant', choices=sorted(VARIANTS))
    parser.add_argument('--activation-template', action='store_true')
    parser.add_argument('--candidate', action='append', default=[], metavar='VARIANT=/ABSOLUTE/CANDIDATE/DIR')
    args = parser.parse_args()
    if args.activation_template:
        candidates = {}
        for value in args.candidate:
            name, separator, directory = value.partition('=')
            require(separator and name not in candidates and Path(directory).is_absolute(), 'EXPLICIT_UNIQUE_LOCAL_CANDIDATES_REQUIRED')
            candidates[name] = directory
        print(json.dumps(activation_template(candidates), indent=2))
    else:
        require(args.variant is not None and not args.candidate, 'VARIANT_REQUIRED')
        execute(args.variant)


if __name__ == '__main__': main()
