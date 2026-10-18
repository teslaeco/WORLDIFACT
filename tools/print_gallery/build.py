"""Build public MAKE pages from exact local results; no provider or deploy calls.

Only selected derivatives and genuine renders become public. Original/decoder
files, private object keys, credentials and signed URLs are never serialized.
"""
import argparse
import hashlib
import html
import json
import math
from pathlib import Path
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools/runpod_worker'))
from tools.runpod_h100_print import collect
from tools.print_gallery.audit_summary import compile_summary, package_summary

HERE = Path(__file__).resolve().parent
PART_BYTES = 20 * 1024 * 1024
MAX_MODEL_BYTES = 512 * 1024 * 1024
MAX_PACKAGE_BYTES = 2 * 1024 ** 3
MAX_CANDIDATES = 12
ORIGIN = 'https://worldifact.xodobrox.workers.dev'
ID = re.compile(r'[a-z0-9][a-z0-9-]{0,79}')
SHA = re.compile(r'[0-9a-f]{64}')
PROFILE_FIELDS = ('process', 'material', 'nozzleMm', 'layerHeightMm', 'perimeters',
                  'infillPercent', 'infillPattern', 'supports', 'brimMm', 'printer')


def require(value, message):
    if not value:
        raise ValueError(message)


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def regular(path):
    path = Path(path)
    require(path.is_file() and not path.is_symlink(), 'Regular input file required')
    return path


def text(value, maximum=600):
    require(type(value) is str and 0 < len(value.strip()) <= maximum
            and all(ord(c) >= 32 or c in '\n\t' for c in value), 'Invalid public text')
    return value


def public_url(value):
    require(type(value) is str and re.fullmatch(r'/[a-z0-9][a-z0-9/-]*/', value)
            and '..' not in value and '//' not in value, 'Only local public page URLs are allowed')
    return value


def verified_input(spec):
    require(type(spec) is dict and set(spec) == {'path', 'bytes', 'sha256'}, 'Invalid file record')
    path = regular(spec['path'])
    require(type(spec['bytes']) is int and 0 < spec['bytes'] <= MAX_MODEL_BYTES
            and type(spec['sha256']) is str and SHA.fullmatch(spec['sha256']), 'Invalid file identity')
    require(path.stat().st_size == spec['bytes'] and digest(path) == spec['sha256'], 'Input fingerprint changed')
    return path


def read_report(spec):
    path = verified_input(spec)
    require(path.stat().st_size <= 1024 * 1024, 'Report size limit')
    value = json.loads(path.read_text())
    require(type(value) is dict, 'Object report required')
    return value


def package_asset(spec, stem, suffix, directory, *, part_bytes=PART_BYTES):
    """Transport chunks preserve the entire original file, with per-part hashes."""
    source = verified_input(spec)
    require(re.fullmatch(r'(?:make|game|(?:clay|pbr)_(?:front|back|side|three_quarter))', stem)
            and suffix in ('.glb', '.stl', '.3mf', '.blend', '.png'), 'Unsupported public file')
    require(type(part_bytes) is int and 1 <= part_bytes <= PART_BYTES, 'Invalid chunk limit')
    require(suffix != '.png' or spec['bytes'] <= part_bytes, 'Render cannot be chunked')
    filename = f'{stem}-{spec["sha256"]}{suffix}'
    count = math.ceil(spec['bytes'] / part_bytes)
    require(count <= 32, 'Too many transport chunks')
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    parts, whole = [], hashlib.sha256()
    with source.open('rb') as stream:
        for index in range(count):
            payload = stream.read(part_bytes)
            name = filename + (f'.part-{index:04}' if count > 1 else '')
            target = directory / name
            with target.open('xb') as output:
                output.write(payload)
            whole.update(payload)
            parts.append({'path': 'assets/' + name, 'bytes': len(payload),
                          'sha256': hashlib.sha256(payload).hexdigest()})
        require(not stream.read(1) and whole.hexdigest() == spec['sha256'], 'Asset changed during packaging')
    result = {'filename': filename, 'bytes': spec['bytes'], 'sha256': spec['sha256']}
    result.update({'parts': parts} if count > 1 else {'path': parts[0]['path']})
    return result


