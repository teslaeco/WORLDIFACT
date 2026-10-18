"""Create the initial gallery input from already authenticated local MAKE files.

The output contains private local paths. It is an operator input, never a public
asset or tracked model manifest. The builder publishes only curated public facts.
"""
import argparse
import hashlib
import json
from pathlib import Path


def file_record(path):
    with path.open('rb') as stream:
        sha = hashlib.file_digest(stream, 'sha256').hexdigest()
    return {'path': str(path.resolve()), 'bytes': path.stat().st_size, 'sha256': sha}


def create(make_dir, version_id):
    root = Path(make_dir)
    f = lambda name: file_record(root / name)
    return {'schemaVersion': 1, 'galleryId': 'print-tests',
            'baseline': {'origin': 'https://worldifact.xodobrox.workers.dev', 'versionId': version_id},
            'models': [{'id': 'robot-front-make-v1', 'kind': 'MAKE',
                'title': 'Robot / first FDM repair',
                'summary': 'Earlier manufacturing derivative with a base and thickened details. Internal cavities and surface quality still require repair; compare its actual geometry with later tests.',
                'sourceGameUrl': '/robot-front-print-v2/',
                'sourceGameSha256': 'a3c41ef62a160415de67458b0015a76350a1d58bab9d6880589bd039dd6377e5',
                'geometryReport': f('repair-qa.json'), 'slicerReport': f('slicer-qa.json'),
                'renderReceipt': f('visual-result.json'), 'resolvedProfile': f('resolved.ini'),
                'profile': {'process': 'FDM', 'material': 'PLA', 'nozzleMm': .4, 'layerHeightMm': .2,
                    'perimeters': 4, 'infillPercent': 20, 'infillPattern': 'gyroid', 'supports': True,
                    'brimMm': 6, 'printer': 'PROVISIONAL_GENERIC_NOT_SELECTED_PRINTER'},
                'cavityAssessment': {'status': 'RESIDUAL_INTERNAL_VOIDS',
                    'summary': 'Cross-section review found large internal empty regions, including the torso and head. Closed topology and completed slicing did not detect or remove these regions. Further geometry repair is required.',
                    'method': 'Independent mesh cross-section review; topology and normal-chord measurements assessed separately.',
                    'reviewedAt': '2026-10-19'},
                'assets': {'glb': f('make.glb'), 'stl': f('make.stl'), 'threeMf': f('make.3mf'),
                    'blend': f('make.blend'), 'renders': [{'view': view, 'file': f('make_' + view + '.png')}
                        for view in ('three_quarter', 'front', 'back')]}}],
            'existingTests': [
                {'title': 'Robot / native-front reconstruction', 'kind': 'GAME', 'url': '/robot-front-print-v2/',
                 'summary': 'Original native-front generation with 991,118 triangles and 8K material atlases. It is not the repaired MAKE mesh.'},
                {'title': 'Robot / four-view reconstruction', 'kind': 'GAME', 'url': '/robot-four-view-v1/',
                 'summary': 'Retained earlier generation for visual comparison. Its structural export was refused.'},
                {'title': 'Robot / first H100 experiment', 'kind': 'GAME', 'url': '/h100-print-experiment/',
                 'summary': 'Retained first H100 reconstruction and its originally published assessment.'}
            ]}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--make-dir', required=True)
    parser.add_argument('--baseline-version', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    Path(args.output).write_text(json.dumps(create(args.make_dir, args.baseline_version), indent=2) + '\n')
