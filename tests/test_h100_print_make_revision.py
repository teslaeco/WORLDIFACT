"""Synthetic closed tetrahedron fixtures; never customer or printing evidence."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools/runpod_worker'))
from tools.runpod_h100_print import make_revision as revision, prepare as prep, collect
from print_artifacts import write_stl, write_3mf
from print_geometry import assess_mesh
from test_h100_print_collect import glb, png


def encoded(value):
    return (json.dumps(value, indent=2, allow_nan=False) + '\n').encode()


class MakeRevisionFixture:
    """Finite real file bytes and synthetic review facts for offline validators."""
    def __init__(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.cfg = prep.config(allow_expired=True)
        self.parent_game = b'OFFLINE_SYNTHETIC_PARENT_GAME_NOT_A_CUSTOMER_MODEL'
        self.parent_print_qa = encoded({'status': 'REFUSED', **dict.fromkeys(revision.APPROVALS, False)})
        self.artifacts = {name: {'key': collect.PREFIX + name, 'bytes': 1, 'sha256': 'd' * 64,
            'mime': collect.ARTIFACT_TYPES[name]} for name in collect.BASE}
        for name, raw in (('outputs/game.glb', self.parent_game), ('outputs/print-qa.json', self.parent_print_qa)):
            self.artifacts[name].update(bytes=len(raw), sha256=revision.digest(raw))
        self.final = {'state': 'REVIEW_REQUIRED', 'fingerprint': 'a' * 64, 'makeStatus': 'REFUSED',
            'makeArtifactsExported': False, 'artifacts': list(self.artifacts.values())}
        self.result_raw = encoded(self.final)
        self.vertices = np.array([[0, 0, 0], [100, 0, 0], [0, 100, 0], [0, 0, 200]], dtype=float)
        self.faces = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]], dtype=np.int32)
        (self.root / 'make.glb').write_bytes(glb(b'', textured=False,
            vertices=self.vertices[:, [0, 2, 1]] * [1, 1, -1] / 1000))
        write_stl(self.root / 'make.stl', self.vertices, self.faces)
        write_3mf(self.root / 'make.3mf', self.vertices, self.faces)
        (self.root / 'make.blend').write_bytes(b'BLENDER-v403OFFLINE_FIXTURE_NO_REAL_BLENDER_OPEN_CLAIM')
        for index, name in enumerate(sorted(revision.PREVIEW_NAMES)):
            (self.root / name).write_bytes(png((64, 96), shift=index * 71))
        self.flags = dict.fromkeys(revision.APPROVALS, False)
        self.qa = {'schemaVersion': 1, 'revisionId': revision.REVISION_ID,
            'sourceGameSha256': revision.digest(self.parent_game), 'printProfile': self.cfg['printProfile'],
            'makeGeometry': assess_mesh(self.vertices, self.faces, mm_per_unit=1, profile=self.cfg['printProfile']),
            'wallThickness': {'status': 'UNKNOWN', 'minimumSampledMm': None, 'exhaustive': False},
            'files': [{'filename': name, 'bytes': (self.root/name).stat().st_size,
                       'sha256': revision.file_digest(self.root/name)} for name in sorted(revision.MAKE_NAMES)],
            'operations': [{'operation': 'SYNTHETIC_TEST_ONLY', 'reason': 'Offline validation fixture, not repair evidence.',
                            'regionBoundsMm': [[0, 0, 0], [100, 100, 200]]}],
            'blendInspection': {'opened': True, 'fileSha256': revision.file_digest(self.root/'make.blend'),
                'scenes': 1, 'meshObjects': 1, 'otherObjects': 0, 'images': 0, 'externalFiles': 0}, **self.flags}
        (self.root / 'make-qa.json').write_bytes(encoded(self.qa))
        gcode = '; SYNTHETIC SLICER TEST FIXTURE, NOT A CUSTOMER MODEL\nM83\n'
        for layer in range(1, 1001):
            gcode += f';LAYER_CHANGE\n;Z:{layer / 5}\nG1 Z{layer / 5} F100\nG1 X100 Y100 E1\n'
        (self.root/'make-ASSESSMENT_ONLY.gcode').write_text(gcode)
        self.slicer = {'schemaVersion': 1, 'fixtureOnly': False, 'purpose': 'LOCAL_GEOMETRY_ASSESSMENT',
            'input': {'sha256': revision.file_digest(self.root/'make.stl'), 'bytes': (self.root/'make.stl').stat().st_size},
            'slicer': {'version': '2.7.4', 'binarySha256': revision.SLICER_BINARY_SHA256,
                       'profileSha256': revision.SLICER_PROFILE_SHA256},
            'inputRescaled': False, 'inputRotated': False, 'slicerMayRepairInternally': True,
            'xyCenterTranslationOnly': True, 'approvals': {key: False for key in revision.APPROVALS if key != 'visualAccepted'},
            'status': 'SLICED_REVIEW_REQUIRED', 'exitCode': 0,
            'gcode': {'name': 'make-ASSESSMENT_ONLY.gcode', 'bytes': len(gcode.encode()),
                      'sha256': revision.digest(gcode.encode())},
            'summary': {'layerCount': 1000, 'minLayerZMm': .2, 'maxLayerZMm': 200,
                        'roles': {'External perimeter': 1000}, 'layers': []}}
        (self.root/'slicer-assessment.json').write_bytes(encoded(self.slicer))
        self.receipt = {'schemaVersion': 1, 'id': self.cfg['id'], 'revisionId': revision.REVISION_ID,
            'origin': revision.ORIGIN, **{key: self.cfg[key] for key in
                ('scope', 'jobId', 'image', 'sourceManifestSha256', 'reviewManifestSha256', 'printProfile')},
            'parent': {'executionRunId': revision.PARENT_RUN, 'executionSourceCommit': revision.PARENT_SOURCE,
                'resultSha256': revision.digest(self.result_raw), 'fingerprint': self.final['fingerprint'],
                'gameSha256': revision.digest(self.parent_game), 'gameBytes': len(self.parent_game),
                'printQaSha256': revision.digest(self.parent_print_qa), 'printQaBytes': len(self.parent_print_qa),
                'makeStatus': 'REFUSED', 'makeSha256': None},
            'producer': {'tool': 'Blender', 'version': '4.3.0 (synthetic fixture)',
                         'binarySha256': 'b' * 64, 'scriptSha256': 'c' * 64},
            'files': [], 'manualReview': {'accepted': True, 'reviewedAt': '2026-10-17T00:00:00Z',
                'reviewedBy': 'Synthetic offline fixture only', 'reviewedAssetSha256': [],
                'completeSubjectPreserved': True}, **self.flags}
        self.refresh()

    def refresh(self):
        self.receipt['files'] = [{'name': name, 'bytes': (self.root/name).stat().st_size,
            'sha256': revision.file_digest(self.root/name), 'mime': mime}
            for name, mime in sorted(revision.FILE_TYPES.items())]
        self.receipt['manualReview']['reviewedAssetSha256'] = [item['sha256'] for item in self.receipt['files']
            if item['name'] in revision.MAKE_NAMES | revision.PREVIEW_NAMES]
        self.rawreceipt = encoded(self.receipt)
        self.raw_receipt = self.rawreceipt
        (self.root/revision.RECEIPT_NAME).write_bytes(self.rawreceipt)
        self.paths = {name: self.root/name for name in revision.FILE_TYPES}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.temp.cleanup()


class MakeRevisionTests(unittest.TestCase):
    def test_receipt_is_finite_and_separate_from_refused_parent(self):
        with MakeRevisionFixture() as fixture:
            value = revision.validate_revision_receipt(fixture.rawreceipt, fixture.cfg)
            self.assertEqual(set(revision.FILE_TYPES), {item['name'] for item in value['files']})
            self.assertNotIn(revision.RECEIPT_NAME, revision.FILE_TYPES)
            self.assertIsNone(value['parent']['makeSha256'])
            self.assertEqual(value['origin'], 'LOCAL_CPU_REPAIR')
            self.assertTrue(all(revision.storage_spec(item)['key'].startswith(revision.PREFIX) for item in value['files']))

    def test_rejects_source_profile_parent_and_approval_changes(self):
        with MakeRevisionFixture() as fixture:
            mutations = [lambda x: x.update(scope='0' * 64), lambda x: x.update(image=x['image'][:-1]+'1'),
                lambda x: x['printProfile'].update(minWallMm=1.2), lambda x: x['parent'].update(makeStatus='REVIEW_REQUIRED'),
                lambda x: x['parent'].update(executionRunId='39067658200'), lambda x: x.update(printReady=True),
                lambda x: x.update(slicerVerified=True), lambda x: x['manualReview'].update(completeSubjectPreserved=False)]
            for mutation in mutations:
                with self.subTest(mutation=mutation):
                    value = copy.deepcopy(fixture.receipt)
                    mutation(value)
                    with self.assertRaises(revision.RevisionError):
                        revision.validate_revision_receipt(encoded(value), fixture.cfg)

    def test_rejects_private_path_mime_size_and_missing_review(self):
        with MakeRevisionFixture() as fixture:
            mutations = [lambda x: x['files'][0].update(name='../source.blend'),
                lambda x: x['files'][0].update(mime='application/zip'), lambda x: x['files'][0].update(bytes=True),
                lambda x: x['files'].pop(), lambda x: x['manualReview']['reviewedAssetSha256'].pop(),
                lambda x: x.update(privateSource='reference.png')]
            for mutation in mutations:
                with self.subTest(mutation=mutation):
                    value = copy.deepcopy(fixture.receipt)
                    mutation(value)
                    with self.assertRaises(revision.RevisionError):
                        revision.validate_revision_receipt(encoded(value), fixture.cfg)

    def test_duplicate_json_and_nonfinite_are_rejected(self):
        with MakeRevisionFixture() as fixture:
            for raw in (b'{"schemaVersion":1,"schemaVersion":1}', b'{"value":NaN}'):
                with self.assertRaises(revision.RevisionError):
                    revision.validate_revision_receipt(raw, fixture.cfg)

    def test_parent_checks_unchanged_original_bytes_and_all_eighteen_outputs(self):
        with MakeRevisionFixture() as fixture:
            marker = {'executionRunId': revision.PARENT_RUN, 'executionSourceCommit': revision.PARENT_SOURCE,
                'resultSha256': revision.digest(fixture.result_raw), 'plannerResume': {}, 'gpuResume': {}}
            revision.validate_parent(fixture.receipt, fixture.result_raw, fixture.final, fixture.artifacts, marker)
            with self.assertRaises(revision.RevisionError):
                revision.validate_parent(fixture.receipt, fixture.result_raw + b' ', fixture.final, fixture.artifacts, marker)
            missing = dict(fixture.artifacts)
            missing.pop('raw/decoder.npz')
            with self.assertRaises(revision.RevisionError):
                revision.validate_parent(fixture.receipt, fixture.result_raw, fixture.final, missing, marker)

    def test_actual_formats_topology_axes_and_slice_are_rechecked(self):
        with MakeRevisionFixture() as fixture:
            proof = revision.inspect_revision_files(fixture.receipt, fixture.paths, fixture.cfg)
            np.testing.assert_allclose(proof['make']['dimensionsMm'], [100, 200, 100], rtol=0, atol=.00001)
            self.assertEqual(proof['make']['topology'], {'status': 'PASS', 'componentCount': 1, 'boundaryEdges': 0})
            self.assertEqual(proof['slicerEvidence']['layerCount'], 1000)
            self.assertIs(proof['blenderOpenedByPublisher'], False)
            self.assertTrue(all(proof[flag] is False for flag in revision.APPROVALS))

    def test_rejects_fixture_slice_wrong_input_and_invented_layers(self):
        with MakeRevisionFixture() as fixture:
            mutations = [lambda x: x.update(fixtureOnly=True), lambda x: x['input'].update(sha256='0' * 64),
                lambda x: x['summary'].update(layerCount=999), lambda x: x['slicer'].update(profileSha256='0' * 64),
                lambda x: x['approvals'].update(slicerVerified=True)]
            for mutation in mutations:
                with self.subTest(mutation=mutation):
                    value = copy.deepcopy(fixture.slicer)
                    mutation(value)
                    (fixture.root/'slicer-assessment.json').write_bytes(encoded(value))
                    fixture.refresh()
                    with self.assertRaises(ValueError):
                        revision.inspect_revision_files(fixture.receipt, fixture.paths, fixture.cfg)

    def test_rejects_changed_file_and_private_blend_scene(self):
        with MakeRevisionFixture() as fixture:
            with (fixture.root/'make.stl').open('ab') as stream:
                stream.write(b'changed')
            with self.assertRaisesRegex(revision.RevisionError, 'MAKE_ACTUAL_FILE_BYTES_CHANGED'):
                revision.inspect_revision_files(fixture.receipt, fixture.paths, fixture.cfg)
        with MakeRevisionFixture() as fixture:
            fixture.qa['blendInspection']['images'] = 1
            (fixture.root/'make-qa.json').write_bytes(encoded(fixture.qa))
            fixture.refresh()
            with self.assertRaisesRegex(revision.RevisionError, 'MAKE_ONLY_OPENED_BLEND_REQUIRED'):
                revision.inspect_revision_files(fixture.receipt, fixture.paths, fixture.cfg)

    def test_closed_surface_claim_cannot_replace_actual_topology(self):
        with MakeRevisionFixture() as fixture:
            # All three formats have the same duplicated face and lack one
            # tetrahedron side. Bounds and triangle count alone cannot pass it.
            broken = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [0, 3, 2]], dtype=np.int32)
            (fixture.root/'make.stl').unlink()
            (fixture.root/'make.3mf').unlink()
            write_stl(fixture.root/'make.stl', fixture.vertices, broken)
            write_3mf(fixture.root/'make.3mf', fixture.vertices, broken)
            def mutate(doc):
                doc['asset']['generator'] = 'OFFLINE_BROKEN_TOPOLOGY_FIXTURE'
            raw = bytearray(glb(b'', textured=False, vertices=fixture.vertices[:, [0, 2, 1]] * [1, 1, -1] / 1000,
                                mutate=mutate))
            import struct
            json_length = struct.unpack_from('<I', raw, 12)[0]
            binary_start = 28 + json_length
            raw[binary_start+48:binary_start+72] = broken.astype('<u2').tobytes()
            (fixture.root/'make.glb').write_bytes(raw)
            for item in fixture.qa['files']:
                path = fixture.root/item['filename']
                item.update(bytes=path.stat().st_size, sha256=revision.file_digest(path))
            (fixture.root/'make-qa.json').write_bytes(encoded(fixture.qa))
            fixture.refresh()
            with self.assertRaisesRegex(revision.RevisionError, 'MAKE_ACTUAL_TOPOLOGY_NOT_PASSED'):
                revision.inspect_revision_files(fixture.receipt, fixture.paths, fixture.cfg)


if __name__ == '__main__':
    unittest.main()
