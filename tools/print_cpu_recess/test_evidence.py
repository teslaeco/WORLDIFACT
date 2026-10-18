"""Test new selection boundaries while retaining the frozen CPU primitives."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from tools.print_cpu import execute as control
from tools.print_cpu_recess import execute as recess
from tools.print_cpu import test_evidence as control_fixtures


class RecessEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.hashes = {name: 'a' * 64 for name in recess.CODE_PATHS}
        self.item = {'selectedForCpuEvidenceOnly': True, 'sourceSha256': control.SOURCE_SHA,
            'localGlbSha256': '1' * 64, 'localGeometryReportSha256': '2' * 64,
            'localIndependentAuditSha256': '3' * 64, 'remoteByteEqualityAssumed': False,
            'remoteAuditRequired': True, 'printReady': False, 'localConfiguredChecksPass': False,
            'localFailureReasons': ['CONFIGURED_MATERIAL_OR_CLEARANCE_FAILED'],
            'localFailedRegions': ['right-wrist-continuous-four-mm-core']}
        name = 'recessed-core-09-200'
        self.cfg = {'id': recess.REVISION, 'cpuOnly': True, 'sourceSha256': control.SOURCE_SHA,
            'sourceBytes': control.SOURCE_BYTES, 'deadlineUnix': control.DEADLINE,
            'maxRuntimeSeconds': control.MAX_RUNTIME, 'maxRefinementPasses': 2,
            'maxJointSupportPasses': 1, 'jointSupportPolicy': recess.JOINT_POLICY,
            'variants': {name: recess.VARIANTS[name]}, 'selectionEvidence': {name: self.item},
            'codeSha256': self.hashes, 'printReady': False, 'gpuRequestsAllowed': False}

    @staticmethod
    def fixture(directory):
        root = Path(directory)
        sha = control_fixtures.CpuEvidenceTests.glb(root / 'make.glb')
        definitions = [{'sourceCenterXYMm': center, 'sourceZRangeMm': [107.5, 115.5],
            'nominalMinimumCoreDiameterMm': 4.0, 'declaredRadiusBeforeScaleMm': 2.35}
            for center in ([-40, -1], [40, -1])]
        repair = {'sourceSha256': control.SOURCE_SHA, 'sourceUnchanged': True, 'printReady': False,
            'method': 'INSET_SECTION_CORE_WITH_BOUNDED_INWARD_SURFACE_RIBS',
            'recessAttachment': {'coreSetbackRequestedMm': .9}, 'triangles': 4,
            'exportedScaleFactor': 1., 'floorTranslationMm': 2.975, 'refinementPass': 2,
            'files': [{'name': 'make.glb', 'sha256': sha, 'bytes': (root / 'make.glb').stat().st_size}],
            'wristLoadPaths': {'method': recess.JOINT_POLICY['method'], 'definitions': definitions,
                'independentJointContinuityRequired': True, 'physicalStrengthVerified': False},
            'automaticThinRepairPassesAlreadyUsed': 2}
        audit = {'complete': True, 'printReady': False, 'configuredChecksPass': False,
            'failureReasons': ['THICKNESS_SAMPLE_FAILED_OR_INCOMPLETE'], 'regions': {'regions': []},
            'profile': {'regionScale': 1., 'regionOffsetMm': [0, 0, 2.975]},
            'input': {'sha256': sha,
                'profileSha256': control.digest(control.ROOT / 'tools/print_audit/robot_front_fdm_detail135_profile.json'),
                'auditorSha256': control.digest(control.ROOT / 'tools/print_audit/audit.py')}}
        (root / 'repair-qa.json').write_text(json.dumps(repair))
        (root / 'independent-audit.json').write_text(json.dumps(audit))
        return root, repair, audit

    def test_selection_reads_exact_geometry_and_preserves_rejected_local_audit(self):
        with tempfile.TemporaryDirectory() as directory:
            root, repair, audit = self.fixture(directory)
            selected = recess.selection_identity('recessed-core-09-200', root)
            self.assertEqual(selected['localGlbSha256'], audit['input']['sha256'])
            self.assertFalse(selected['localConfiguredChecksPass'])
            self.assertEqual(selected['localFailureReasons'], audit['failureReasons'])
            self.assertFalse(selected['remoteByteEqualityAssumed'])

    def test_stale_local_diagnosis_and_pre_joint_candidate_cannot_be_selected(self):
        with tempfile.TemporaryDirectory() as directory:
            root, repair, audit = self.fixture(directory)
            audit['input']['sha256'] = 'f' * 64
            (root / 'independent-audit.json').write_text(json.dumps(audit))
            with self.assertRaisesRegex(ValueError, 'COMPLETE_EXACT_INDEPENDENT_DIAGNOSIS_REQUIRED'):
                recess.selection_identity('recessed-core-09-200', root)
            repair.pop('wristLoadPaths')
            (root / 'repair-qa.json').write_text(json.dumps(repair))
            with self.assertRaisesRegex(ValueError, 'EXPLICIT_FINAL_WRIST_SUPPORT_EVIDENCE_REQUIRED'):
                recess.selection_identity('recessed-core-09-200', root)

    def test_wrong_setback_and_false_face_count_do_not_bind_a_candidate(self):
        with tempfile.TemporaryDirectory() as directory:
            root, repair, _ = self.fixture(directory)
            with self.assertRaisesRegex(ValueError, 'LOCAL_RECESS_SETTINGS_MISMATCH'):
                recess.selection_identity('recessed-core-15-200', root)
            repair['triangles'] = 8
            (root / 'repair-qa.json').write_text(json.dumps(repair))
            with self.assertRaisesRegex(ValueError, 'GEOMETRY_COUNT_OR_FINITE'):
                recess.selection_identity('recessed-core-09-200', root)

    def test_one_or_two_reviewed_variants_are_allowed_without_hiding_local_failures(self):
        self.assertEqual(recess.validate_configuration(self.cfg, now=0, code_hashes=self.hashes)['selectionEvidence']['recessed-core-09-200']['localFailedRegions'], self.item['localFailedRegions'])
        both = copy.deepcopy(self.cfg)
        both['variants']['recessed-core-15-200'] = recess.VARIANTS['recessed-core-15-200']
        both['selectionEvidence']['recessed-core-15-200'] = copy.deepcopy(self.item)
        recess.validate_configuration(both, now=0, code_hashes=self.hashes)

    def test_empty_selection_changed_setback_or_unbounded_variants_are_refused(self):
        for variants in ({}, {'unreviewed': recess.VARIANTS['recessed-core-09-200']},
                         {'recessed-core-09-200': {**recess.VARIANTS['recessed-core-09-200'], 'coreSetbackMm': 3.0}}):
            with self.assertRaisesRegex(ValueError, 'UNREVIEWED_RECESS_SETTINGS'):
                recess.validate_configuration({**self.cfg, 'variants': variants}, now=0, code_hashes=self.hashes)

    def test_joint_operation_cannot_expand_beyond_the_explicit_fixed_scope(self):
        changed = copy.deepcopy(self.cfg)
        changed['maxJointSupportPasses'] = 2
        with self.assertRaisesRegex(ValueError, 'JOINT_SUPPORT_SCOPE_CHANGED'):
            recess.validate_configuration(changed, now=0, code_hashes=self.hashes)
        changed = copy.deepcopy(self.cfg)
        changed['jointSupportPolicy']['declaredRadiusBeforeScaleMm'] = 3
        with self.assertRaisesRegex(ValueError, 'JOINT_SUPPORT_SCOPE_CHANGED'):
            recess.validate_configuration(changed, now=0, code_hashes=self.hashes)

    def test_local_evidence_cannot_approve_or_replace_remote_audit(self):
        for key, value in [('remoteAuditRequired', False), ('remoteByteEqualityAssumed', True), ('printReady', True)]:
            changed = copy.deepcopy(self.cfg)
            changed['selectionEvidence']['recessed-core-09-200'][key] = value
            with self.assertRaisesRegex(ValueError, 'SELECTION_MUST_NOT_PREAPPROVE'):
                recess.validate_configuration(changed, now=0, code_hashes=self.hashes)

    def test_template_requires_actual_model_and_completed_diagnosis(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, 'ACTUAL_CANDIDATE_AND_AUDIT_REQUIRED'):
                recess.selection_identity('recessed-core-09-200', directory)

    def test_changed_code_or_expired_owner_window_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'CPU_CODE_CHANGED_AFTER_ACTIVATION'):
            recess.validate_configuration({**self.cfg, 'codeSha256': {}}, now=0, code_hashes=self.hashes)
        with self.assertRaisesRegex(ValueError, 'INSUFFICIENT_TIME'):
            recess.validate_configuration(self.cfg, now=control.DEADLINE - control.MAX_RUNTIME, code_hashes=self.hashes)

    def test_old_control_activation_is_not_a_recess_activation(self):
        with self.assertRaisesRegex(ValueError, 'EXACT_RECESSED_CPU_REVISION_REQUIRED'):
            recess.validate_configuration({**self.cfg, 'id': control.REVISION}, now=0, code_hashes=self.hashes)
        self.assertNotEqual(control.REVISION, recess.REVISION)
        self.assertNotEqual(control.ACTIVATION, recess.ACTIVATION)


if __name__ == '__main__': unittest.main()
