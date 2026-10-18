"""Bounded linear PrusaSlicer toolpath assessment in configured robot regions.

Model material and removable supports are measured separately. Sampled bead
footprints do not certify strength, a filled CAD volume or physical printing.
"""
from __future__ import annotations
import argparse
from collections import Counter, deque
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import time

import numpy as np
from scipy import ndimage

MODEL = {'Perimeter', 'External perimeter', 'Overhang perimeter', 'Internal infill',
         'Solid infill', 'Top solid infill', 'Bridge infill', 'Internal bridge infill',
         'Gap fill', 'Ironing'}
SUPPORT = {'Support material', 'Support material interface'}
AUXILIARY = {'Skirt/Brim', 'Skirt', 'Brim', 'Wipe tower', 'Custom'}
MAX_BYTES = 512 * 1024**2
MAX_LINES = 8000000
MAX_LAYERS = 5000
MAX_LAYER_SEGMENTS = 150000
MAX_RASTER_OPERATIONS = 200000000
MAX_SECONDS = 180
PITCH_MM = 0.25
MAX_NO_MODEL_SPAN_MM = 1.0
FIELD = re.compile(r'([XYZEF])([-+]?(?:\d*\.\d+|\d+\.?\d*))')


def require(value, code):
    if not value:
        raise ValueError(code)


def digest(path):
    require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= MAX_BYTES,
            'INPUT_FILE_SIZE_OR_TYPE')
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024**2), b''):
            result.update(block)
    return result.hexdigest()


def binary_stl_bounds(path):
    with path.open('rb') as stream:
        header = stream.read(84)
    require(len(header) == 84, 'BINARY_STL_REQUIRED')
    count = struct.unpack_from('<I', header, 80)[0]
    require(4 <= count <= 8000000 and path.stat().st_size == 84 + count * 50,
            'BINARY_STL_LENGTH_OR_COUNT')
    dtype = np.dtype([('normal', '<f4', (3,)), ('vertices', '<f4', (3, 3)), ('attribute', '<u2')])
    data = np.memmap(path, mode='r', dtype=dtype, offset=84, shape=(count,))
    lower, upper = np.full(3, np.inf), np.full(3, -np.inf)
    for start in range(0, count, 100000):
        xyz = data['vertices'][start:start + 100000]
        require(np.isfinite(xyz).all(), 'STL_NONFINITE_COORDINATES')
        lower = np.minimum(lower, xyz.min(axis=(0, 1)))
        upper = np.maximum(upper, xyz.max(axis=(0, 1)))
    del data
    require(np.all(upper > lower), 'STL_EMPTY_PHYSICAL_BOUNDS')
    return np.stack((lower, upper))


def resolved_parameters(path):
    require(path.stat().st_size <= 1024**2, 'SLICER_PROFILE_SIZE')
    values = {}
    for line in path.read_text().splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            key, value = line.split('=', 1)
            values[key.strip()] = value.strip()
    def number(name, default):
        value = values.get(name, str(default))
        require(re.fullmatch(r'[-+0-9.]+', value) is not None, 'UNSUPPORTED_PROFILE_NUMBER')
        result = float(value)
        require(math.isfinite(result), 'INVALID_PROFILE_NUMBER')
        return result
    width = number('extrusion_width', .45)
    height = number('layer_height', .2)
    require(.1 <= width <= 2 and .05 <= height <= .8, 'PROFILE_WIDTH_OR_HEIGHT_BOUND')
    require(values.get('infill_every_layers', '1') == '1', 'COMBINED_INFILL_NOT_SUPPORTED')
    return {'lineWidthMm': width, 'layerHeightMm': height,
            'supportContactDistanceMm': number('support_material_contact_distance', .2),
            'fillDensity': values.get('fill_density', 'UNKNOWN'),
            'fillPattern': values.get('fill_pattern', 'UNKNOWN'),
            'nozzleDiameter': values.get('nozzle_diameter', 'UNKNOWN')}


