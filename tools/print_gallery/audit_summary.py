"""Curate exact, hash-bound audit facts without publishing private report content."""
import hashlib
import json
import math
import re


def require(value, message):
    if not value:
        raise ValueError(message)


def numeric(value, maximum=1e12, integer=False):
    require(type(value) in ((int,) if integer else (int, float))
            and math.isfinite(value) and 0 <= value <= maximum, 'Invalid audit measurement')
    return value


def code_list(value):
    require(type(value) is list and len(value) <= 100, 'Invalid audit flags')
    require(all(type(item) is str and re.fullmatch(r'[A-Za-z0-9_:-]{1,160}', item) for item in value),
            'Audit flags cannot contain paths or arbitrary messages')
    return value


def regions_summary(rows):
    require(type(rows) is list and 1 <= len(rows) <= 64, 'Bounded region evidence required')
    result = []
    for row in rows:
        require(type(row) is dict and re.fullmatch(r'[a-z0-9][a-z0-9-]{0,79}', row.get('id', ''))
                and row.get('expect') in ('material', 'empty') and type(row.get('pass')) is bool,
                'Invalid independent region')
        samples = numeric(row['samples'], 2_000_000, True)
        matched = numeric(row['matched'], samples, True)
        threshold = numeric(row['requiredFraction'], 1)
        require(samples > 0 and threshold >= .9 and row['pass'] == (matched / samples >= threshold),
                'Region verdict contradicts its actual samples')
        result.append({'id': row['id'], 'expect': row['expect'], 'samples': samples,
                       'matched': matched, 'requiredFraction': threshold, 'pass': row['pass'],
                       'category': 'clearance' if row['expect'] == 'empty' else
                           'jointCore' if '-continuous-' in row['id'] else 'bodyCore'})
    require(len({r['id'] for r in result}) == len(result), 'Duplicate independent region')
    return result


def independent_summary(data, glb_sha):
    require(data.get('schema') == 'WORLDIFACT_INDEPENDENT_PRINT_AUDIT_V1'
            and data.get('printReady') is False and data.get('physicalPrintVerified') is False
            and data.get('input', {}).get('sha256') == glb_sha
            and data['input'].get('sourceMutated') is False,
            'Independent audit belongs to another GLB or claims approval')
    if data.get('complete') is not True:
        return {'complete': False, 'configuredChecksPass': False, 'status': 'INCOMPLETE'}
    require(data['input'].get('sourceFileUnchangedAtCompletion') is True,
            'Independent audit did not verify its input after completion')
    require(type(data.get('configuredChecksPass')) is bool, 'Explicit independent verdict required')
    flags = code_list(data.get('failureReasons'))
    require(data['configuredChecksPass'] == (len(flags) == 0), 'Independent verdict conflicts with failures')
    rows = regions_summary(data['regions']['regions'])
    wall = data['thickness']
    require(wall.get('exhaustive') is False and type(wall.get('pass')) is bool,
            'Thickness sampling cannot certify all geometry')
    values = {key: numeric(wall[key], 6_000_000, True) for key in ('samples', 'hits', 'missingHits', 'belowThreshold')}
    require(values['hits'] + values['missingHits'] == values['samples']
            and values['belowThreshold'] <= values['hits'], 'Independent wall accounting conflicts')
    values.update(thresholdMm=numeric(wall['thresholdMm'], 50),
                  minimumMm=None if wall['minimumMm'] is None else numeric(wall['minimumMm'], 10_000),
                  passed=wall['pass'], exhaustive=False)
    require(wall['pass'] == (values['hits'] > 0 and values['belowThreshold'] == values['missingHits'] == 0),
            'Independent wall verdict conflicts with probes')
    if data['configuredChecksPass']:
        require(all(row['pass'] for row in rows) and wall['pass'] is True,
                'Independent success contradicts region or wall evidence')
    sections = data['sections']
    return {'complete': True, 'configuredChecksPass': data['configuredChecksPass'],
            'status': 'CONFIGURED_CHECKS_PASSED' if data['configuredChecksPass'] else 'REVIEW_REQUIRED',
            'failureReasons': flags, 'regions': rows, 'wall': values,
            'sections': {key: numeric(sections[key], 100_000, True) for key in
                ('count', 'openPathSections', 'sectionsWithNestedVoidsOver1Mm2')},
            'sectionStepMaximumMm': numeric(sections['stepMaximumMm'], 100)}


