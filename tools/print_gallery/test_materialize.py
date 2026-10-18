import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from tools.print_gallery.materialize import load_receipt, validate_marker, artifact_record, BASELINE, activation_template
from tools.print_gallery.add_to_release import snapshot, assert_preserved, compose

PREFIX = 'jobs/' + 'a' * 64 + '/d64ab0c5-d386-4ac4-8171-18d5b4d13d48/manufacturing/review/'


class ReadOnlyReceiptTest(unittest.TestCase):
    def test_receipt_requires_exact_remote_bytes_not_reformatted_equivalence(self):
        raw = b'{"files":[]}'
        spec = {'key': PREFIX + 'result.json', 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
        class Store:
            def read(self, key, limit):
                return raw
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(load_receipt(Store(), spec, Path(tmp) / 'result.json'), {'files': []})
            with self.assertRaisesRegex(ValueError, 'fingerprint'):
                load_receipt(Store(), {**spec, 'sha256': 'b' * 64}, Path(tmp) / 'wrong.json')

    def test_candidate_artifact_cannot_escape_its_authenticated_result_prefix(self):
        record = {'key': PREFIX + 'candidate/make.glb', 'bytes': 64, 'sha256': 'a' * 64, 'mime': 'application/octet-stream'}
        self.assertEqual(artifact_record(record, PREFIX), record)
        with self.assertRaises(ValueError):
            artifact_record({**record, 'key': PREFIX + '../other/make.glb'}, PREFIX)
        with self.assertRaises(ValueError):
            artifact_record(record, PREFIX + 'different-candidate/')

    def test_publication_activation_cannot_change_the_original_baseline(self):
        marker = {'schemaVersion': 1, 'id': 'overnight-print-gallery-20261019', 'baselineVersionId': BASELINE,
                  'priorMake': True, 'candidates': []}
        self.assertEqual(validate_marker(marker), marker)
        with self.assertRaises(ValueError):
            validate_marker({**marker, 'baselineVersionId': '00000000-0000-0000-0000-000000000000'})
        with self.assertRaises(ValueError):
            validate_marker({**marker, 'priorMake': False})

    def test_typed_stl_and_3mf_are_allowed_only_for_their_matching_file_types(self):
        base = {'bytes': 64, 'sha256': 'a' * 64}
        for name, mime in (('make.stl', 'model/stl'), ('make.3mf', 'model/3mf')):
            record = {**base, 'key': PREFIX + name, 'mime': mime}
            self.assertEqual(artifact_record(record, PREFIX), record)
            with self.assertRaises(ValueError):
                artifact_record({**record, 'key': PREFIX + 'make.glb'}, PREFIX)
        with self.assertRaises(ValueError):
            artifact_record({**base, 'key': PREFIX + 'make.stl', 'mime': 'model/unknown'}, PREFIX)
        with self.assertRaisesRegex(ValueError, 'file role'):
            artifact_record({**base, 'key': PREFIX + 'original.glb', 'mime': 'model/gltf-binary'}, PREFIX, 'make.glb')

    def test_twelve_selected_exports_are_allowed_but_a_thirteenth_or_missing_retained_make_is_rejected(self):
        candidates = []
        for index in range(13):
            name = f'test-{index:02}'
            candidates.append({'variantId': name,
                'receipt': {'key': PREFIX + name + '/result.json', 'bytes': 50, 'sha256': 'a' * 64},
                'model': {'id': name, 'title': 'Actual export selected for review', 'summary': 'Unsliced geometry test.',
                    'kind': 'TEST', 'status': 'UNSLICED', 'sourceGameUrl': '/robot-front-print-v2/', 'sourceGameSha256': 'b' * 64}})
        marker = activation_template(candidates[:12])
        self.assertEqual(len(validate_marker(marker)['candidates']), 12)
        with self.assertRaisesRegex(ValueError, 'Candidate limit'):
            validate_marker(activation_template(candidates))
        with self.assertRaises(ValueError):
            validate_marker({**marker, 'priorMake': False})


class AdditiveCompositionTest(unittest.TestCase):
    def test_existing_bytes_are_preserved_and_only_gallery_is_added(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); dist = root / 'dist'; package = root / 'package'
            dist.mkdir(); package.mkdir()
            (dist / 'index.html').write_text('existing app')
            (dist / 'billing.js').write_text('existing billing')
            (package / 'index.html').write_text('new gallery')
            old = snapshot(dist); package_files = snapshot(package)
            receipt = {'files': [{'path': name, **value} for name, value in package_files.items()]}
            result = compose(dist, package, receipt)
            self.assertEqual(result['existing'], old)
            self.assertEqual(result['addedFiles'], 1)
            self.assertEqual((dist / 'billing.js').read_text(), 'existing billing')
            with self.assertRaisesRegex(ValueError, 'must not exist'):
                compose(dist, package, receipt)

    def test_changed_or_removed_existing_file_and_outside_additions_are_rejected(self):
        before = {'index.html': {'sha256': 'a', 'bytes': 1}}
        for after in ({'print-tests/index.html': {}}, {'index.html': {}, 'print-tests/index.html': {}},
                      {**before, 'unrelated.js': {}}):
            with self.subTest(after=after), self.assertRaises(ValueError):
                assert_preserved(before, after)

    def test_public_package_may_not_add_private_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); dist = root / 'dist'; package = root / 'package'
            dist.mkdir(); package.mkdir(); (dist / 'index.html').write_text('app')
            (package / 'private-result.json').write_text('{}')
            receipt = {'files': [{'path': name, **value} for name, value in snapshot(package).items()]}
            with self.assertRaisesRegex(ValueError, 'Unreviewed gallery path'):
                compose(dist, package, receipt)
            self.assertFalse((dist / 'print-tests').exists())


if __name__ == '__main__':
    unittest.main()