def prepare_regions(profile):
    scale = float(profile.get('regionScale', 1))
    offset = np.asarray(profile.get('regionOffsetMm', [0, 0, 0]), dtype=float)
    require(1 <= scale <= 1.3 and offset.shape == (3,) and np.isfinite(offset).all(),
            'REGION_TRANSFORM_INVALID')
    regions = profile.get('regions')
    require(type(regions) is list and 1 <= len(regions) <= 64, 'REGION_COUNT_LIMIT')
    result, identifiers = [], set()
    for spec in regions:
        name = spec.get('id')
        require(isinstance(name, str) and re.fullmatch(r'[A-Za-z0-9_-]{1,100}', name)
                and name not in identifiers and spec.get('expect') in ('material', 'empty'),
                'REGION_ID_OR_EXPECTATION')
        identifiers.add(name)
        shape = spec.get('shape', 'box')
        if 'pointMm' in spec:
            point = np.asarray(spec['pointMm'], dtype=float) * scale + offset
            require(point.shape == (3,) and np.isfinite(point).all(), 'REGION_POINT_INVALID')
            bounds = np.stack((point - [.001, .001, .11], point + [.001, .001, .11]))
            xs, ys = np.array([point[0]]), np.array([point[1]])
            shape = 'point'
        else:
            bounds = np.asarray(spec.get('boundsMm'), dtype=float)
            require(bounds.shape == (2, 3) and np.isfinite(bounds).all()
                    and np.all(bounds[1] > bounds[0]), 'REGION_BOUNDS_INVALID')
            if spec.get('physicalSizeFixed', False):
                bounds = bounds + bounds.mean(axis=0) * (scale - 1) + offset
            else:
                bounds = bounds * scale + offset
            counts = np.maximum(1, np.ceil((bounds[1, :2] - bounds[0, :2]) / PITCH_MM).astype(int))
            require(int(np.prod(counts)) <= 12000, 'REGION_RASTER_LIMIT')
            xs, ys = [bounds[0, axis] + (np.arange(counts[axis]) + .5) *
                      (bounds[1, axis] - bounds[0, axis]) / counts[axis] for axis in (0, 1)]
        require(shape in ('box', 'point', 'ellipticCylinderZ'), 'UNSUPPORTED_REGION_SHAPE')
        xx, yy = np.meshgrid(xs, ys)
        valid = np.ones(xx.shape, dtype=bool)
        if shape == 'ellipticCylinderZ':
            center = bounds.mean(axis=0)
            radius = (bounds[1] - bounds[0]) / 2
            valid = ((xx - center[0]) / radius[0])**2 + ((yy - center[1]) / radius[1])**2 < 1
        require(valid.any(), 'EMPTY_REGION_RASTER')
        result.append({'id': name, 'expect': spec['expect'], 'bounds': bounds,
            'shape': shape, 'xs': xs, 'ys': ys, 'xx': xx, 'yy': yy, 'valid': valid,
            'rows': [], 'history': deque(), 'contextLayers': 0})
    return result


def clip_segments(segments, region, extra=0):
    """Filter by XY bounding box; footprint() does the actual bead sampling."""
    if not len(segments):
        return segments
    bounds = region['bounds']
    a, b = segments[:, :2], segments[:, 2:4]
    mask = (np.minimum(a, b) <= bounds[1, :2] + extra).all(axis=1) & \
           (np.maximum(a, b) >= bounds[0, :2] - extra).all(axis=1)
    return segments[mask]


