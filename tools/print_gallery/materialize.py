"""Read only the pinned existing R2 results selected for a public gallery build.

This module cannot generate models, create Runpod infrastructure or mutate R2.
Private receipts remain in the runner temporary directory, never public assets.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools/runpod_worker'))
from storage import S3Store
from tools.runpod_h100_print.collect import download
from tools.print_gallery.build import require, SHA, ID, ORIGIN, MAX_CANDIDATES
from tools.print_gallery.make_input import create, file_record

BASELINE = 'f626baa1-667a-436c-a975-e0a641870d79'
MARKER_ID = 'overnight-print-gallery-20261019'
MODEL_FIELDS = {'id', 'title', 'summary', 'sourceGameUrl', 'sourceGameSha256', 'profile', 'cavityAssessment'}
TEST_MODEL_FIELDS = {'id', 'title', 'summary', 'sourceGameUrl', 'sourceGameSha256', 'kind', 'status'}
TEST_FILES = ('make.glb', 'make_front.png', 'make_three_quarter.png', 'make_back.png', 'test-qa.json', 'visual-result.json')
ARTIFACT_MIMES = {
    '.glb': {'model/gltf-binary', 'application/octet-stream'},
    '.stl': {'model/stl', 'application/octet-stream'},
    '.3mf': {'model/3mf', 'application/octet-stream'},
    '.blend': {'application/octet-stream'},
    '.png': {'image/png', 'application/octet-stream'},
    '.json': {'application/json', 'application/octet-stream'},
    '.ini': {'application/octet-stream'},
}
FILES = ('make.glb', 'make.stl', 'make.3mf', 'make.blend', 'make_front.png',
         'make_three_quarter.png', 'make_back.png', 'repair-qa.json', 'slicer-qa.json',
         'visual-result.json', 'resolved.ini')
OPTIONAL_QA = {'independent-audit.json': 'independentAudit', 'toolpath-audit.json': 'toolpathAudit'}


def object_key(value):
    require(type(value) is str and len(value) <= 900 and re.fullmatch(
        r'jobs/[0-9a-f]{64}/[0-9a-f-]{36}/manufacturing/[a-zA-Z0-9_./-]+', value)
        and '..' not in value and '//' not in value, 'Private object key is outside manufacturing results')
    return value


def receipt_identity(spec):
    require(type(spec) is dict and set(spec) == {'key', 'bytes', 'sha256'}, 'Pinned receipt identity required')
    object_key(spec['key'])
    require(type(spec['bytes']) is int and 0 < spec['bytes'] <= 2 * 1024 * 1024
            and type(spec['sha256']) is str and SHA.fullmatch(spec['sha256']), 'Invalid pinned receipt bounds')
    return spec


def load_receipt(store, spec, target):
    receipt_identity(spec)
    raw = store.read(spec['key'], spec['bytes'])
    require(type(raw) is bytes and len(raw) == spec['bytes']
            and hashlib.sha256(raw).hexdigest() == spec['sha256'], 'Private receipt bytes do not match the reviewed fingerprint')
    result = json.loads(raw)
    require(type(result) is dict, 'Private result must be an object')
    with Path(target).open('xb') as output:
        output.write(raw)
    return result


def artifact_record(record, prefix, expected_name=None):
    require(type(record) is dict and set(record) == {'key', 'bytes', 'sha256', 'mime'}, 'Exact artifact record required')
    object_key(record['key'])
    require(record['key'].startswith(prefix), 'Artifact escapes its reviewed result prefix')
    if expected_name is not None:
        require(Path(record['key']).name == expected_name, 'Artifact file role differs from its original object name')
    require(type(record['bytes']) is int and 0 < record['bytes'] <= 512 * 1024 * 1024
            and type(record['sha256']) is str and SHA.fullmatch(record['sha256'])
            and record['mime'] in ARTIFACT_MIMES.get(Path(record['key']).suffix, set()),
            'Artifact bounds or MIME are invalid')
    return record


def validate_marker(value):
    require(type(value) is dict and set(value) == {'schemaVersion', 'id', 'baselineVersionId', 'priorMake', 'candidates'},
            'Unknown gallery activation fields')
    require(value['schemaVersion'] == 1 and value['id'] == MARKER_ID and value['baselineVersionId'] == BASELINE
            and value['priorMake'] is True, 'Pinned additive release and retained MAKE are required')
    require(type(value['candidates']) is list and len(value['candidates']) <= MAX_CANDIDATES, 'Candidate limit exceeded')
    ids = ['robot-front-make-v1']
    for candidate in value['candidates']:
        require(type(candidate) is dict and set(candidate) == {'variantId', 'receipt', 'model'}, 'Invalid candidate selection')
        require(type(candidate['variantId']) is str and ID.fullmatch(candidate['variantId']), 'Invalid result variant ID')
        receipt_identity(candidate['receipt'])
        model = candidate['model']
        require(type(model) is dict and set(model) in (MODEL_FIELDS, TEST_MODEL_FIELDS) and ID.fullmatch(model.get('id', '')),
                'Invalid public candidate metadata')
        if set(model) == TEST_MODEL_FIELDS:
            require(model['kind'] == 'TEST' and model['status'] in ('FAILED_GEOMETRY', 'UNSLICED'), 'Invalid experimental export status')
        require(model['id'] == candidate['variantId'], 'Public identity differs from CPU result identity')
        require(SHA.fullmatch(model.get('sourceGameSha256', '')), 'Original source fingerprint required')
        ids.append(model['id'])
    require(len(ids) == len(set(ids)), 'Duplicate candidate identity')
    return value


def activation_template(candidates=()):
    """Return operator-review data only; callers decide whether to save/activate it."""
    return {'schemaVersion': 1, 'id': MARKER_ID, 'baselineVersionId': BASELINE,
            'priorMake': True, 'candidates': list(candidates)}


def prior_make(store, target):
    target.mkdir(mode=0o700)
    recipe = json.loads((Path(__file__).with_name('prior_make_recipe.json')).read_text())
    receipts = {}
    for role, filename in (('geometry', 'cpu-result.json'), ('visual', 'visual-result.json')):
        receipts[role] = load_receipt(store, recipe['receipts'][role], target / filename)
    require(receipts['geometry']['sourceSha256'] == recipe['sourceGameSha256']
            and receipts['geometry']['finalGroup'] == 'refined-2'
            and receipts['geometry']['sliceCompleted'] is True
            and receipts['geometry']['printReady'] is False, 'Original MAKE result identity changed')
    require(receipts['visual']['sourceGlbSha256'] == 'ef64bafccecdb0c148b4cb056784ed68b168d8845e0685bb63d268679046829c'
            and receipts['visual']['renderCompleted'] is True and receipts['visual']['geometryRegenerated'] is False,
            'Original MAKE visual evidence changed')
    prefix = recipe['receipts']['geometry']['key'].rsplit('/', 1)[0] + '/'
    for selected in recipe['files']:
        name, role = selected['name'], selected['receipt']
        require(name in FILES and Path(name).name == name, 'Private filename rejected')
        spec = artifact_record({k: v for k, v in selected.items() if k not in ('name', 'receipt')}, prefix, name)
        require(spec in receipts[role]['files'], 'Pinned file absent from the actual private receipt')
        download(store.client, store.bucket, spec, target / name)
    return create(target, BASELINE)['models'][0]


def candidate_make(store, selected, target):
    target.mkdir(mode=0o700)
    receipt = load_receipt(store, selected['receipt'], target / 'private-result.json')
    variants = receipt.get('variants', [receipt])
    require(type(variants) is list, 'Variant receipt required')
    matches = [item for item in variants if item.get('id') == selected['variantId']]
    require(len(matches) == 1, 'Selected variant missing or ambiguous')
    variant = matches[0]
    is_test = selected['model'].get('kind') == 'TEST'
    require(variant.get('sourceSha256') == selected['model']['sourceGameSha256']
            and variant.get('printReady') is False and variant.get('renderCompleted') is True,
            'Selected candidate has incomplete or mismatched CPU evidence')
    if not is_test:
        require(variant.get('topologyPassed') is True and variant.get('sliceCompleted') is True,
                'MAKE publication requires its actual topology and slicing evidence')
    final_files = variant.get('finalFiles')
    names = TEST_FILES if is_test else FILES
    require(type(final_files) is dict and set(names) <= set(final_files), 'Final candidate files are incomplete')
    if not is_test:
        names += tuple(name for name in OPTIONAL_QA if name in final_files)
    prefix = selected['receipt']['key'].rsplit('/', 1)[0] + '/'
    recorded = variant.get('files', []) + receipt.get('files', [])
    for name in names:
        spec = artifact_record(final_files[name], prefix, name)
        require(spec in recorded, 'Final file is absent from the authenticated file inventory')
        download(store.client, store.bucket, spec, target / name)
    model = dict(selected['model'])
    f = lambda name: file_record(target / name)
    if is_test:
        model.update(testReport=f('test-qa.json'), renderReceipt=f('visual-result.json'),
                     assets={'glb': f('make.glb'), 'renders': [{'view': view, 'file': f('make_' + view + '.png')}
                         for view in ('three_quarter', 'front', 'back')]})
        return model
    model.update(kind='MAKE', geometryReport=f('repair-qa.json'), slicerReport=f('slicer-qa.json'),
                 renderReceipt=f('visual-result.json'), resolvedProfile=f('resolved.ini'),
                 assets={'glb': f('make.glb'), 'stl': f('make.stl'), 'threeMf': f('make.3mf'),
                         'blend': f('make.blend'), 'renders': [{'view': view, 'file': f('make_' + view + '.png')}
                             for view in ('three_quarter', 'front', 'back')]})
    model.update({role: f(name) for name, role in OPTIONAL_QA.items() if name in names})
    return model


def materialize(marker, destination, store):
    marker = validate_marker(marker)
    destination = Path(destination)
    require(not destination.exists(), 'Private materialization directory already exists')
    destination.mkdir(mode=0o700, parents=True)
    old = prior_make(store, destination / 'robot-front-make-v1')
    # New measured candidates lead, while the earlier rejected geometry remains.
    models = [candidate_make(store, candidate, destination / candidate['variantId']) for candidate in marker['candidates']]
    models.append(old)
    existing = create(destination / 'robot-front-make-v1', BASELINE)['existingTests']
    return {'schemaVersion': 1, 'galleryId': 'print-tests',
            'baseline': {'origin': ORIGIN, 'versionId': BASELINE}, 'models': models, 'existingTests': existing}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--marker', required=True)
    parser.add_argument('--destination', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--validate-only', action='store_true')
    args = parser.parse_args()
    marker = json.loads(Path(args.marker).read_text())
    validate_marker(marker)
    if args.validate_only:
        print('Pinned gallery activation validated; no provider or storage request made.')
    else:
        result = materialize(marker, args.destination, S3Store.from_env())
        with Path(args.output).open('x') as output:
            json.dump(result, output, indent=2)
            output.write('\n')
        print(json.dumps({'models': [model['id'] for model in result['models']], 'privateReadOnly': True}))