def evidence(model):
    """Reject claims that do not bind actual geometry, slicer input and renders."""
    require(model.get('kind') == 'MAKE', 'This builder publishes separate MAKE derivatives only')
    require(ID.fullmatch(model.get('id', '')), 'Invalid model ID')
    text(model['title'], 100)
    text(model['summary'])
    public_url(model['sourceGameUrl'])
    require(SHA.fullmatch(model.get('sourceGameSha256', '')), 'Original GAME fingerprint required')
    geometry = read_report(model['geometryReport'])
    slicer = read_report(model['slicerReport'])
    render = read_report(model['renderReceipt'])
    require(geometry.get('sourceSha256') == model['sourceGameSha256']
            and geometry.get('sourceUnchanged') is True and geometry.get('printReady') is False,
            'Original geometry identity or approval changed')
    require(geometry.get('topologyPassed') is True and geometry.get('watertight') is True
            and geometry.get('consistentWinding') is True and geometry.get('positiveSignedVolume') is True
            and geometry.get('componentCount') == 1, 'Closed single-body MAKE evidence required')
    require(type(geometry.get('triangles')) is int and 4 <= geometry['triangles'] <= 2_000_000,
            'Triangle count outside reviewed viewer limits')
    require(type(geometry.get('volumeMm3')) in (int, float) and 0 < geometry['volumeMm3'] < 1e9,
            'Positive physical volume required')
    wall = geometry.get('wallThickness', {})
    require(wall.get('exhaustive') is False, 'Wall screen cannot declare certification')
    require(wall.get('status') in ('NO_LOW_SAMPLES_NOT_CERTIFICATION', 'FAIL_SAMPLED', 'UNKNOWN'),
            'Unrecognized wall screen')
    for key in ('samplesRequested', 'validHits', 'missingHits', 'samplesBelowThreshold'):
        require(type(wall.get(key)) is int and wall[key] >= 0, 'Incomplete thickness accounting')
    require(wall['validHits'] + wall['missingHits'] == wall['samplesRequested'], 'Thickness probe counts conflict')
    require(type(wall.get('thresholdMm')) in (int, float) and 0 < wall['thresholdMm'] <= 50,
            'Invalid wall threshold')
    minimum = wall.get('minimumSampledMm')
    require(minimum is None or (type(minimum) in (int, float) and math.isfinite(minimum) and minimum > 0),
            'Invalid wall measurement')
    if wall['status'] == 'NO_LOW_SAMPLES_NOT_CERTIFICATION':
        require(wall['samplesBelowThreshold'] == 0 and minimum is not None and minimum >= wall['thresholdMm'],
                'Wall screen contradicts measurements')
    files = {item['name']: item for item in geometry.get('files', [])}
    assets = model['assets']
    require(set(assets) == {'glb', 'stl', 'threeMf', 'blend', 'renders'}, 'Incomplete MAKE asset set')
    for role, filename in (('glb', 'make.glb'), ('stl', 'make.stl'), ('threeMf', 'make.3mf')):
        verified_input(assets[role])
        require(files.get(filename) == {'name': filename, 'bytes': assets[role]['bytes'],
                'sha256': assets[role]['sha256']}, 'Geometry report does not bind published files')
    require(slicer.get('sourceStlSha256') == assets['stl']['sha256']
            and slicer.get('printReady') is False and slicer.get('physicalPrintVerified') is False
            and slicer.get('supplierAccepted') is False, 'Slicer result does not bind this MAKE')
    toolpath = slicer.get('toolpath', {})
    require(slicer.get('sliceCompleted') is True and slicer.get('returnCode') == 0
            and toolpath.get('nonemptyToolpath') is True
            and type(toolpath.get('layerChanges')) is int and toolpath['layerChanges'] > 0
            and type(toolpath.get('extrusionMoves')) is int and toolpath['extrusionMoves'] > 0,
            'Actual successful slicing is required for this MAKE gallery')
    require(render.get('sourceGlbSha256') == assets['glb']['sha256']
            and render.get('renderCompleted') is True and render.get('geometryRegenerated') is False
            and render.get('printReady') is False, 'Renders must come from this exact MAKE')
    rendered = {Path(item['key']).name: item for item in render.get('files', [])}
    require(type(assets['renders']) is list and 1 <= len(assets['renders']) <= 4, 'Genuine MAKE renders required')
    views = [item.get('view') for item in assets['renders']]
    require(len(views) == len(set(views)) and 'three_quarter' in views
            and set(views) <= {'front', 'back', 'side', 'three_quarter'}, 'Invalid render views')
    selected = [('make.blend', assets['blend'])] + [('make_' + item['view'] + '.png', item['file'])
               for item in assets['renders']]
    for name, spec in selected:
        path = verified_input(spec)
        record = rendered.get(name, {})
        require((record.get('sha256'), record.get('bytes')) == (spec['sha256'], spec['bytes']),
                'Render receipt fingerprint differs from actual file')
        if name.endswith('.png'):
            collect.inspect_png(path)
    profile = model['profile']
    require(type(profile) is dict and set(profile) == set(PROFILE_FIELDS)
            and profile['process'] == 'FDM' and profile['material'] == 'PLA'
            and profile['printer'] == 'PROVISIONAL_GENERIC_NOT_SELECTED_PRINTER', 'Actual pilot profile required')
    require(0 < profile['nozzleMm'] <= 2 and 0 < profile['layerHeightMm'] <= profile['nozzleMm']
            and 1 <= profile['perimeters'] <= 20 and 0 <= profile['infillPercent'] <= 100
            and type(profile['supports']) is bool and 0 <= profile['brimMm'] <= 100,
            'Invalid print profile values')
    text(profile['infillPattern'], 50)
    profile_file = verified_input(model['resolvedProfile'])
    require(model['resolvedProfile']['sha256'] == slicer.get('resolvedProfileSha256'), 'Slicer profile fingerprint differs')
    settings = dict(line.split(' = ', 1) for line in profile_file.read_text().splitlines() if ' = ' in line and not line.startswith('#'))
    require(float(settings['nozzle_diameter']) == profile['nozzleMm']
            and float(settings['layer_height']) == profile['layerHeightMm']
            and int(settings['perimeters']) == profile['perimeters']
            and float(settings['fill_density'].rstrip('%')) == profile['infillPercent']
            and settings['fill_pattern'] == profile['infillPattern']
            and (settings['support_material'] == '1') is profile['supports']
            and float(settings['brim_width']) == profile['brimMm'], 'Displayed profile differs from actual resolved slicer settings')
    cavity = model.get('cavityAssessment')
    require(type(cavity) is dict and set(cavity) == {'status', 'summary', 'method', 'reviewedAt'}
            and cavity['status'] in ('RESIDUAL_INTERNAL_VOIDS', 'SCREENED_NO_LARGE_INTERNAL_VOIDS', 'PRIOR_VOID_REGIONS_FILLED_SAMPLED', 'UNASSESSED'),
            'Explicit cavity assessment required; closed topology is not proof of filled interiors')
    text(cavity['summary']); text(cavity['method'], 200); text(cavity['reviewedAt'], 60)
    glb = collect.inspect_glb(Path(assets['glb']['path']), textured=False, height_mm=None)
    require(glb['triangles'] == geometry['triangles'], 'Decoded GLB triangle count differs')
    dims = [(upper - lower) * 1000 for lower, upper in zip(*glb['boundsNativeUnits'])]
    expected = geometry['dimensionsMm']
    # The manufacturing reports are Z-up millimeters, while glTF is Y-up meters.
    require(all(math.isclose(a, b, abs_tol=.05) for a, b in zip(dims, [expected[0], expected[2], expected[1]])),
            'Decoded GLB physical scale or axis order differs')
    return geometry, slicer, dims