def footprint(segments, region, counter):
    """Actual centerline-to-grid distances with per-move width; no support union."""
    out = np.zeros(region['valid'].shape, dtype=bool)
    if not len(segments):
        return out, 0.0
    approximate_length = 0.0
    xs, ys = region['xs'], region['ys']
    for x0, y0, x1, y1, width, kind in segments:
        radius = width / 2
        left = max(0, int(np.searchsorted(xs, min(x0, x1) - radius, side='left')))
        right = min(len(xs), int(np.searchsorted(xs, max(x0, x1) + radius, side='right')))
        bottom = max(0, int(np.searchsorted(ys, min(y0, y1) - radius, side='left')))
        top = min(len(ys), int(np.searchsorted(ys, max(y0, y1) + radius, side='right')))
        if left == right or bottom == top:
            continue
        counter[0] += (right - left) * (top - bottom)
        require(counter[0] <= MAX_RASTER_OPERATIONS, 'TOOLPATH_RASTER_BUDGET')
        xx = region['xx'][bottom:top, left:right]
        yy = region['yy'][bottom:top, left:right]
        dx, dy = x1 - x0, y1 - y0
        length2 = dx * dx + dy * dy
        if length2 <= 1e-12:
            continue
        t = np.clip(((xx - x0) * dx + (yy - y0) * dy) / length2, 0, 1)
        covered = ((xx - x0 - t * dx)**2 + (yy - y0 - t * dy)**2) <= radius * radius
        out[bottom:top, left:right] |= covered
        # This length is a context statistic only, not exact clipped region length.
        approximate_length += math.sqrt(length2)
    return out & region['valid'], approximate_length


class LayerAssessment:
    def __init__(self, regions, parameters, translation):
        self.regions, self.parameters = regions, parameters
        self.translation = np.asarray(translation, dtype=float)
        self.counter = [0]
        self.layers = []
        self.last_z = -math.inf
        self.bounds = [np.full(3, np.inf), np.full(3, -np.inf)]

    def add(self, z, segments, height):
        require(len(self.layers) < MAX_LAYERS and z + 1e-5 >= self.last_z, 'LAYER_COUNT_OR_Z_ORDER')
        self.last_z = z
        data = np.asarray(segments, dtype=float).reshape(-1, 6)
        if len(data):
            data[:, [0, 2]] -= self.translation[0]
            data[:, [1, 3]] -= self.translation[1]
        mz = z - self.translation[2]
        model = data[data[:, 5] == 1]
        support = data[data[:, 5] == 2]
        if len(model):
            xy = np.concatenate((model[:, :2], model[:, 2:4]))
            self.bounds[0] = np.minimum(self.bounds[0], [*xy.min(axis=0), mz])
            self.bounds[1] = np.maximum(self.bounds[1], [*xy.max(axis=0), mz])
        model_length = float(np.linalg.norm(model[:, 2:4] - model[:, :2], axis=1).sum())
        support_length = float(np.linalg.norm(support[:, 2:4] - support[:, :2], axis=1).sum())
        self.layers.append([round(mz, 5), len(model), len(support), round(model_length, 3), round(support_length, 3)])
        context = max(.8, height + self.parameters['supportContactDistanceMm'] + .1)
        for region in self.regions:
            lower, upper = region['bounds'][:, 2]
            if not lower - context <= mz <= upper:
                continue
            region['contextLayers'] += 1
            relevant = clip_segments(data, region, extra=1)
            m, model_context_length = footprint(relevant[relevant[:, 5] == 1], region, self.counter)
            s, support_context_length = footprint(relevant[relevant[:, 5] == 2], region, self.counter)
            history = region['history']
            while history and mz - history[0][0] > context + .001:
                history.popleft()
            require(len(history) < 128, 'REGION_LAYER_HISTORY_LIMIT')
            backed = np.zeros_like(m)
            for previous_z, previous_m, previous_s in history:
                dz = mz - previous_z
                if .001 < dz <= height * 1.5 + .02:
                    backed |= previous_m
                if .001 < dz <= height + self.parameters['supportContactDistanceMm'] + .05:
                    backed |= previous_s
            if backed.any():
                # A declared local screening tolerance, not a strength guarantee.
                backed = ndimage.binary_dilation(backed, iterations=2)
            if mz <= self.parameters['layerHeightMm'] + .025:
                backed[:] = True
            count = int(m.sum())
            unbacked = float((m & ~backed).sum() / count) if count else 0.0
            labels, components = ndimage.label(m, structure=np.ones((3, 3), dtype=bool))
            possible_islands = 0
            for label in range(1, components + 1):
                component = labels == label
                if component.sum() >= 4 and not np.any(component & backed):
                    possible_islands += 1
            if lower <= mz <= upper and len(model):
                cells = int(region['valid'].sum())
                region['rows'].append([round(mz, 5), int(m.sum()), int(s.sum()), cells,
                    round(unbacked, 5), possible_islands,
                    round(model_context_length, 3), round(support_context_length, 3)])
            history.append((mz, m, s))


