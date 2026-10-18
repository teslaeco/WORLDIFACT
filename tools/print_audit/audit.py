"""Independent, bounded manufacturing audit of GLB or millimeter STL inputs.

Unlike a closure check, configured material/clearance regions detect a hollow
core, exterior-open C-shaped cavities and accidental bridges. Source files are
never changed. Region coordinates are explicit Z-up millimeters.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from scipy.spatial import ConvexHull, QhullError
import trimesh
from trimesh.ray.ray_pyembree import RayMeshIntersector

MAX_BYTES = 512 * 1024**2
MAX_FACES = 2_500_000
MAX_VERTICES = 3_000_000
MAX_SECTIONS = 512
MAX_REGION_POINTS = 250_000


def require(value, message):
    if not value:
        raise ValueError(message)


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024**2), b''):
            h.update(block)
    return h.hexdigest()


def load_mesh(path):
    """Keep node transforms, weld exact positions only, and retain every face."""
    path = Path(path)
    require(0 < path.stat().st_size <= MAX_BYTES, 'INPUT_SIZE_LIMIT')
    require(path.suffix.lower() in ('.glb', '.stl'), 'GLB_OR_MM_STL_REQUIRED')
    if path.suffix.lower() == '.glb':
        scene = trimesh.load_scene(path, process=False, skip_materials=True,
                                   allow_remote=False, resolver={})
        mesh = scene.to_mesh()
        vertices = mesh.vertices * 1000.0
        vertices = np.column_stack((vertices[:, 0], -vertices[:, 2], vertices[:, 1]))
        frame = 'GLTF_METERS_Y_UP_TO_MILLIMETERS_Z_UP'
    else:
        mesh = trimesh.load_mesh(path, file_type='stl', process=False)
        vertices = mesh.vertices
        frame = 'STL_ASSUMED_MILLIMETERS_Z_UP'
    require(0 < len(mesh.faces) <= MAX_FACES, 'FACE_LIMIT')
    require(0 < len(vertices) <= MAX_VERTICES * 3, 'SOURCE_VERTEX_LIMIT')
    require(np.isfinite(vertices).all(), 'NONFINITE_VERTEX')
    # Texture seam duplicates may otherwise look like separate open surfaces.
    vertices, inverse = np.unique(vertices, axis=0, return_inverse=True)
    require(len(vertices) <= MAX_VERTICES, 'WELDED_VERTEX_LIMIT')
    mesh = trimesh.Trimesh(vertices=vertices, faces=inverse[mesh.faces], process=False)
    require(np.all(mesh.extents > 0) and np.all(mesh.extents <= 1000), 'DIMENSION_LIMIT_MM')
    return mesh, frame


def topology(mesh):
    faces = np.asarray(mesh.faces)
    edges = np.sort(np.concatenate((faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]])), axis=1)
    keys = (edges[:, 0].astype(np.uint64) << 32) | edges[:, 1].astype(np.uint64)
    del edges
    _, counts = np.unique(keys, return_counts=True)
    boundary, nonmanifold = int(np.count_nonzero(counts == 1)), int(np.count_nonzero(counts > 2))
    unique_edges = len(counts)
    del keys, counts
    duplicate_faces = len(faces) - len(np.unique(np.sort(faces, axis=1), axis=0))
    degenerate = int(np.count_nonzero(~mesh.nondegenerate_faces(height=1e-8)))
    # All face-connected components are reported; no largest-part shortcut.
    components = trimesh.graph.connected_components(mesh.face_adjacency,
        nodes=np.arange(len(faces)), min_len=1)
    result = {'vertices': len(mesh.vertices), 'faces': len(faces),
        'unreferencedVertices': len(mesh.vertices)-len(np.unique(faces)),
        'components': len(components), 'boundaryEdges': boundary,
        'nonManifoldEdges': nonmanifold, 'duplicateFaces': duplicate_faces,
        'degenerateFaces': degenerate, 'watertight': boundary == nonmanifold == 0,
        'consistentWinding': bool(mesh.is_winding_consistent),
        'volumeMm3': float(mesh.volume), 'boundsMm': mesh.bounds.tolist(),
        'dimensionsMm': mesh.extents.tolist(),
        'eulerCharacteristic': len(np.unique(faces)) - unique_edges + len(faces),
        'selfIntersections': 'NOT_EXHAUSTIVELY_ASSESSED'}
    result['structuralPass'] = bool(result['watertight'] and result['consistentWinding']
        and result['volumeMm3'] > 0 and duplicate_faces == degenerate == 0)
    mesh._cache.clear()
    return result


def point_in_polygon(polygon, points):
    """Even/odd containment, bounded batches, boundary-near points not certified."""
    a, b = polygon[:-1, :2], polygon[1:, :2]
    result = []
    for start in range(0, len(points), 32):
        x, y = points[start:start+32, 0, None], points[start:start+32, 1, None]
        crossing = ((a[:, 1] > y) != (b[:, 1] > y)) & (
            x < (b[:, 0]-a[:, 0])*(y-a[:, 1])/(b[:, 1]-a[:, 1]+1e-30)+a[:, 0])
        result.extend((crossing.sum(axis=1) % 2 == 1).tolist())
    return np.asarray(result, dtype=bool)


def polygon_area(p):
    return abs(float(np.dot(p[:-1, 0], p[1:, 1]) - np.dot(p[1:, 0], p[:-1, 1]))) / 2


def section_summary(mesh, z):
    section = mesh.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    if section is None:
        return {'zMm': float(z), 'contours': [], 'nestedVoidAreaMm2': 0.0, 'openPaths': 0}
    paths = section.discrete
    open_paths = sum(not np.allclose(p[0], p[-1], atol=1e-6, rtol=0) for p in paths)
    loops = [p for p in paths if np.allclose(p[0], p[-1], atol=1e-6, rtol=0)]
    require(len(loops) <= 2048, 'SECTION_CONTOUR_LIMIT')
    areas = [polygon_area(p) for p in loops]
    parents = []
    for i, p in enumerate(loops):
        probes = p[::max(1, len(p)//128), :2]
        parents.append([j for j, q in enumerate(loops) if i != j and areas[j] > areas[i]
                        and point_in_polygon(q, probes).all()])
    data = []
    for i, p in enumerate(loops):
        if parents[i]:
            continue
        inside = [j for j in range(len(loops)) if i in parents[j] and len(parents[j]) % 2 == 1]
        void = sum(areas[j] for j in inside)
        try:
            hull_area = float(ConvexHull(p[:, :2]).volume)
        except QhullError:
            hull_area = areas[i]
        data.append({'outerAreaMm2': areas[i], 'nestedVoidAreaMm2': void,
            'nestedContours': len(inside), 'envelopeAreaMm2': hull_area,
            'envelopeDeficitAreaMm2': max(0.0, hull_area - areas[i] + void),
            'boundsMm': [p[:, :2].min(axis=0).tolist(), p[:, :2].max(axis=0).tolist()]})
    return {'zMm': float(z), 'contours': data,
        'nestedVoidAreaMm2': sum(x['nestedVoidAreaMm2'] for x in data),
        'openPaths': int(open_paths),
        'containment': 'BOUNDARY_SAMPLE_NESTING_DIAGNOSTIC_NOT_EXHAUSTIVE'}


def section_scan(mesh, step_mm=1.0):
    require(math.isfinite(step_mm) and step_mm >= .25, 'SECTION_STEP_LIMIT')
    low, high = mesh.bounds[:, 2]
    count = int(math.ceil((high-low)/step_mm))
    require(0 < count <= MAX_SECTIONS, 'SECTION_COUNT_LIMIT')
    levels = np.linspace(low, high, count+1)
    levels = (levels[:-1] + levels[1:]) / 2
    rows = [section_summary(mesh, z) for z in levels]
    return {'stepMaximumMm': step_mm, 'count': len(rows), 'rows': rows,
        'openPathSections': sum(r['openPaths'] > 0 for r in rows),
        'sectionsWithNestedVoidsOver1Mm2': sum(r['nestedVoidAreaMm2'] > 1 for r in rows),
        'caution': 'Concavity can be intentional. C-shaped hollows need configured material regions; zero nested contours is not solid-core evidence.'}


def region_points(spec):
    if 'pointMm' in spec:
        point = np.asarray(spec['pointMm'], dtype=float)
        require(point.shape == (3,) and np.isfinite(point).all(), 'INVALID_POINT')
        return point[None, :]
    bounds = np.asarray(spec['boundsMm'], dtype=float)
    step = float(spec.get('spacingMm', 1.0))
    require(bounds.shape == (2, 3) and np.isfinite(bounds).all() and np.all(bounds[1] > bounds[0]), 'INVALID_REGION_BOUNDS')
    require(math.isfinite(step) and step >= .25, 'REGION_STEP_LIMIT')
    counts = np.maximum(1, np.ceil((bounds[1]-bounds[0])/step).astype(int))
    require(int(np.prod(counts)) <= MAX_REGION_POINTS, 'REGION_POINT_LIMIT')
    axes = [bounds[0, i] + (np.arange(counts[i])+.5)*(bounds[1, i]-bounds[0, i])/counts[i] for i in range(3)]
    points = np.stack(np.meshgrid(*axes, indexing='ij'), axis=-1).reshape(-1, 3)
    shape = spec.get('shape', 'box')
    require(shape in ('box', 'ellipsoid', 'ellipticCylinderZ'), 'INVALID_REGION_SHAPE')
    if shape != 'box':
        q = (points - bounds.mean(axis=0)) / ((bounds[1]-bounds[0])/2)
        points = points[(q[:, :2]**2).sum(axis=1) < 1] if shape == 'ellipticCylinderZ' else points[(q**2).sum(axis=1) < 1]
    require(0 < len(points) <= MAX_REGION_POINTS, 'EMPTY_OR_EXCESSIVE_REGION')
    return points


def probe_regions(mesh, specs, offset_mm=(0, 0, 0), region_scale=1.0):
    require(isinstance(specs, list) and len(specs) <= 128, 'REGION_COUNT_LIMIT')
    ray = RayMeshIntersector(mesh)
    offset = np.asarray(offset_mm, dtype=float)
    require(offset.shape == (3,) and np.isfinite(offset).all(), 'INVALID_REGION_OFFSET')
    require(math.isfinite(region_scale) and 1 <= region_scale <= 1.3, 'REGION_SCALE_LIMIT')
    results, total = [], 0
    for spec in specs:
        require(spec.get('expect') in ('material', 'empty'), 'INVALID_REGION_EXPECTATION')
        points = region_points(spec)
        if spec.get('physicalSizeFixed', False):
            require('boundsMm' in spec, 'FIXED_PHYSICAL_SIZE_REQUIRES_BOUNDS')
            center = np.asarray(spec['boundsMm'], dtype=float).mean(axis=0)
            points = points + center*(region_scale-1)
        else:
            points = points*region_scale
        points = points + offset
        total += len(points)
        require(total <= MAX_REGION_POINTS, 'TOTAL_REGION_POINT_LIMIT')
        inside = np.concatenate([ray.contains_points(points[i:i+4096]) for i in range(0, len(points), 4096)])
        matched = inside if spec['expect'] == 'material' else ~inside
        minimum = float(spec.get('minimumMatchFraction', 1.0))
        require(.9 <= minimum <= 1, 'REGION_MATCH_FRACTION_LIMIT')
        result = {'id': spec['id'], 'expect': spec['expect'], 'samples': len(points),
            'matched': int(matched.sum()), 'matchFraction': float(matched.mean()),
            'requiredFraction': minimum, 'pass': bool(matched.mean() >= minimum),
            'failedExamplesMm': points[~matched][:16].tolist(), 'definition': spec,
            'exhaustive': False}
        results.append(result)
    return {'method': 'EMBREE_ODD_EVEN_POINT_CONTAINMENT', 'samples': total, 'offsetMm': offset.tolist(),
        'regionScale': region_scale,
        'regions': results, 'pass': bool(results and all(r['pass'] for r in results))}


def thickness(mesh, threshold_mm=1.2, maximum_samples=50000):
    require(math.isfinite(threshold_mm) and .4 <= threshold_mm <= 10, 'THICKNESS_THRESHOLD_LIMIT')
    require(isinstance(maximum_samples, int) and 1 <= maximum_samples <= MAX_FACES, 'WALL_SAMPLE_LIMIT')
    selected = np.linspace(0, len(mesh.faces)-1, min(len(mesh.faces), maximum_samples), dtype=int)
    ray = RayMeshIntersector(mesh)
    normals, centers = mesh.face_normals[selected], mesh.triangles_center[selected]
    lengths, missing, smallest, missing_examples = [], 0, [], []
    for start in range(0, len(selected), 8192):
        n, c = normals[start:start+8192], centers[start:start+8192]
        origins = c - n*.002
        hits, indices, _ = ray.intersects_location(origins, -n, multiple_hits=False)
        values = np.linalg.norm(hits-origins[indices], axis=1) + .002
        lengths.extend(values.tolist())
        local = np.argsort(values)[:16]
        smallest.extend({'lengthMm': float(values[k]), 'faceIndex': int(selected[start+indices[k]]),
            'surfacePointMm': c[indices[k]].tolist(), 'opposingPointMm': hits[k].tolist(),
            'midpointMm': ((c[indices[k]]+hits[k])/2).tolist()} for k in local)
        smallest = sorted(smallest, key=lambda x: x['lengthMm'])[:16]
        missing += len(c)-len(indices)
        absent = np.setdiff1d(np.arange(len(c)), indices)
        missing_examples.extend({'faceIndex': int(selected[start+j]),
            'surfacePointMm': c[j].tolist(), 'inwardDirection': (-n[j]).tolist()}
            for j in absent[:max(0, 16-len(missing_examples))])
    values = np.asarray(lengths)
    low = int(np.count_nonzero(values < threshold_mm))
    return {'method': 'DETERMINISTIC_FACE_NORMAL_INTERIOR_CHORDS', 'samples': len(selected),
        'hits': len(values), 'missingHits': missing, 'minimumMm': float(values.min()) if len(values) else None,
        'thresholdMm': threshold_mm, 'belowThreshold': low,
        'countsBelowMm': {str(t): int(np.count_nonzero(values < t)) for t in (.4, .8, 1.2, 1.35, 1.8, 2.5)},
        'smallestMeasuredChords': smallest,
        'missingRayExamples': missing_examples,
        'allFaceCentroids': len(selected) == len(mesh.faces), 'exhaustive': False,
        'pass': bool(len(values) and low == missing == 0),
        'caution': 'Local chord measurements do not prove a filled body or continuous global minimum thickness.'}


def audit(mesh, profile, checkpoint=None):
    require(isinstance(profile, dict), 'PROFILE_OBJECT_REQUIRED')
    report = {'schema': 'WORLDIFACT_INDEPENDENT_PRINT_AUDIT_V1', 'printReady': False,
        'physicalPrintVerified': False, 'slicerVerifiedByThisAudit': False,
        'profile': profile, 'complete': False}
    def save(name, value):
        report[name] = value
        if checkpoint:
            checkpoint(report)
    save('topology', topology(mesh))
    save('sections', section_scan(mesh, float(profile.get('sectionStepMm', 1.0))))
    save('regions', probe_regions(mesh, profile.get('regions', []), profile.get('regionOffsetMm', [0, 0, 0]),
                                 float(profile.get('regionScale', 1.0))))
    save('thickness', thickness(mesh, float(profile.get('thicknessMm', 1.2)), int(profile.get('wallSamples', 50000))))
    reasons = []
    if not report['topology']['structuralPass']:
        reasons.append('TOPOLOGY_FAILED')
    expected = profile.get('expectedComponents', 1)
    if expected is not None and report['topology']['components'] != expected:
        reasons.append('COMPONENT_COUNT_MISMATCH')
    if report['sections']['openPathSections']:
        reasons.append('OPEN_SECTION_PATHS')
    regions = report['regions']['regions']
    if not any(r['expect'] == 'material' for r in regions):
        reasons.append('SOLID_CORE_NOT_ASSESSED')
    if profile.get('requireClearanceEvidence', True) and not any(r['expect'] == 'empty' for r in regions):
        reasons.append('CLEARANCES_NOT_ASSESSED')
    if any(not r['pass'] for r in regions):
        reasons.append('CONFIGURED_MATERIAL_OR_CLEARANCE_FAILED')
    if not report['thickness']['pass']:
        reasons.append('THICKNESS_SAMPLE_FAILED_OR_INCOMPLETE')
    report.update(complete=True, failureReasons=reasons,
        configuredChecksPass=not reasons,
        status='CONFIGURED_CHECKS_PASS_NOT_PRINT_CERTIFICATION' if not reasons else 'REJECTED_OR_UNASSESSED')
    if checkpoint:
        checkpoint(report)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('input', type=Path)
    parser.add_argument('--profile', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--region-offset-mm', nargs=3, type=float)
    parser.add_argument('--region-scale', type=float)
    args = parser.parse_args()
    require(args.output.resolve() != args.input.resolve(), 'OUTPUT_MUST_NOT_REPLACE_INPUT')
    require(args.output.resolve() != args.profile.resolve(), 'OUTPUT_MUST_NOT_REPLACE_PROFILE')
    require(args.profile.stat().st_size <= 65536, 'PROFILE_SIZE_LIMIT')
    profile = json.loads(args.profile.read_text())
    if args.region_offset_mm is not None:
        profile['regionOffsetMm'] = args.region_offset_mm
    if args.region_scale is not None:
        profile['regionScale'] = args.region_scale
    original_hash = sha256(args.input)
    mesh, frame = load_mesh(args.input)
    identity = {'file': args.input.name, 'sha256': original_hash, 'frame': frame,
        'profileSha256': sha256(args.profile), 'auditorSha256': sha256(Path(__file__)), 'sourceMutated': False}
    identity['resolvedProfileSha256'] = hashlib.sha256(json.dumps(profile, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    def checkpoint(report):
        payload = {**report, 'input': identity}
        temporary = args.output.with_suffix(args.output.suffix+'.tmp')
        temporary.write_text(json.dumps(payload, indent=2)+'\n')
        temporary.replace(args.output)
    try:
        report = audit(mesh, profile, checkpoint)
        require(sha256(args.input) == original_hash, 'SOURCE_CHANGED_DURING_AUDIT')
        identity['sourceFileUnchangedAtCompletion'] = True
        checkpoint(report)
    except Exception as error:
        prior = json.loads(args.output.read_text()) if args.output.exists() else {'input': identity}
        prior.update(complete=False, printReady=False, error=type(error).__name__+': '+str(error))
        args.output.write_text(json.dumps(prior, indent=2)+'\n')
        raise
    print(json.dumps({'report': str(args.output), 'status': report['status'],
        'failureReasons': report['failureReasons'], 'inputSha256': original_hash}))
    raise SystemExit(0 if report['configuredChecksPass'] else 2)


if __name__ == '__main__':
    main()
