"""Read back STL and 3MF containers and physical dimensions, without changing them."""
import json
from pathlib import Path
import sys
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.runpod_h100_print.collect import inspect_stl, inspect_3mf
from tools.print_cpu.neutral_glb import read_neutral


def main():
    root = Path(sys.argv[1])
    report = json.loads((root / 'repair-qa.json').read_text())
    identity = next(item for item in report['files'] if item['name'] == 'make.glb')
    xyz, indices = read_neutral(root / 'make.glb', identity['sha256'], report['triangles'])
    glb_mm = (xyz.max(axis=0) - xyz.min(axis=0)) * 1000
    stl, three = inspect_stl(root / 'make.stl', None), inspect_3mf(root / 'make.3mf', None)
    passed = all(item['triangles'] == report['triangles'] and np.allclose(item['dimensionsMm'], glb_mm, rtol=0, atol=.01) for item in (stl, three))
    evidence = {'pass': bool(passed), 'sourceGlbSha256': identity['sha256'], 'stl': stl, 'threeMf': three,
        'glbDimensionsMm': glb_mm.tolist(), 'geometryChanged': False,
        'scope': 'Container, units, triangle count, finite coordinates and physical bounds; not exhaustive triangle equivalence.', 'printReady': False}
    (root / 'export-qa.json').write_text(json.dumps(evidence, indent=2) + '\n')
    if not passed:
        raise ValueError('EXPORT_SCALE_OR_COUNT_MISMATCH')


if __name__ == '__main__':
    main()