def parse_gcode(path, consumer, parameters):
    position = np.zeros(3, dtype=float)
    known = np.zeros(3, dtype=bool)
    absolute_xyz, absolute_e, extrusion = True, True, 0.0
    feature, width, height = 'UNKNOWN', parameters['lineWidthMm'], parameters['layerHeightMm']
    layer_z, segments = None, []
    feature_counts, feature_lengths = Counter(), Counter()
    unsupported, positive_moves, retracts, line_count = set(), 0, 0, 0
    version, homed_after_layer = None, False
    started = time.monotonic()
    def flush():
        if layer_z is not None:
            consumer.add(layer_z, segments, height)
    with path.open('r', encoding='utf-8', errors='strict') as stream:
        for line_count, raw in enumerate(stream, 1):
            require(line_count <= MAX_LINES and len(raw) <= 65536, 'GCODE_LINE_LIMIT')
            if line_count % 10000 == 0:
                require(time.monotonic() - started < MAX_SECONDS, 'TOOLPATH_TIME_LIMIT')
            line = raw.strip()
            if line.startswith('; generated by '):
                version = line[2:]
            if line == ';LAYER_CHANGE':
                flush(); layer_z, segments = None, []
                continue
            if line.startswith(';Z:'):
                layer_z = float(line[3:]); require(math.isfinite(layer_z), 'NONFINITE_LAYER_Z')
                continue
            if line.startswith(';HEIGHT:'):
                height = float(line[8:]); require(.01 <= height <= 2, 'LAYER_HEIGHT_BOUND')
                continue
            if line.startswith(';WIDTH:'):
                width = float(line[7:]); require(.05 <= width <= 3, 'EXTRUSION_WIDTH_BOUND')
                continue
            if line.startswith(';TYPE:'):
                feature = line[6:]; continue
            code = line.split(';', 1)[0].strip()
            if not code:
                continue
            command = code.split(None, 1)[0]
            if command in ('G2', 'G3', 'G20', 'M206', 'G54', 'G55', 'G56', 'G57', 'G58', 'G59'):
                unsupported.add(command); continue
            if command.startswith('T') and command != 'T0':
                unsupported.add('MULTIPLE_TOOLS'); continue
            if command == 'G90': absolute_xyz = True; continue
            if command == 'G91': absolute_xyz = False; continue
            if command == 'M82': absolute_e = True; continue
            if command == 'M83': absolute_e = False; continue
            if command == 'G28':
                if layer_z is not None: homed_after_layer = True
                axes = [axis for axis, letter in enumerate('XYZ')
                        if re.search(r'\b' + letter + r'(?:[-+]?[.0-9]+)?(?:\s|$)', code)]
                for axis in axes or range(3):
                    known[axis] = True; position[axis] = 0
                continue
            if command not in ('G0', 'G1', 'G92'):
                continue
            fields = {key: float(value) for key, value in FIELD.findall(code)}
            require(all(math.isfinite(value) for value in fields.values()), 'NONFINITE_GCODE_NUMBER')
            if command == 'G92':
                if any(axis in fields for axis in 'XYZ'): unsupported.add('XYZ_COORDINATE_RESET')
                if 'E' in fields: extrusion = fields['E']
                continue
            before = position.copy()
            before_known = known.copy()
            for axis, letter in enumerate('XYZ'):
                if letter in fields:
                    position[axis] = fields[letter] if absolute_xyz else position[axis] + fields[letter]
                    known[axis] = True
            delta_e = 0.0
            if 'E' in fields:
                delta_e = fields['E'] - extrusion if absolute_e else fields['E']
                extrusion = fields['E'] if absolute_e else extrusion + fields['E']
            if delta_e < -1e-7: retracts += 1
            xy_length = math.hypot(position[0] - before[0], position[1] - before[1])
            if delta_e <= 1e-7 or xy_length <= 1e-6 or layer_z is None:
                continue
            if homed_after_layer: unsupported.add('EXTRUSION_AFTER_MID_PRINT_HOMING')
            positive_moves += 1
            require(before_known.all() and known.all(), 'UNKNOWN_POSITION_DURING_EXTRUSION')
            require(abs(position[2] - before[2]) <= .001 and abs(position[2] - layer_z) <= .025,
                    'NONPLANAR_EXTRUSION_NOT_SUPPORTED')
            if feature in MODEL: group = 1
            elif feature in SUPPORT: group = 2
            elif feature in AUXILIARY: group = 0
            else: group = 3; unsupported.add('UNKNOWN_FEATURE:' + feature[:60])
            feature_counts[feature] += 1
            feature_lengths[feature] += xy_length
            if group in (1, 2):
                require(len(segments) < MAX_LAYER_SEGMENTS, 'LAYER_SEGMENT_LIMIT')
                segments.append([before[0], before[1], position[0], position[1], width, group])
        flush()
    return {'generatorHeader': version, 'lines': line_count, 'positiveXYExtrusionMoves': positive_moves,
        'retractionCommands': retracts, 'featureMoves': dict(feature_counts),
        'featurePathLengthMm': {key: round(value, 3) for key, value in feature_lengths.items()},
        'unsupported': sorted(unsupported), 'elapsedSeconds': round(time.monotonic() - started, 3)}


