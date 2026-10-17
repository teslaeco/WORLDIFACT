"""Validate one explicit local CPU MAKE derivative without rewriting its parent.

The receipt authorizes a finite private transfer. Publication additionally reads
and checks the actual files and the immutable H100 parent. A slice and a visual
review are evidence for an experiment, not manufacturing or supplier approval.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re

from tools.runpod_h100_print.transfer import EXPERIMENT_ID, FIXED_SCOPE, FIXED_JOB_ID

REVISION_ID = 'make-v1'
RECEIPT_NAME = 'make-revision.json'
RECEIPT_PATH = 'ops/RUNPOD_H100_PRINT_MAKE_REVISION_20261017.json'
PREFIX = f'jobs/{FIXED_SCOPE}/{FIXED_JOB_ID}/local-make/{REVISION_ID}/'
PARENT_RUN = '39069183817'
PARENT_SOURCE = 'ba7ea6f434fadc1cee8a3ae22c6e1c09b8ad803e'
ORIGIN = 'LOCAL_CPU_REPAIR'
SLICER_BINARY_SHA256 = '7b6ba03e170f531f307cb60d3835eba7f0a735b78e7633ef8b42beed421e5aee'
SLICER_PROFILE_SHA256 = '861cee5cd3242a25d5ac779becfa05b933120d18a2b8d65c4a5e7db95087cd68'
MIB = 1024 * 1024
MAX_JSON = 262144
MAX_TOTAL = 2 * 1024**3
SHA = re.compile(r'[a-f0-9]{64}')
APPROVALS = ('printReady', 'visualAccepted', 'supplierAccepted', 'slicerVerified', 'physicalPrintVerified')
MAKE_NAMES = frozenset(('make.glb', 'make.stl', 'make.3mf', 'make.blend'))
PREVIEW_NAMES = frozenset(('review_front.png', 'review_three_quarter.png', 'review_back.png'))
FILE_TYPES = {
    'make.glb': 'model/gltf-binary', 'make.stl': 'model/stl', 'make.3mf': 'model/3mf',
    'make.blend': 'application/octet-stream', 'make-qa.json': 'application/json',
    'slicer-assessment.json': 'application/json', 'make-ASSESSMENT_ONLY.gcode': 'text/plain',
    **{name: 'image/png' for name in sorted(PREVIEW_NAMES)},
}


class RevisionError(ValueError):
    """Constant refusal codes only; private report contents stay private."""


def require(condition, code):
    if not condition:
        raise RevisionError(code)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def file_digest(path):
    hasher = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(MIB), b''):
            hasher.update(chunk)
    return hasher.hexdigest()


def keys(value, expected, code):
    require(type(value) is dict and set(value) == set(expected), code)


def sha(value):
    return type(value) is str and SHA.fullmatch(value) is not None


def text(value, maximum):
    return type(value) is str and 0 < len(value.strip()) <= maximum and all(ord(c) >= 32 for c in value)


def number(value, low, high):
    return type(value) in (float, int) and math.isfinite(value) and low <= value <= high


def timestamp(value):
    try:
        require(type(value) is str and len(value) <= 40, 'MAKE_REVIEW_TIME_INVALID')
        result = datetime.fromisoformat(value.replace('Z', '+00:00'))
        require(result.tzinfo is not None and result.utcoffset() is not None, 'MAKE_REVIEW_TIME_INVALID')
        return result.astimezone(timezone.utc)
    except (ValueError, TypeError):
        raise RevisionError('MAKE_REVIEW_TIME_INVALID') from None


def parse_json(raw):
    require(type(raw) is bytes and 1 <= len(raw) <= MAX_JSON, 'MAKE_JSON_SIZE_INVALID')
    def unique(items):
        result = {}
        for key, value in items:
            require(key not in result, 'MAKE_DUPLICATE_JSON_FIELD')
            result[key] = value
        return result
    try:
        value = json.loads(raw, object_pairs_hook=unique,
            parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except RevisionError:
        raise
    except (ValueError, TypeError, UnicodeError):
        raise RevisionError('MAKE_JSON_INVALID') from None
    require(type(value) is dict, 'MAKE_JSON_OBJECT_REQUIRED')
    return value


def max_bytes(name):
    if name.endswith('.json'):
        return MAX_JSON
    if name.endswith('.png'):
        return 16 * MIB
    if name.endswith('.gcode'):
        return 256 * MIB
    return 512 * MIB


def validate_revision_receipt(raw, cfg):
    """Pure finite-schema check, shared by create-only transfer and publisher."""
    value = parse_json(raw)
    keys(value, ('schemaVersion', 'id', 'revisionId', 'origin', 'scope', 'jobId', 'image',
        'sourceManifestSha256', 'reviewManifestSha256', 'printProfile', 'parent', 'producer',
        'files', 'manualReview', *APPROVALS), 'MAKE_REVISION_FIELDS_INVALID')
    require(type(value['schemaVersion']) is int and value['schemaVersion'] == 1
        and value['id'] == EXPERIMENT_ID and value['scope'] == FIXED_SCOPE
        and value['jobId'] == FIXED_JOB_ID and value['revisionId'] == REVISION_ID
        and value['origin'] == ORIGIN, 'MAKE_REVISION_IDENTITY_CHANGED')
    require(type(cfg) is dict and all(value[key] == cfg.get(key) for key in
        ('id', 'scope', 'jobId', 'image', 'sourceManifestSha256', 'reviewManifestSha256', 'printProfile'))
        and sha(value['sourceManifestSha256']) and sha(value['reviewManifestSha256'])
        and type(value['image']) is str and re.fullmatch(
            r'ghcr.io/teslaeco/worldifact-runpod3d@sha256:[a-f0-9]{64}', value['image']),
        'MAKE_REVISION_SOURCE_PROFILE_CHANGED')
    require(all(value[flag] is False for flag in APPROVALS), 'MAKE_MANUFACTURING_APPROVAL_FORBIDDEN')
    parent = value['parent']
    keys(parent, ('executionRunId', 'executionSourceCommit', 'resultSha256', 'fingerprint',
        'gameSha256', 'gameBytes', 'printQaSha256', 'printQaBytes', 'makeStatus', 'makeSha256'),
        'MAKE_PARENT_FIELDS_INVALID')
    require(parent['executionRunId'] == PARENT_RUN and parent['executionSourceCommit'] == PARENT_SOURCE
        and parent['makeStatus'] == 'REFUSED' and parent['makeSha256'] is None
        and all(sha(parent[key]) for key in ('resultSha256', 'fingerprint', 'gameSha256', 'printQaSha256'))
        and type(parent['gameBytes']) is int and 1 <= parent['gameBytes'] <= 512 * MIB
        and type(parent['printQaBytes']) is int and 1 <= parent['printQaBytes'] <= MAX_JSON,
        'MAKE_PARENT_MUST_BE_FIXED_REFUSED_H100_RESULT')
    producer = value['producer']
    keys(producer, ('tool', 'version', 'binarySha256', 'scriptSha256'), 'MAKE_PRODUCER_FIELDS_INVALID')
    require(producer['tool'] == 'Blender' and text(producer['version'], 80)
        and sha(producer['binarySha256']) and sha(producer['scriptSha256']), 'MAKE_PRODUCER_INVALID')
    files = value['files']
    require(type(files) is list and len(files) == len(FILE_TYPES), 'MAKE_PRIVATE_FILE_SET_REQUIRED')
    found = {}
    for item in files:
        keys(item, ('name', 'bytes', 'sha256', 'mime'), 'MAKE_FILE_FIELDS_INVALID')
        name = item['name']
        require(type(name) is str and name in FILE_TYPES and name not in found,
            'MAKE_PRIVATE_OR_DUPLICATE_FILE_REJECTED')
        require(type(item['bytes']) is int and 1 <= item['bytes'] <= max_bytes(name)
            and sha(item['sha256']) and item['mime'] == FILE_TYPES[name], 'MAKE_FILE_METADATA_INVALID')
        found[name] = item
    require(set(found) == set(FILE_TYPES) and sum(item['bytes'] for item in files) <= MAX_TOTAL,
        'MAKE_PRIVATE_FILE_SET_OR_BUDGET_INVALID')
    review = value['manualReview']
    keys(review, ('accepted', 'reviewedAt', 'reviewedBy', 'reviewedAssetSha256', 'completeSubjectPreserved'),
        'MAKE_MANUAL_REVIEW_FIELDS_INVALID')
    require(review['accepted'] is True and review['completeSubjectPreserved'] is True
        and text(review['reviewedBy'], 120), 'MAKE_ACTUAL_SHAPE_REVIEW_REQUIRED')
    require(timestamp(review['reviewedAt']) <= datetime.now(timezone.utc), 'MAKE_REVIEW_TIME_IS_IN_FUTURE')
    require(type(review['reviewedAssetSha256']) is list
        and all(sha(item) for item in review['reviewedAssetSha256'])
        and sorted(review['reviewedAssetSha256']) == sorted(found[name]['sha256']
            for name in MAKE_NAMES | PREVIEW_NAMES), 'MAKE_REVIEW_MUST_BIND_FOUR_FORMATS_AND_THREE_VIEWS')
    return value


def storage_spec(item):
    """Keys are derived from the closed filename set; receipts contain no URLs."""
    require(type(item) is dict and item.get('name') in FILE_TYPES, 'MAKE_STORAGE_FILE_REFUSED')
    return {'key': PREFIX + item['name'], 'bytes': item['bytes'], 'sha256': item['sha256'],
            'mime': FILE_TYPES[item['name']]}


def validate_parent(receipt, result_raw, final, artifacts, marker):
    """Compare local lineage to unchanged, independently qualified worker bytes."""
    from tools.runpod_h100_print import collect
    parent = receipt['parent']
    require(marker['executionRunId'] == parent['executionRunId']
        and marker['executionSourceCommit'] == parent['executionSourceCommit']
        and marker.get('gpuResume') is not None and marker.get('plannerResume') is not None,
        'MAKE_PARENT_EXECUTION_CHAIN_CHANGED')
    require(digest(result_raw) == parent['resultSha256'] == marker['resultSha256']
        and final.get('fingerprint') == parent['fingerprint'] and final.get('state') == 'REVIEW_REQUIRED'
        and final.get('makeStatus') == 'REFUSED' and final.get('makeArtifactsExported') is False
        and set(artifacts) == collect.BASE, 'MAKE_PARENT_WORKER_RESULT_CHANGED')
    for name, hash_key, bytes_key in (('outputs/game.glb', 'gameSha256', 'gameBytes'),
            ('outputs/print-qa.json', 'printQaSha256', 'printQaBytes')):
        require(artifacts[name]['sha256'] == parent[hash_key] and artifacts[name]['bytes'] == parent[bytes_key],
            'MAKE_PARENT_GAME_OR_QA_CHANGED')
    local_blend = next(item for item in receipt['files'] if item['name'] == 'make.blend')
    require(local_blend['sha256'] != artifacts['outputs/source.blend']['sha256'],
        'MAKE_CANNOT_REPUBLISH_PRIVATE_SOURCE_BLEND')


def inspect_revision_files(receipt, paths, cfg):
    """Decode the selected files and recompute STL topology; never repair them."""
    import numpy as np
    from tools.runpod_h100_print import collect
    from tools.runpod_worker.print_geometry import AnalysisLimits, assess_mesh

    require(set(paths) == set(FILE_TYPES), 'MAKE_ACTUAL_PRIVATE_FILE_SET_REQUIRED')
    by_name = {item['name']: item for item in receipt['files']}
    for name, item in by_name.items():
        path = Path(paths[name])
        require(path.is_file() and not path.is_symlink() and path.name == name
            and not any(parent.is_symlink() for parent in path.parents), 'MAKE_REGULAR_FILE_REQUIRED')
        require(path.stat().st_size == item['bytes'] and file_digest(path) == item['sha256'],
            'MAKE_ACTUAL_FILE_BYTES_CHANGED')
    qa = parse_json(Path(paths['make-qa.json']).read_bytes())
    expected = {'schemaVersion', 'revisionId', 'sourceGameSha256', 'printProfile', 'makeGeometry',
        'wallThickness', 'files', 'operations', 'blendInspection', *APPROVALS}
    require(expected <= set(qa) <= expected | {'repair', 'audit'}, 'MAKE_QA_FIELDS_INVALID')
    require(type(qa['schemaVersion']) is int and qa['schemaVersion'] == 1
        and qa['revisionId'] == REVISION_ID and qa['sourceGameSha256'] == receipt['parent']['gameSha256']
        and qa['printProfile'] == cfg['printProfile'] and all(qa[flag] is False for flag in APPROVALS),
        'MAKE_QA_SOURCE_OR_APPROVAL_CHANGED')
    collect.unapproved_flags(qa)
    claimed = qa['files']
    require(type(claimed) is list and len(claimed) == 4, 'MAKE_QA_FOUR_FILES_REQUIRED')
    found = set()
    for item in claimed:
        keys(item, ('filename', 'bytes', 'sha256'), 'MAKE_QA_FILE_FIELDS_INVALID')
        name = item['filename']
        require(type(name) is str and name in MAKE_NAMES and name not in found
            and item['bytes'] == by_name[name]['bytes'] and item['sha256'] == by_name[name]['sha256'],
            'MAKE_QA_FILE_BYTES_CHANGED')
        found.add(name)
    operations = qa['operations']
    require(type(operations) is list and 1 <= len(operations) <= 32, 'MAKE_REPAIR_OPERATIONS_REQUIRED')
    for operation in operations:
        keys(operation, ('operation', 'reason', 'regionBoundsMm'), 'MAKE_OPERATION_FIELDS_INVALID')
        region = operation['regionBoundsMm']
        require(type(operation['operation']) is str and re.fullmatch(r'[A-Z0-9_]{1,64}', operation['operation'])
            and text(operation['reason'], 500) and type(region) is list and len(region) == 2
            and all(type(row) is list and len(row) == 3 for row in region)
            and all(number(x, -10000, 10000) for row in region for x in row)
            and all(a <= b for a, b in zip(*region)), 'MAKE_OPERATION_REGION_INVALID')
    blend = qa['blendInspection']
    keys(blend, ('opened', 'fileSha256', 'scenes', 'meshObjects', 'otherObjects', 'images', 'externalFiles'),
        'MAKE_BLEND_INSPECTION_FIELDS_INVALID')
    require(blend['opened'] is True and blend['fileSha256'] == by_name['make.blend']['sha256']
        and all(type(blend[key]) is int and blend[key] == count for key, count in
            (('scenes', 1), ('meshObjects', 1), ('otherObjects', 0), ('images', 0), ('externalFiles', 0))),
        'MAKE_ONLY_OPENED_BLEND_REQUIRED')
    evidence = {f'outputs/{name}': collect.validate_file(Path(paths[name]), f'outputs/{name}', cfg)
        for name in MAKE_NAMES}
    for name in PREVIEW_NAMES:
        evidence[name] = collect.inspect_png(Path(paths[name]), None)
    counts = [evidence['outputs/make.' + suffix]['triangles'] for suffix in ('glb', 'stl', '3mf')]
    require(len(set(counts)) == 1, 'MAKE_LOCAL_FORMAT_TRIANGLES_DIFFER')
    dtype = np.dtype([('normal', '<f4', (3,)), ('vertices', '<f4', (3, 3)), ('attribute', '<u2')])
    triangles = np.fromfile(paths['make.stl'], dtype=dtype, offset=84, count=counts[0])
    vertices, indices = np.unique(triangles['vertices'].reshape(-1, 3), axis=0, return_inverse=True)
    actual = assess_mesh(vertices, indices.reshape(-1, 3), mm_per_unit=1,
        profile=cfg['printProfile'], limits=AnalysisLimits(max_workspace_bytes=MAX_TOTAL))
    require(actual['topologyPassed'] is True and actual['componentCount'] == 1
        and actual['checks']['boundaryEdges']['count'] == 0, 'MAKE_ACTUAL_TOPOLOGY_NOT_PASSED')
    claimed_geometry = qa['makeGeometry']
    require(type(claimed_geometry) is dict and claimed_geometry.get('topologyPassed') is True
        and claimed_geometry.get('componentCount') == actual['componentCount']
        and claimed_geometry.get('checks', {}).get('boundaryEdges', {}).get('count') == 0,
        'MAKE_CLAIMED_TOPOLOGY_DIFFERS_FROM_ACTUAL')
    collect.make_geometry_evidence(evidence, claimed_geometry, cfg['printProfile']['heightMm'])
    bounds_evidence = collect.make_geometry_evidence(evidence, actual, cfg['printProfile']['heightMm'])
    thickness = qa['wallThickness']
    keys(thickness, ('status', 'minimumSampledMm', 'exhaustive'), 'MAKE_THICKNESS_FIELDS_INVALID')
    require(thickness['status'] in ('UNKNOWN', 'FAIL_SAMPLED') and thickness['exhaustive'] is False
        and (thickness['minimumSampledMm'] is None or number(thickness['minimumSampledMm'], 0, 10000)),
        'MAKE_THICKNESS_CANNOT_BE_CERTIFIED')
    slice_evidence = inspect_slicer_report(paths, by_name)
    return {'make': {'status': 'REVIEW_REQUIRED',
        'reason': 'Local CPU repair make-v1, separately reviewed after the H100 worker refused MAKE. '
                  'Geometry was sliced for assessment; physical print, exhaustive thickness and supplier review remain required.',
        'triangles': counts[0], 'dimensionsMm': evidence['outputs/make.glb']['dimensionsMm'],
        'topology': {'status': 'PASS', 'componentCount': 1, 'boundaryEdges': 0},
        'thickness': {key: thickness[key] for key in ('status', 'minimumSampledMm')}},
        'geometryEvidence': bounds_evidence, 'slicerEvidence': slice_evidence,
        'blenderInspectionReportedForExactHash': True, 'blenderOpenedByPublisher': False,
        **dict.fromkeys(APPROVALS, False)}


def inspect_slicer_report(paths, by_name):
    """Check actual STL/G-code hashes, layer markers and extrusion commands."""
    from tools.runpod_h100_print import collect
    value = parse_json(Path(paths['slicer-assessment.json']).read_bytes())
    collect.unapproved_flags(value)
    require(type(value.get('schemaVersion')) is int and value['schemaVersion'] == 1
        and value.get('fixtureOnly') is False and value.get('purpose') == 'LOCAL_GEOMETRY_ASSESSMENT'
        and value.get('status') == 'SLICED_REVIEW_REQUIRED' and type(value.get('exitCode')) is int
        and value['exitCode'] == 0 and value.get('inputRescaled') is False
        and value.get('inputRotated') is False and value.get('xyCenterTranslationOnly') is True
        and value.get('slicerMayRepairInternally') is True, 'MAKE_ACTUAL_SLICER_ASSESSMENT_REQUIRED')
    require(type(value.get('approvals')) is dict and all(value['approvals'].get(flag) is False
        for flag in ('printReady', 'supplierAccepted', 'physicalPrintVerified', 'slicerVerified')),
        'MAKE_SLICER_APPROVAL_FORBIDDEN')
    require(type(value.get('input')) is dict and all(value['input'].get(key) == by_name['make.stl'][key]
        for key in ('sha256', 'bytes')), 'MAKE_SLICER_INPUT_DIFFERS_FROM_SELECTED_STL')
    slicer = value.get('slicer', {})
    require(type(slicer) is dict and slicer.get('version') == '2.7.4'
        and slicer.get('binarySha256') == SLICER_BINARY_SHA256
        and slicer.get('profileSha256') == SLICER_PROFILE_SHA256, 'MAKE_ASSESSMENT_SLICER_OR_PROFILE_CHANGED')
    gcode = value.get('gcode', {})
    require(type(gcode) is dict and gcode.get('name') == 'make-ASSESSMENT_ONLY.gcode'
        and all(gcode.get(key) == by_name['make-ASSESSMENT_ONLY.gcode'][key] for key in ('sha256', 'bytes')),
        'MAKE_ACTUAL_GCODE_CHANGED')
    summary = value.get('summary', {})
    require(type(summary) is dict and type(summary.get('layerCount')) is int
        and 1 <= summary['layerCount'] <= 2000 and type(summary.get('roles')) is dict and bool(summary['roles'])
        and number(summary.get('minLayerZMm'), 0, 250) and number(summary.get('maxLayerZMm'), 0, 250)
        and summary['maxLayerZMm'] >= summary['minLayerZMm'], 'MAKE_SLICER_LAYER_SUMMARY_INVALID')
    layers, z_values, extrusion_commands = 0, [], 0
    try:
        with Path(paths['make-ASSESSMENT_ONLY.gcode']).open('r', encoding='utf-8') as stream:
            for line in stream:
                require(len(line) <= 16384, 'MAKE_GCODE_LINE_LIMIT')
                line = line.strip()
                if line == ';LAYER_CHANGE':
                    layers += 1
                    require(layers <= 2000, 'MAKE_GCODE_LAYER_LIMIT')
                elif line.startswith(';Z:'):
                    z = float(line[3:])
                    require(number(z, 0, 250), 'MAKE_GCODE_LAYER_HEIGHT_INVALID')
                    z_values.append(z)
                elif re.match(r'^G[01]\s', line) and re.search(r'\bE-?[0-9]', line):
                    extrusion_commands += 1
    except (UnicodeError, OverflowError):
        raise RevisionError('MAKE_GCODE_TEXT_INVALID') from None
    require(layers == summary['layerCount'] == len(z_values) and extrusion_commands > 0
        and math.isclose(min(z_values), summary['minLayerZMm'], abs_tol=1e-6)
        and math.isclose(max(z_values), summary['maxLayerZMm'], abs_tol=1e-6),
        'MAKE_ACTUAL_GCODE_LAYER_SUMMARY_DIFFERS')
    return {'status': 'SLICED_REVIEW_REQUIRED', 'layerCount': layers,
        'minimumLayerZMm': min(z_values), 'maximumLayerZMm': max(z_values),
        'slicerVersion': '2.7.4', 'profileSha256': SLICER_PROFILE_SHA256,
        'gcodeSha256': gcode['sha256'], 'fixtureOnly': False,
        'slicerVerified': False, 'physicalPrintVerified': False}
