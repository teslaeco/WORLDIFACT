"""Scoped visible-front depth comparison, excluding the base and new-only rays.

This is not a global Hausdorff/fidelity certificate. It compares first-hit depth
on fixed anatomical front patches where the original GAME has a front-facing
surface before its Y=0 midplane. Newly filled surfaces with no qualifying source
hit do not enter the displacement statistics; their count is retained.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from trimesh.ray.ray_pyembree import RayMeshIntersector

from tools.print_audit.audit import load_mesh, sha256


PATCHES = [
    ('head-front', [-8, 8, 185, 197]),
    ('armored-chest-front', [-20, -7, 143, 165]),
    ('armored-thigh-front', [-23, -7, 74, 99]),
    ('armored-calf-front', [-25, -7, 30, 58]),
    ('armored-forearm-front', [-42, -32, 120, 139]),
    ('mechanical-thigh-front', [8, 23, 74, 99]),
]


def first_hits(ray, origins, directions, faces):
    points, ids, triangles = ray.intersects_location(origins, directions, multiple_hits=False)
    locations = np.full((len(origins), 3), np.nan)
    normal_y = np.full(len(origins), np.nan)
    locations[ids] = points
    normal_y[ids] = faces[triangles, 1]
    return locations, normal_y


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--source-game', required=True, type=Path)
    p.add_argument('--candidate', required=True, type=Path)
    p.add_argument('--candidate-offset-mm', required=True, type=float)
    p.add_argument('--candidate-scale', default=1.0, type=float)
    p.add_argument('--output', required=True, type=Path)
    a = p.parse_args()
    if not 1 <= a.candidate_scale <= 1.3:
        raise ValueError('CANDIDATE_SCALE_LIMIT')
    source, _ = load_mesh(a.source_game)
    source_floor = float(source.bounds[0, 2])
    source.vertices[:, 2] -= source_floor
    candidate, _ = load_mesh(a.candidate)
    candidate.vertices[:, 2] -= a.candidate_offset_mm
    candidate.vertices /= a.candidate_scale
    source_ray, candidate_ray = RayMeshIntersector(source), RayMeshIntersector(candidate)
    rows = []
    for name, (xmin, xmax, zmin, zmax) in PATCHES:
        xs, zs = np.arange(xmin+.375, xmax, .75), np.arange(zmin+.375, zmax, .75)
        xx, zz = np.meshgrid(xs, zs)
        origins = np.column_stack((xx.ravel(), np.full(xx.size, -100.0), zz.ravel()))
        directions = np.tile([0.0, 1.0, 0.0], (len(origins), 1))
        old, old_normals = first_hits(source_ray, origins, directions, source.face_normals)
        new, _ = first_hits(candidate_ray, origins, directions, candidate.face_normals)
        source_qualified = np.isfinite(old[:, 1]) & (old[:, 1] < 0) & (old_normals < -.1)
        matched = source_qualified & np.isfinite(new[:, 1])
        changes = new[matched, 1]-old[matched, 1]
        absolute = np.abs(changes)
        rows.append({'patch': name, 'boundsSourceXZMm': [xmin, xmax, zmin, zmax],
            'rays': len(origins), 'qualifyingSourceFrontHits': int(source_qualified.sum()),
            'matched': int(matched.sum()), 'missingCandidateSurface': int(np.count_nonzero(source_qualified & ~matched)),
            'newOnlyOrUnqualifiedSourceRaysExcluded': int(np.count_nonzero(~source_qualified & np.isfinite(new[:, 1]))),
            'medianAbsoluteDepthChangeMm': float(np.median(absolute)) if len(absolute) else None,
            'p95AbsoluteDepthChangeMm': float(np.quantile(absolute, .95)) if len(absolute) else None,
            'maximumAbsoluteDepthChangeMm': float(absolute.max()) if len(absolute) else None,
            'meanSignedDepthChangeMm': float(changes.mean()) if len(changes) else None,
            'changesOver3Mm': int(np.count_nonzero(absolute > 3))})
    result = {'method': 'QUALIFIED_SOURCE_FRONT_PATCH_ORTHOGRAPHIC_FIRST_HIT_DEPTH',
        'sourceGameSha256': sha256(a.source_game), 'candidateSha256': sha256(a.candidate),
        'sourceGroundingMm': source_floor, 'candidateFloorOffsetMm': a.candidate_offset_mm,
        'candidateScale': a.candidate_scale, 'coordinateSpace': 'GROUNDED_SOURCE_MILLIMETERS',
        'sampleSpacingMm': .75, 'baseExcluded': True, 'newOnlySurfacesExcluded': True,
        'caution': 'Scoped front-panel depth measurements, not full-surface nearest distance or global fidelity. Source fragmentation can affect coverage. Negative signed change means an outward shift toward the front camera. No raw-reference pixel/camera calibration is claimed.',
        'patches': rows, 'geometricFidelityAccepted': False, 'printReady': False}
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