def summarize(consumer, parsed, bounds, identity, transform):
    regions, failures = [], []
    height = consumer.parameters['layerHeightMm']
    for region in consumer.regions:
        rows = region['rows']
        gaps, start, end = [], None, None
        for row in rows:
            if row[1] == 0:
                if start is None: start = row[0] - height
                end = row[0]
            elif start is not None:
                gaps.append([round(start, 5), round(end, 5)]); start = end = None
        if start is not None: gaps.append([round(start, 5), round(end, 5)])
        max_gap = max((b - a for a, b in gaps), default=0)
        total_cells = sum(row[3] for row in rows)
        model_fraction = sum(row[1] for row in rows) / total_cells if total_cells else None
        support_fraction = sum(row[2] for row in rows) / total_cells if total_cells else None
        flags = []
        if not rows: flags.append('NO_MODEL_LAYER_EVIDENCE_IN_REGION_Z_RANGE')
        elif region['expect'] == 'material':
            if not any(row[1] for row in rows): flags.append('NO_MODEL_EXTRUSION_IN_EXPECTED_MATERIAL_REGION')
            if max_gap > MAX_NO_MODEL_SPAN_MM + .001: flags.append('MODEL_EXTRUSION_GAP_OVER_ONE_MM')
            if any(row[1] == 0 and row[2] > 0 for row in rows): flags.append('SUPPORT_ONLY_ON_SOME_REGION_LAYERS')
        elif any(row[1] for row in rows): flags.append('MODEL_BEAD_COVERS_CONFIGURED_CLEARANCE_PROBE')
        hard = [flag for flag in flags if flag != 'SUPPORT_ONLY_ON_SOME_REGION_LAYERS']
        failures.extend(region['id'] + ':' + flag for flag in hard)
        selected = sorted(set(np.linspace(0, len(rows) - 1, min(24, len(rows)), dtype=int).tolist())) if rows else []
        regions.append({'id': region['id'], 'expect': region['expect'], 'boundsMm': region['bounds'].tolist(),
            'shape': region['shape'], 'assessedModelLayers': len(rows),
            'meanSampledModelBeadCoverage': model_fraction, 'meanSampledSupportBeadCoverage': support_fraction,
            'maxNoModelSpanMm': round(max_gap, 5), 'noModelIntervalsMm': gaps[:32],
            'noModelIntervalCount': len(gaps), 'flags': flags,
            'layersWithLocallyUnbackedComponents': sum(row[5] > 0 for row in rows),
            'maximumLocallyUnbackedComponents': max((row[5] for row in rows), default=0),
            'maximumUnbackedFootprintFraction': max((row[4] for row in rows), default=0),
            'sampledLayerRows': [rows[index] for index in selected]})
    if parsed['unsupported']: failures.append('UNSUPPORTED_GCODE_SEMANTICS')
    if not parsed['generatorHeader'] or 'PrusaSlicer 2.7.2' not in parsed['generatorHeader']:
        failures.append('UNREVIEWED_SLICER_VERSION')
    model_bounds = np.asarray(consumer.bounds)
    has_model = np.isfinite(model_bounds).all()
    if not has_model: failures.append('NO_MODEL_EXTRUSION')
    else:
        # Bead centerlines are inset from the mesh surface; this is a consistency
        # screen for misplaced coordinates, not exact surface equivalence.
        if np.any(model_bounds[0] < bounds[0] - 1) or np.any(model_bounds[1] > bounds[1] + 1):
            failures.append('MODEL_TOOLPATH_OUTSIDE_DECLARED_STL_TRANSFORM')
        if np.max(np.abs(model_bounds.mean(axis=0)[:2] - bounds.mean(axis=0)[:2])) > 1:
            failures.append('MODEL_TOOLPATH_CENTER_MISMATCH')
    layers = consumer.layers
    selected_layers = sorted(set(np.linspace(0, len(layers) - 1, min(64, len(layers)), dtype=int).tolist())) if layers else []
    return {'schema': 'WORLDIFACT_PRUSA_REGION_TOOLPATH_V1', 'complete': True,
        'status': 'REVIEW_REQUIRED' if failures else 'COMPUTATIONAL_TOOLPATH_CHECKS_PASSED',
        'pass': not failures, 'flags': failures, 'identity': identity, 'transform': transform,
        'parameters': consumer.parameters, 'gcode': parsed,
        'layerCount': len(layers), 'modelLayerCount': sum(row[1] > 0 for row in layers),
        'supportOnlyLayerCount': sum(row[1] == 0 and row[2] > 0 for row in layers),
        'sampledLayerColumns': ['modelZmm', 'modelMoves', 'supportMoves', 'modelPathMm', 'supportPathMm'],
        'sampledLayers': [layers[index] for index in selected_layers],
        'regionLayerColumns': ['modelZmm', 'modelCoveredSamples', 'supportCoveredSamples',
            'regionSamples', 'unbackedModelFraction', 'locallyUnbackedComponents',
            'nearbyModelPathMm', 'nearbySupportPathMm'],
        'modelExtrusionBoundsMm': model_bounds.tolist() if has_model else None,
        'regions': regions, 'rasterPitchMaximumMm': PITCH_MM,
        'rasterDistanceEvaluations': consumer.counter[0], 'printReady': False,
        'physicalPrintVerified': False, 'geometryChanged': False,
        'limitations': [
            'Normal FDM infill intentionally leaves air; sampled filament coverage is not CAD solid-volume occupancy.',
            'No-model intervals detect missing toolpaths in configured regions, not every possible thin detail.',
            'Local unbacked components use a 0.5mm grid-neighbor tolerance and lower-layer support gap; outside-region connections and deliberate bridges are not classified.',
            'Bead footprints use slicer width comments and planar centerlines; actual deposited shape and bond strength are unmeasured.',
            'Region coordinates and no-rotation/no-scale placement must match the stated single-model slicing command.',
        ]}


