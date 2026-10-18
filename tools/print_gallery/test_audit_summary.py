import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from tools.print_gallery.audit_summary import compile_summary, independent_summary, package_summary, toolpath_summary

SHA = 'a' * 64
STL = 'b' * 64
PROFILE = 'c' * 64
GCODE = 'd' * 64


def independent():
    profile = {'regions': [{'id': 'torso', 'expect': 'material'}]}
    profile_sha = hashlib.sha256(json.dumps(profile, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return {'schema': 'WORLDIFACT_INDEPENDENT_PRINT_AUDIT_V1', 'printReady': False,
        'physicalPrintVerified': False, 'complete': True, 'configuredChecksPass': False,
        'failureReasons': ['THICKNESS_SAMPLE_FAILED_OR_INCOMPLETE'], 'profile': profile,
        'input': {'sha256': SHA, 'sourceMutated': False, 'sourceFileUnchangedAtCompletion': True,
                  'resolvedProfileSha256': profile_sha, 'privatePath': '/private/do-not-publish'},
        'regions': {'regions': [{'id': 'torso', 'expect': 'material', 'samples': 10,
            'matched': 10, 'requiredFraction': 1, 'pass': True}]},
        'thickness': {'samples': 10, 'hits': 9, 'missingHits': 1, 'belowThreshold': 1,
            'minimumMm': .8, 'thresholdMm': 1.35, 'pass': False, 'exhaustive': False},
        'sections': {'count': 5, 'openPathSections': 0, 'sectionsWithNestedVoidsOver1Mm2': 1,
                     'stepMaximumMm': 1, 'rows': [{'privateDiagnostic': '/private/raw'}]}}


def fixtures():
    audit = independent()
    model = {'assets': {'glb': {'sha256': SHA}, 'stl': {'sha256': STL}},
        'resolvedProfile': {'sha256': PROFILE}, 'geometryReport': {'sha256': 'e' * 64},
        'slicerReport': {'sha256': 'f' * 64}, 'independentAudit': {'path': '/private/audit', 'bytes': 50, 'sha256': '1' * 64},
        'toolpathAudit': {'path': '/private/toolpath', 'bytes': 70, 'sha256': '2' * 64}}
    slicer = {'sourceStlSha256': STL, 'resolvedProfileSha256': PROFILE, 'gcodeSha256': GCODE}
    toolpath = {'schema': 'WORLDIFACT_PRUSA_REGION_TOOLPATH_V1', 'printReady': False,
        'physicalPrintVerified': False, 'geometryChanged': False, 'complete': True,
        'pass': True, 'status': 'COMPUTATIONAL_TOOLPATH_CHECKS_PASSED', 'flags': [],
        'identity': {'stlSha256': STL, 'resolvedProfileSha256': PROFILE, 'gcodeSha256': GCODE,
                     'regionProfileSha256': audit['input']['resolvedProfileSha256']},
        'layerCount': 12, 'modelLayerCount': 10, 'supportOnlyLayerCount': 2,
        'regions': [{'id': 'torso', 'expect': 'material', 'assessedModelLayers': 10,
            'layersWithLocallyUnbackedComponents': 2, 'maximumLocallyUnbackedComponents': 1,
            'maxNoModelSpanMm': 0, 'flags': [], 'meanSampledModelBeadCoverage': .2,
            'meanSampledSupportBeadCoverage': 0, 'maximumUnbackedFootprintFraction': .29}]}
    return audit, toolpath, model, slicer


class ActualAuditSummaryTest(unittest.TestCase):
    def test_passing_core_and_toolpath_do_not_hide_wall_failure_or_local_support_diagnostics(self):
        audit, toolpath, model, slicer = fixtures()
        report = compile_summary(model, slicer, lambda spec: audit if spec == model['independentAudit'] else toolpath)
        self.assertTrue(report['independent']['regions'][0]['pass'])
        self.assertFalse(report['independent']['configuredChecksPass'])
        self.assertFalse(report['independent']['wall']['passed'])
        self.assertTrue(report['toolpath']['passed'])
        self.assertEqual(report['toolpath']['regions'][0]['maximumUnbackedFootprintFraction'], .29)
        self.assertFalse(report['printReady']); self.assertFalse(report['physicalPrintVerified'])
        self.assertNotIn('/private/', json.dumps(report))

    def test_geometry_audit_requires_the_exact_unchanged_published_glb(self):
        audit = independent()
        for change in ({'sha256': 'f' * 64}, {'sourceMutated': True}, {'sourceFileUnchangedAtCompletion': False}):
            altered = copy.deepcopy(audit); altered['input'].update(change)
            with self.assertRaises(ValueError): independent_summary(altered, SHA)

    def test_region_and_wall_verdicts_cannot_contradict_probes(self):
        audit = independent(); audit['regions']['regions'][0]['matched'] = 9
        with self.assertRaisesRegex(ValueError, 'contradicts'): independent_summary(audit, SHA)
        audit = independent(); audit['thickness']['pass'] = True
        with self.assertRaisesRegex(ValueError, 'conflicts'): independent_summary(audit, SHA)

    def test_toolpath_requires_exact_stl_gcode_and_resolved_profiles(self):
        audit, toolpath, model, slicer = fixtures()
        for key in ('stlSha256', 'gcodeSha256', 'resolvedProfileSha256', 'regionProfileSha256'):
            changed = copy.deepcopy(toolpath); changed['identity'][key] = 'f' * 64
            with self.subTest(key=key), self.assertRaises(ValueError):
                toolpath_summary(changed, model, slicer, audit)

    def test_nonempty_slice_cannot_replace_missing_independent_toolpath_assessment(self):
        _, _, model, slicer = fixtures()
        model.pop('independentAudit'); model.pop('toolpathAudit')
        self.assertIsNone(compile_summary(model, {**slicer, 'toolpath': {'nonemptyToolpath': True}}, lambda _: self.fail('Unexpected report read')))

    def test_incomplete_toolpath_report_stays_incomplete_and_false(self):
        audit, toolpath, model, slicer = fixtures()
        toolpath.update(complete=False, status='BLOCKED', **{'pass': False})
        self.assertEqual(toolpath_summary(toolpath, model, slicer, audit),
            {'complete': False, 'passed': False, 'status': 'INCOMPLETE'})
        toolpath['pass'] = True
        with self.assertRaises(ValueError): toolpath_summary(toolpath, model, slicer, audit)

    def test_download_is_exact_compact_json_with_its_own_hash_and_raw_report_fingerprints(self):
        audit, toolpath, model, slicer = fixtures()
        summary = compile_summary(model, slicer, lambda spec: audit if spec == model['independentAudit'] else toolpath)
        with tempfile.TemporaryDirectory() as tmp:
            asset = package_summary(summary, Path(tmp)); raw = (Path(tmp) / asset['filename']).read_bytes()
            self.assertEqual(len(raw), asset['bytes'])
            self.assertEqual(hashlib.sha256(raw).hexdigest(), asset['sha256'])
            self.assertEqual(json.loads(raw)['reportFingerprints']['independent']['sha256'], '1' * 64)


if __name__ == '__main__':
    unittest.main()