def toolpath_summary(data, model, slicer, independent):
    require(data.get('schema') == 'WORLDIFACT_PRUSA_REGION_TOOLPATH_V1'
            and data.get('printReady') is False and data.get('physicalPrintVerified') is False
            and data.get('geometryChanged') is False, 'Toolpath audit claims unsupported approval')
    if data.get('complete') is not True:
        require(data.get('pass') is False, 'Incomplete toolpath audit cannot pass')
        return {'complete': False, 'passed': False, 'status': 'INCOMPLETE'}
    identity = data.get('identity', {})
    require(identity.get('stlSha256') == model['assets']['stl']['sha256'] == slicer['sourceStlSha256']
            and identity.get('resolvedProfileSha256') == model['resolvedProfile']['sha256'] == slicer['resolvedProfileSha256']
            and type(slicer.get('gcodeSha256')) is str and re.fullmatch(r'[0-9a-f]{64}', slicer['gcodeSha256'])
            and identity.get('gcodeSha256') == slicer['gcodeSha256'], 'Toolpath audit belongs to other slice inputs')
    require(independent is not None and independent.get('complete') is True,
            'Toolpath regions need their matching independent profile')
    profile_sha = hashlib.sha256(json.dumps(independent['profile'], sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    require(profile_sha == independent['input']['resolvedProfileSha256'] == identity.get('regionProfileSha256'),
            'Toolpath region profile differs from independent geometry audit')
    flags = code_list(data.get('flags'))
    require(type(data.get('pass')) is bool and data['pass'] == (len(flags) == 0), 'Toolpath verdict conflicts with flags')
    rows, ids = [], {row['id'] for row in independent['regions']['regions']}
    require(type(data.get('regions')) is list and len(data['regions']) == len(ids), 'Incomplete toolpath regions')
    for row in data['regions']:
        require(row.get('id') in ids and row.get('expect') in ('material', 'empty'), 'Unknown toolpath region')
        item = {key: numeric(row[key], 100_000, True) for key in
            ('assessedModelLayers', 'layersWithLocallyUnbackedComponents', 'maximumLocallyUnbackedComponents')}
        item.update(id=row['id'], expect=row['expect'], flags=code_list(row['flags']),
            maxNoModelSpanMm=numeric(row['maxNoModelSpanMm'], 10_000))
        for key in ('meanSampledModelBeadCoverage', 'meanSampledSupportBeadCoverage', 'maximumUnbackedFootprintFraction'):
            item[key] = None if row[key] is None else numeric(row[key], 1)
        if data['pass']:
            require(not any(flag != 'SUPPORT_ONLY_ON_SOME_REGION_LAYERS' for flag in item['flags']),
                    'Passing toolpath audit contains failed regions')
        rows.append(item)
    require({r['id'] for r in rows} == ids, 'Repeated or omitted toolpath regions')
    layers = {key: numeric(data[key], 100_000, True) for key in ('layerCount', 'modelLayerCount', 'supportOnlyLayerCount')}
    require(layers['modelLayerCount'] > 0 and layers['modelLayerCount'] + layers['supportOnlyLayerCount'] <= layers['layerCount'],
            'Toolpath layer accounting conflicts')
    return {'complete': True, 'passed': data['pass'],
            'status': 'CONFIGURED_CHECKS_PASSED' if data['pass'] else 'REVIEW_REQUIRED', 'flags': flags,
            **layers, 'regions': rows, 'gcodeSha256': identity['gcodeSha256']}


def compile_summary(model, slicer, read_report):
    """Optional complete reports are checked, never substituted by receipt summaries."""
    if 'independentAudit' not in model and 'toolpathAudit' not in model:
        return None
    result = {'schemaVersion': 1, 'kind': 'PUBLIC_PRINT_AUDIT_SUMMARY',
              'sourceGlbSha256': model['assets']['glb']['sha256'],
              'sourceStlSha256': model['assets']['stl']['sha256'],
              'geometryReportSha256': model['geometryReport']['sha256'],
              'slicerReportSha256': model['slicerReport']['sha256'],
              'resolvedSlicerProfileSha256': model['resolvedProfile']['sha256'],
              'printReady': False, 'physicalPrintVerified': False, 'exhaustive': False,
              'independent': None, 'toolpath': None, 'reportFingerprints': {}}
    independent = None
    if 'independentAudit' in model:
        independent = read_report(model['independentAudit'])
        result['independent'] = independent_summary(independent, result['sourceGlbSha256'])
        result['reportFingerprints']['independent'] = {key: model['independentAudit'][key] for key in ('bytes', 'sha256')}
    if 'toolpathAudit' in model:
        result['toolpath'] = toolpath_summary(read_report(model['toolpathAudit']), model, slicer, independent)
        result['reportFingerprints']['toolpath'] = {key: model['toolpathAudit'][key] for key in ('bytes', 'sha256')}
    return result


def package_summary(summary, directory):
    if summary is None:
        return None
    raw = (json.dumps(summary, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n').encode()
    require(0 < len(raw) <= 65_536, 'Public audit summary exceeds display limit')
    sha = hashlib.sha256(raw).hexdigest()
    filename = 'qa-' + sha + '.json'
    with (directory / filename).open('xb') as stream:
        stream.write(raw)
    return {'filename': filename, 'path': 'assets/' + filename, 'bytes': len(raw), 'sha256': sha}