def assess_candidate(directory):
    directory = Path(directory)
    stl, profile, gcode = (directory / name for name in ('make.stl', 'resolved.ini', 'make-ASSESSMENT_ONLY.gcode'))
    for name in ('slicer-qa.json', 'independent-audit.json'):
        path = directory / name
        require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= 4 * 1024**2,
                'EVIDENCE_JSON_SIZE_OR_TYPE')
    slicer = json.loads((directory / 'slicer-qa.json').read_text())
    independent = json.loads((directory / 'independent-audit.json').read_text())
    identities = {'stlSha256': digest(stl), 'resolvedProfileSha256': digest(profile),
                  'gcodeSha256': digest(gcode), 'auditorSha256': digest(Path(__file__))}
    require(identities['stlSha256'] == slicer.get('sourceStlSha256')
            and identities['resolvedProfileSha256'] == slicer.get('resolvedProfileSha256')
            and identities['gcodeSha256'] == slicer.get('gcodeSha256'), 'SLICER_INPUT_OR_TOOLPATH_HASH_CHANGED')
    require(slicer.get('returnCode') == 0 and slicer.get('sliceCompleted') is True,
            'SUCCESSFUL_REAL_SLICE_REQUIRED')
    bounds = binary_stl_bounds(stl)
    translation = np.array([110 - bounds[:, 0].mean(), 110 - bounds[:, 1].mean(), -bounds[0, 2]])
    transform = {'kind': 'TRANSLATION_ONLY', 'modelUnits': 'mm', 'modelUpAxis': 'Z',
        'modelToPrinterTranslationMm': translation.tolist(), 'sourceStlBoundsMm': bounds.tolist(),
        'declaredCommand': 'prusa-slicer --load resolved.ini --export-gcode --center 110,110 make.stl',
        'rotationDegrees': 0, 'scale': 1, 'basis': 'Single model bounding-box centering and placing its minimum Z on bed.'}
    region_profile = independent['profile']
    identities['regionProfileSha256'] = hashlib.sha256(json.dumps(region_profile,
        sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    require(identities['regionProfileSha256'] == independent.get('input', {}).get('resolvedProfileSha256'),
            'REGION_PROFILE_HASH_CHANGED')
    parameters = resolved_parameters(profile)
    consumer = LayerAssessment(prepare_regions(region_profile), parameters, translation)
    parsed = parse_gcode(gcode, consumer, parameters)
    return summarize(consumer, parsed, bounds, identities, transform)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--candidate-dir', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    require(args.output.name == 'toolpath-audit.json' and args.output.parent.resolve() == args.candidate_dir.resolve(),
            'OUTPUT_MUST_BE_CANDIDATE_TOOLPATH_REPORT')
    try:
        report = assess_candidate(args.candidate_dir)
    except Exception as error:
        reason = str(error) if isinstance(error, ValueError) and re.fullmatch(r'[A-Z0-9_]{1,100}', str(error)) else type(error).__name__
        report = {'schema': 'WORLDIFACT_PRUSA_REGION_TOOLPATH_V1', 'complete': False,
            'status': 'BLOCKED', 'pass': False, 'reason': reason,
            'printReady': False, 'physicalPrintVerified': False, 'geometryChanged': False}
    encoded = json.dumps(report, indent=2, allow_nan=False) + '\n'
    require(len(encoded) <= 262144, 'TOOLPATH_REPORT_SIZE_LIMIT')
    args.output.write_text(encoded)
    print(json.dumps({key: report[key] for key in ('complete', 'status', 'pass', 'printReady')}))
    return 0 if report.get('pass') else 2


if __name__ == '__main__':
    raise SystemExit(main())