def write_model_page(destination, manifest):
    (destination / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    for name in ('model.html', 'model.js', 'gallery.css'):
        shutil.copyfile(HERE / name, destination / ('index.html' if name == 'model.html' else name))
    core = (ROOT / 'public/h100-print-experiment/experiment-viewer.js').read_text()
    require(core.count('async function createViewport(host, callbacks, isCurrent) {') == 1, 'Viewer export anchor changed')
    core = core.replace('async function createViewport(host, callbacks, isCurrent) {',
                        'export async function createViewport(host, callbacks, isCurrent) {')
    (destination / 'viewer-core.js').write_text(core)


def build_test_model(model, destination):
    """An actual failed/unsliced GPU export is viewable without MAKE claims/files."""
    require(model.get('kind') == 'TEST' and model.get('status') in ('FAILED_GEOMETRY', 'UNSLICED'),
            'An experimental export must explicitly state its missing print gate')
    require(ID.fullmatch(model.get('id', '')), 'Invalid experimental model ID')
    text(model['title'], 100); text(model['summary']); public_url(model['sourceGameUrl'])
    require(SHA.fullmatch(model.get('sourceGameSha256', '')), 'Original generation identity required')
    assets = model['assets']
    require(set(assets) == {'glb', 'renders'}, 'Unapproved test exports cannot offer MAKE manufacturing files')
    source = verified_input(assets['glb'])
    test = read_report(model['testReport'])
    require(test.get('sourceGlbSha256') == assets['glb']['sha256'] and test.get('printReady') is False
            and test.get('status') == model['status'], 'Experimental assessment does not bind the published GLB')
    if model['status'] == 'FAILED_GEOMETRY':
        require(test.get('topologyPassed') is False, 'Failed geometry requires an actual failed topology screen')
    require(test.get('sliceCompleted') is False, 'This path cannot imply a completed slice')
    appearance = test.get('appearance', 'neutral')
    require(appearance in ('neutral', 'pbr'), 'Unknown actual test appearance')
    render = read_report(model['renderReceipt'])
    require(render.get('sourceGlbSha256') == assets['glb']['sha256']
            and render.get('geometryRegenerated') is False and render.get('renderCompleted') is True
            and render.get('printReady') is False, 'Genuine renders of this experimental GLB are required')
    if 'appearance' in test:
        require(render.get('appearance') == appearance, 'Test render appearance differs from reviewed actual export')
    records = {Path(item['key']).name: item for item in render.get('files', [])}
    views = [item.get('view') for item in assets['renders']]
    require(1 <= len(views) <= 4 and len(views) == len(set(views)) and 'three_quarter' in views
            and set(views) <= {'three_quarter', 'front', 'side', 'back'}, 'Invalid experimental render views')
    for item in assets['renders']:
        path = verified_input(item['file'])
        actual = records.get('make_' + item['view'] + '.png', {})
        require((actual.get('bytes'), actual.get('sha256')) == (item['file']['bytes'], item['file']['sha256']),
                'Experimental render fingerprint differs')
        collect.inspect_png(path)
    measured = collect.inspect_glb(source, textured=False, height_mm=None)
    dims = [(upper - lower) * 1000 for lower, upper in zip(*measured['boundsNativeUnits'])]
    require(all(0 < value <= 10_000 for value in dims), 'Experimental GLB scale exceeds viewer bounds')
    destination.mkdir()
    asset = package_asset(assets['glb'], 'game', '.glb', destination / 'assets')
    renders = [{'view': item['view'], 'asset': package_asset(item['file'], ('pbr_' if appearance == 'pbr' else 'clay_') + item['view'], '.png', destination / 'assets')}
               for item in assets['renders']]
    assessment = None
    if 'exactPositionWeldedTopology' in test:
        topology = test['exactPositionWeldedTopology']
        require(test.get('weldingIsAnalysisOnly') is True and test.get('geometryModified') is False,
                'Test topology analysis must not alter the published export')
        counts = {}
        for name in ('edgeConnectedComponents', 'boundaryEdges', 'nonManifoldEdges', 'duplicateFacesIgnoringWinding'):
            value = topology.get(name)
            require(type(value) is int and 0 <= value <= 6_000_000, 'Invalid exact-position topology measurement')
            counts[name] = value
        require(test.get('textureStatus') in ('NOT_APPLICABLE', 'BAKED_MATCHING_GEOMETRY', 'GEOMETRY_MISMATCH_REVIEW')
                and type(test.get('matchesNeutralGeometry')) is bool, 'Actual texture correspondence required')
        assessment = {'reportSha256': model['testReport']['sha256'], 'topologyMethod': 'EXACT_POSITION_WELD_ANALYSIS_ONLY',
                      **counts, 'textureStatus': test['textureStatus'], 'matchesNeutralGeometry': test['matchesNeutralGeometry']}
    manifest = {'schemaVersion': 1, 'id': model['id'], 'title': model['title'], 'summary': model['summary'],
                'kind': 'TEST', 'status': model['status'], 'sourceGameUrl': model['sourceGameUrl'],
                'sourceGameSha256': model['sourceGameSha256'], 'model': asset, 'triangles': measured['triangles'],
                'physicalScaleAssigned': False, 'dimensionsMeaning': 'NOMINAL_VIEWER_EXTENTS_ONLY',
                'renderAppearance': appearance, 'testAssessment': assessment,
                'dimensionsMm': dims, 'volumeMm3': None, 'topology': {'status': 'FAILED' if model['status'] == 'FAILED_GEOMETRY' else 'UNASSESSED'},
                'wall': None, 'slicer': None, 'profile': None, 'downloads': {}, 'renders': renders,
                'cavityAssessment': {'status': 'UNASSESSED', 'summary': 'Internal cavities, printable thickness and usable filament toolpaths are not verified for this export.',
                    'method': 'No manufacturing acceptance inferred from a generated mesh or successful render.', 'reviewedAt': '2026-10-19'},
                'approvals': {'printReady': False, 'physicalPrintVerified': False, 'visualAccepted': False, 'supplierAccepted': False},
                'notes': ['This page shows the actual experimental GLB and renders of that geometry.',
                    'This normalized export has no assigned physical print scale. Viewer extents are not manufacturing dimensions.',
                    'No STL, 3MF or print profile is offered for this failed or unsliced export.',
                    'A completed model generation is not manufacturing approval. Original source assets remain preserved.']}
    write_model_page(destination, manifest)
    return {'id': model['id'], 'title': model['title'], 'summary': model['summary'], 'kind': 'TEST',
            'url': f'./{model["id"]}/', 'poster': f'./{model["id"]}/' + next(item['asset']['path'] for item in renders if item['view'] == 'three_quarter'),
            'triangles': measured['triangles'], 'status': 'Geometry failed · not a print model' if model['status'] == 'FAILED_GEOMETRY' else 'Unsliced export · print geometry unverified',
            'modelSha256': asset['sha256'], 'renderAppearance': appearance}


def build_model(model, destination):
    if model.get('kind') == 'TEST':
        return build_test_model(model, destination)
    geometry, slicer, dims = evidence(model)
    audit = compile_summary(model, slicer, read_report)
    if model['cavityAssessment']['status'] == 'PRIOR_VOID_REGIONS_FILLED_SAMPLED':
        independent = (audit or {}).get('independent') or {}
        require(independent.get('complete') is True and all(row['pass'] for row in independent['regions'])
                and any(row['category'] == 'bodyCore' for row in independent['regions']),
                'A sampled core-fill claim requires its actual independently passing region probes')
    destination.mkdir()
    assets = model['assets']
    packaged = {role: package_asset(assets[role], 'make', suffix, destination / 'assets')
                for role, suffix in (('glb', '.glb'), ('stl', '.stl'), ('threeMf', '.3mf'), ('blend', '.blend'))}
    renders = [{'view': item['view'], 'asset': package_asset(item['file'], 'clay_' + item['view'], '.png', destination / 'assets')}
               for item in assets['renders']]
    manifest = {'schemaVersion': 1, 'id': model['id'], 'title': model['title'], 'summary': model['summary'],
                'kind': 'MAKE', 'status': 'REVIEW_REQUIRED', 'sourceGameUrl': model['sourceGameUrl'],
                'sourceGameSha256': model['sourceGameSha256'], 'model': packaged['glb'],
                'triangles': geometry['triangles'], 'dimensionsMm': dims, 'volumeMm3': geometry['volumeMm3'],
                'topology': {'watertight': True, 'consistentWinding': True, 'componentCount': 1, 'boundaryEdges': 0},
                'wall': {key: geometry['wallThickness'].get(key) for key in ('status', 'method', 'samplesRequested',
                    'validHits', 'missingHits', 'thresholdMm', 'minimumSampledMm', 'samplesBelowThreshold',
                    'allFaceCentroidsChecked', 'exhaustive')},
                'slicer': {'completed': True, 'sourceStlSha256': slicer['sourceStlSha256'],
                    'layerChanges': slicer['toolpath']['layerChanges'], 'extrusionMoves': slicer['toolpath']['extrusionMoves'],
                    'estimates': [*slicer['toolpath'].get('estimatedPrintingTime', []), *slicer['toolpath'].get('filamentEstimates', [])]},
                'profile': model['profile'], 'approvals': {'printReady': False, 'physicalPrintVerified': False,
                    'visualAccepted': False, 'supplierAccepted': False},
                'cavityAssessment': model['cavityAssessment'],
                'audit': package_summary(audit, destination / 'assets'),
                'downloads': {key: packaged[key] for key in ('stl', 'threeMf', 'blend')}, 'renders': renders,
                'notes': ['This is the separate MAKE derivative. The original textured GAME has different geometry.',
                    'Watertight topology does not prove a fully filled interior: closed inner cavities can remain. Read the cavity assessment.',
                    f'The slicer creates infill only within the material regions defined by the mesh; this profile used {model["profile"]["infillPercent"]}% {model["profile"]["infillPattern"]}.',
                    'Thickness probes and a completed slice do not certify the global minimum wall, joint strength or print quality.',
                    'Details are intentionally thickened and rounded. Appearance and reference fidelity remain under review.',
                    'Re-slice STL or 3MF using the actual printer, filament and support settings before a trial print.']}
    write_model_page(destination, manifest)
    return {'id': model['id'], 'title': model['title'], 'summary': model['summary'], 'kind': 'MAKE',
            'url': f'./{model["id"]}/', 'poster': f'./{model["id"]}/' + next(item['asset']['path'] for item in renders if item['view'] == 'three_quarter'),
            'triangles': geometry['triangles'], 'status': ('Residual internal voids · further geometry repair required'
                if model['cavityAssessment']['status'] == 'RESIDUAL_INTERNAL_VOIDS'
                else 'Thin-detail checks failed · physical print unverified' if geometry['wallThickness']['status'] == 'FAIL_SAMPLED'
                else 'Computational screens only · physical print unverified'),
            'modelSha256': assets['glb']['sha256']}


def validate_package_budget(records):
    require(type(records) is list and 1 <= len(records) <= 1000
            and all(type(item.get('bytes')) is int and 0 < item['bytes'] <= PART_BYTES for item in records),
            'Gallery file count or static asset limit exceeded')
    require(sum(item['bytes'] for item in records) <= MAX_PACKAGE_BYTES, 'Gallery package byte limit exceeded')


def inventory(destination):
    result = []
    for path in sorted(destination.rglob('*')):
        require(not path.is_symlink(), 'Package symlink rejected')
        if path.is_file():
            require(0 < path.stat().st_size <= PART_BYTES, 'Public static file exceeds host limit')
            result.append({'path': str(path.relative_to(destination)), 'bytes': path.stat().st_size, 'sha256': digest(path)})
    validate_package_budget(result)
    return result


def build(spec, output):
    require(spec.get('schemaVersion') == 1 and spec.get('galleryId') == 'print-tests', 'Unknown gallery schema')
    require(type(spec.get('baseline')) is dict and set(spec['baseline']) == {'origin', 'versionId'}
            and spec['baseline']['origin'] == ORIGIN
            and re.fullmatch(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}', spec['baseline'].get('versionId', '')),
            'Explicit reconciled production baseline required')
    require(type(spec.get('models')) is list and 1 <= len(spec['models']) <= MAX_CANDIDATES + 1,
            'At most twelve candidate exports plus the retained MAKE are supported')
    require(len({item['id'] for item in spec['models']}) == len(spec['models']), 'Duplicate model ID')
    output = Path(output)
    require(not output.exists(), 'Refusing to overwrite a gallery package')
    output.mkdir(parents=True)
    cards = [build_model(model, output / model['id']) for model in spec['models']]
    existing = spec.get('existingTests', [])
    require(type(existing) is list and len(existing) <= 20, 'Invalid existing gallery entries')
    for item in existing:
        require(set(item) == {'title', 'url', 'kind', 'summary'} and item['kind'] == 'GAME', 'Invalid existing model entry')
        text(item['title'], 100); text(item['summary']); public_url(item['url'])
    esc = html.escape
    def card(item):
        poster = f'<img src="{esc(item["poster"])}" alt="Actual {esc(item.get("renderAppearance", "neutral"))} render of {esc(item["title"])}" loading="lazy">' if 'poster' in item else ''
        return f'<article class="card"><a class="card-image" href="{esc(item["url"])}">{poster or "<span>GAME / original textured geometry</span>"}</a><div class="card-body"><p class="eyebrow">{esc(item["kind"])}</p><h2><a href="{esc(item["url"])}">{esc(item["title"])}</a></h2><p>{esc(item["summary"])}</p><p class="status">{esc(item.get("status", "Digital reconstruction · not a print file"))}</p><a class="button primary" href="{esc(item["url"])}">Open actual 3D model →</a></div></article>'
    content = (HERE / 'gallery.html').read_text().replace('<!--MAKE_CARDS-->', '\n'.join(map(card, [c for c in cards if c['kind'] == 'MAKE']))).replace('<!--GAME_CARDS-->', '\n'.join(map(card, [c for c in cards if c['kind'] == 'TEST'] + existing)))
    (output / 'index.html').write_text(content)
    shutil.copyfile(HERE / 'gallery.css', output / 'gallery.css')
    (output / 'catalog.json').write_text(json.dumps({'schemaVersion': 1, 'models': cards, 'existingTests': existing}, indent=2) + '\n')
    return {'schemaVersion': 1, 'page': ORIGIN + '/print-tests/', 'baseline': spec['baseline'],
            'models': [{'id': item['id'], 'url': ORIGIN + '/print-tests/' + item['id'] + '/', 'modelSha256': item['modelSha256']} for item in cards],
            'files': inventory(output), 'printReady': False, 'browserVisualCheck': 'BLOCKED_EXISTING_BROWSER_RESTRICTION'}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--receipt', required=True)
    args = parser.parse_args()
    receipt = build(json.loads(Path(args.input).read_text()), args.output)
    Path(args.receipt).write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps({'page': receipt['page'], 'models': receipt['models'], 'files': len(receipt['files']), 'printReady': False}))


if __name__ == '__main__':
    main()
