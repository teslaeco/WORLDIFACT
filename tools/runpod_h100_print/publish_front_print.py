"""Publish the separately reviewed native-front result without replacing earlier models."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools/runpod_worker'))
from tools.runpod_h100_print import publish as prior
from storage import S3Store

MARKER = ROOT / 'ops/ROBOT_FRONT_PRINT_PREVIEW_20261018.json'
ORIGIN = prior.ORIGIN


def manifest(marker, assets):
    result = prior.manifest_from(marker, assets, marker['qa'])
    result.update(id=marker['id'], notes=marker['display']['notes'])
    return result


def package(destination):
    marker = json.loads(MARKER.read_text())
    assert marker['jobId'] == 'd64ab0c5-d386-4ac4-8171-18d5b4d13d48'
    assert marker['scope'] == 'e80449858e15a35a78db978aad3d442f7c7c596a73c488e2631acfeaaa9c3e2d'
    assert marker['path'] == 'robot-front-print-v2' and not marker['printReady'] and not marker['visualAccepted']
    expected = prior.PUBLIC_BASE | (prior.PUBLIC_MAKE if marker['qa']['make']['status'] == 'REVIEW_REQUIRED' else set())
    assert {a['name'] for a in marker['assets']} == expected
    store = S3Store.from_env()
    prefix = f"jobs/{marker['scope']}/{marker['jobId']}/"
    raw = store.read(prefix+'result.json', 262144)
    assert hashlib.sha256(raw).hexdigest() == marker['resultSha256']
    result = json.loads(raw)
    assert result['jobId'] == marker['jobId'] and result['scope'] == marker['scope']
    by_key = {a['key']: a for a in result['artifacts']}
    qa_item = by_key[prefix+'outputs/print-qa.json']
    qa_raw = store.read(qa_item['key'],262144)
    assert len(qa_raw) == qa_item['bytes'] and hashlib.sha256(qa_raw).hexdigest() == qa_item['sha256']
    qa = json.loads(qa_raw)
    assert qa['sourceSha256'] == by_key[prefix+'raw/surface.glb']['sha256']
    assert marker['qa']['game']['topology'] == prior.topology(qa['gameGeometry'])
    assert marker['qa']['game']['triangles'] == qa['gameGeometry']['input']['triangles']
    assert marker['qa']['make']['status'] == qa['status'] == result['makeStatus']
    if qa['makeArtifactsExported']:
        assert marker['qa']['make']['topology'] == prior.topology(qa['makeGeometry'])
        assert marker['qa']['make']['thickness'] == {k:qa['wallThickness'][k] for k in ('status','minimumSampledMm')}
    cleanup = store.read(prefix+'independent-cleanup.json',262144)
    assert json.loads(cleanup)['deleted'] is True
    destination = Path(destination); destination.mkdir()
    (destination/'assets').mkdir()
    assets = {}
    with tempfile.TemporaryDirectory() as tmp:
        for item in marker['assets']:
            assert item['key'] == prefix+item['name']
            assert by_key[item['key']] == {k:v for k,v in item.items() if k != 'name'}
            path = Path(tmp)/Path(item['name']).name
            prior.collect.download(store.client, store.bucket, item, path)
            if item['name'] == 'outputs/game.glb':
                measured = prior.collect.inspect_glb(path,textured=True,height_mm=200)
                assert measured['triangles'] == marker['qa']['game']['triangles']
                assert marker['qa']['game']['texture'] == {'width':8192,'height':8192,'sizeVerified':True,'origin':'NATIVE_BAKE'}
                import numpy as np
                assert np.allclose(measured['dimensionsMm'],marker['qa']['game']['dimensionsMm'],rtol=0,atol=.01)
                prior.game_scale(measured,qa['gameGeometry'])
            elif item['name'].endswith('.png'):
                prior.collect.inspect_png(path,(768,960))
            assets[item['name']] = prior.package_asset(path, item, destination/'assets')
        for name in prior.VIEWER_FILES:
            shutil.copyfile(ROOT/prior.PUBLIC_PATH/name, destination/name)
        page = destination/'index.html'
        page.write_text(page.read_text().replace('Robot print experiment', 'Robot — native-front reconstruction')
            .replace('Robot print experiment.', 'Robot — native-front reconstruction.')
            .replace('Inspect the published geometry and materials, then explore its separately assessed print candidate.',
                     'Inspect the newly generated geometry and its separately assessed print candidate.'))
        prior.write_json(destination/'manifest.json', manifest(marker, assets), mode=0o644)
        prior.validate_viewer_manifest(destination)
    files = prior.public_inventory(destination)
    prior.verify_package(destination, files)
    return {'page': ORIGIN+'/'+marker['path']+'/', 'files': files,
            'gameSha256': assets['outputs/game.glb']['sha256'], 'printReady': False, 'visualAccepted': False}


def main():
    p=argparse.ArgumentParser();p.add_argument('command',choices=['package']);p.add_argument('--package',required=True);p.add_argument('--receipt',required=True)
    a=p.parse_args()
    result=package(a.package)
    Path(a.receipt).write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='files'}))


if __name__ == '__main__':
    main()
