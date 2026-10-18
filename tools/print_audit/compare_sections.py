"""Plot actual triangle-plane sections; no model/image generation or browser."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import numpy as np

from tools.print_audit.audit import load_mesh, point_in_polygon, polygon_area, sha256


def draw_section(axis, mesh, level, color):
    section = mesh.section(plane_origin=[0, 0, level], plane_normal=[0, 0, 1])
    loops = [] if section is None else [p for p in section.discrete
        if np.allclose(p[0], p[-1], atol=1e-6, rtol=0)]
    areas = [polygon_area(p) for p in loops]
    depths = []
    for i, p in enumerate(loops):
        probes = p[::max(1, len(p)//128), :2]
        depths.append(sum(areas[j] > areas[i] and point_in_polygon(q, probes).all()
                          for j, q in enumerate(loops) if j != i))
    for i in sorted(range(len(loops)), key=lambda j: areas[j], reverse=True):
        p = loops[i]
        axis.fill(p[:, 0], p[:, 1], color=color if depths[i] % 2 == 0 else 'white',
                  edgecolor='#203047', linewidth=.55)
    axis.set_aspect('equal')
    axis.set_xlabel('X (mm)')
    axis.set_ylabel('Y (mm)')
    axis.grid(color='#dce2e8', linewidth=.45)
    axis.set_axisbelow(True)
    return {'planeZMm': level, 'closedContours': len(loops),
        'nestedVoidAreaMm2': sum(areas[i] for i in range(len(loops)) if depths[i] % 2 == 1),
        'materialSectionAreaMm2': sum(areas[i]*(1 if depths[i] % 2 == 0 else -1) for i in range(len(loops)))}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--reference', type=Path, required=True)
    p.add_argument('--candidate', type=Path, required=True)
    p.add_argument('--reference-offset-mm', type=float, required=True)
    p.add_argument('--candidate-offset-mm', type=float, required=True)
    p.add_argument('--candidate-scale', type=float, default=1)
    p.add_argument('--levels', type=float, nargs=3, default=[105, 165, 195])
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if not 1 <= a.candidate_scale <= 1.3:
        raise ValueError('CANDIDATE_SCALE_LIMIT')
    reference, _ = load_mesh(a.reference)
    candidate, _ = load_mesh(a.candidate)
    # Plot in source-space millimeters so scaling does not masquerade as a
    # changed silhouette. Physical section heights are still recorded.
    candidate.vertices[:, 2] -= a.candidate_offset_mm
    candidate.vertices /= a.candidate_scale
    reference.vertices[:, 2] -= a.reference_offset_mm
    levels = [z-a.reference_offset_mm for z in a.levels]
    colors = ['#aebac9', '#64af92']
    fig, axes = plt.subplots(3, 2, figsize=(11, 12))
    fig.subplots_adjust(left=.08, right=.98, bottom=.13, top=.92, hspace=.43, wspace=.24)
    rows = []
    for row, (name, level) in enumerate(zip(['Hip / hands', 'Upper chest', 'Head'], levels)):
        pair = []
        for col, (mesh, label) in enumerate([(reference, 'Previous MAKE'), (candidate, 'Current core candidate')]):
            info = draw_section(axes[row, col], mesh, level, colors[col])
            info['physicalPlaneZMm'] = a.levels[row] if col == 0 else level*a.candidate_scale+a.candidate_offset_mm
            pair.append(info)
            axes[row, col].set_title(f'{label}\n{name} · Source Z={level:.3f} mm', fontsize=11)
            axes[row, col].set_xlim((-18, 18) if row == 2 else (-49, 49))
            axes[row, col].set_ylim((-20, 20) if row == 2 else (-31, 31))
        rows.append({'name': name, 'sourcePlaneZMm': level, 'reference': pair[0], 'candidate': pair[1]})
    fig.suptitle('Actual model cross-sections: modeled material and voids', fontsize=16)
    fig.legend(handles=[Patch(facecolor=colors[0], edgecolor='#203047', label='Previous modeled material'),
                        Patch(facecolor=colors[1], edgecolor='#203047', label='Current modeled material'),
                        Patch(facecolor='white', edgecolor='#203047', label='Outside mesh material / modeled air')],
               loc='lower center', bbox_to_anchor=(.5, .015), ncols=3, fontsize=9)
    fig.text(.5, .065, 'Actual triangle-plane intersections. White is modeled air, not slicer infill.\n'
        'Registered source-space sections; printability and physical strength require separate checks.',
        ha='center', va='bottom', fontsize=9)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(a.output, dpi=180, facecolor='white')
    plt.close(fig)
    receipt = {'method': 'ACTUAL_TRIANGLE_PLANE_INTERSECTIONS', 'syntheticImageGeneration': False,
        'referenceSha256': sha256(a.reference), 'candidateSha256': sha256(a.candidate),
        'referenceFloorOffsetMm': a.reference_offset_mm, 'candidateFloorOffsetMm': a.candidate_offset_mm,
        'candidateScale': a.candidate_scale, 'plotCoordinateSpace': 'SOURCE_GROUNDED_MILLIMETERS_Z_UP',
        'rows': rows, 'pngSha256': sha256(a.output), 'printReady': False}
    a.output.with_suffix('.json').write_text(json.dumps(receipt, indent=2)+'\n')
    print(json.dumps(receipt))


if __name__ == '__main__':
    main()
