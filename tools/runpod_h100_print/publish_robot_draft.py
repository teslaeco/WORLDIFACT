"""Publish the owner's explicitly requested rejected-result preview, never print approval."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools/runpod_worker'))
from tools.runpod_h100_print import publish as prior
from storage import S3Store

MARKER = ROOT / 'ops/ROBOT_DRAFT_PREVIEW_20261018.json'
ORIGIN = prior.ORIGIN


def manifest(marker, assets):
    return {'schemaVersion': 1, 'id': marker['id'], 'title': 'Four-view robot — working draft',
        'summary': 'Actual generated robot with 8K textures. Reference fidelity failed; this version is not suitable for 3D printing.',
        'publishedAt': marker['ownerRequestedDraftPublicationAt'],
        'profile': {'process': 'FDM', 'material': 'PLA', 'heightMm': 200},
        'approvals': {k: False for k in prior.collect.APPROVALS},
        'models': {'game': {'asset': assets['outputs/game.glb'], 'triangles': 963222,
            'dimensionsMm': [86.1364379525, 199.9999880791, 37.0621047914],
            'topology': {'status': 'FAIL', 'componentCount': 1815, 'boundaryEdges': 161297},
            'texture': {'width': 8192, 'height': 8192, 'sizeVerified': True, 'origin': 'NATIVE_BAKE'}},
        'make': {'status': 'REFUSED', 'reason': 'Open and non-manifold mesh. Structural repair, wall thickness and slicing have not passed.',
            'asset': None, 'downloads': None, 'triangles': None, 'dimensionsMm': None,
            'topology': {'status': 'FAIL', 'componentCount': 1815, 'boundaryEdges': 161297},
            'thickness': {'status': 'UNKNOWN', 'minimumSampledMm': None}}},
        'renders': [{'view': v, 'pbr': assets['outputs/pbr_'+v+'.png'],
                     'clay': assets['outputs/clay_'+v+'.png']} for v in prior.VIEWS],
        'notes': ['Published at the owner’s request for inspection, despite the failed fidelity review.',
            'Green armor and the intended half-armored construction were not faithfully reconstructed.',
            'The GLB is the new four-view result, not the preserved earlier V1 model.',
            'The 200 mm height is a provisional inspection scale, not a manufacturing specification.',
            'Raw decoder, original GLB and source BLEND remain preserved privately. No manufacturing files are approved.']}


def package(destination):
    marker = json.loads(MARKER.read_text())
    assert marker['jobId'] == '44de88be-b2a4-4ff7-8d59-4eb0af9496da'
    assert marker['path'] == 'robot-four-view-v1' and not marker['printReady'] and not marker['visualAccepted']
    assert {a['name'] for a in marker['assets']} == prior.PUBLIC_BASE
    store = S3Store.from_env()
    prefix = f"jobs/{marker['scope']}/{marker['jobId']}/"
    raw = store.read(prefix+'result.json', 262144)
    assert hashlib.sha256(raw).hexdigest() == marker['resultSha256']
    by_key = {a['key']: a for a in json.loads(raw)['artifacts']}
    destination = Path(destination); destination.mkdir()
    (destination/'assets').mkdir()
    assets = {}
    with tempfile.TemporaryDirectory() as tmp:
        for item in marker['assets']:
            assert item['key'] == prefix+item['name']
            assert by_key[item['key']] == {k:v for k,v in item.items() if k != 'name'}
            path = Path(tmp)/Path(item['name']).name
            prior.collect.download(store.client, store.bucket, item, path)
            assets[item['name']] = prior.package_asset(path, item, destination/'assets')
        for name in prior.VIEWER_FILES:
            shutil.copyfile(ROOT/prior.PUBLIC_PATH/name, destination/name)
        page = destination/'index.html'
        page.write_text(page.read_text().replace('Robot print experiment', 'Four-view robot — working draft')
            .replace('Robot print experiment.', 'Four-view robot — working draft.')
            .replace('Inspect the published geometry and materials, then explore its separately assessed print candidate.',
                     'Inspect the actual generated robot. Working draft — not suitable for 3D printing.'))
        prior.write_json(destination/'manifest.json', manifest(marker, assets), mode=0o644)
        prior.validate_viewer_manifest(destination)
    files = prior.public_inventory(destination)
    prior.verify_package(destination, files)
    return {'page': ORIGIN+'/'+marker['path']+'/', 'files': files,
            'gameSha256': assets['outputs/game.glb']['sha256'], 'printReady': False, 'visualAccepted': False}


def live(destination, receipt):
    root = Path(destination)
    manifest_data = prior.verify_package(root, receipt['files'])
    for item in receipt['files']:
        name = '' if item['path'] == 'index.html' else item['path']
        req = urllib.request.Request(receipt['page']+name, headers={'Accept-Encoding':'identity'})
        with urllib.request.urlopen(req, timeout=60) as response:
            assert response.status == 200 and response.geturl() == receipt['page']+name
            data = response.read(item['bytes']+1)
        assert len(data) == item['bytes'] and hashlib.sha256(data).hexdigest() == item['sha256']
    # The immutable per-part hashes above and validated local full-model hash
    # prove the same joined bytes; no unverified model URL is delivered.
    assert manifest_data['models']['game']['asset']['sha256'] == receipt['gameSha256']
    return {**receipt, 'actualPublicGetVerified': True, 'browserVisualCheck': 'BLOCKED_EXISTING_BROWSER_RESTRICTION'}


def main():
    p=argparse.ArgumentParser();p.add_argument('command',choices=['package','live']);p.add_argument('--package',required=True);p.add_argument('--receipt',required=True)
    a=p.parse_args()
    if a.command == 'package':
        result=package(a.package)
    else:
        result=live(a.package,json.loads(Path(a.receipt).read_text()))
    Path(a.receipt).write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='files'}))


if __name__ == '__main__':
    main()
