import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from tools.print_gallery.build import package_asset, public_url, verified_input, inventory, build, validate_package_budget, PART_BYTES, MAX_PACKAGE_BYTES


class PublicTransportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / 'make.glb'
        self.payload = b'actual-model-transport-bytes'
        self.source.write_bytes(self.payload)
        self.spec = {'path': str(self.source), 'bytes': len(self.payload),
                     'sha256': hashlib.sha256(self.payload).hexdigest()}

    def test_chunks_reconstruct_exact_file_and_all_hashes(self):
        result = package_asset(self.spec, 'make', '.glb', self.root / 'public/assets', part_bytes=7)
        reconstructed = bytearray()
        for index, part in enumerate(result['parts']):
            self.assertTrue(part['path'].endswith(f'.part-{index:04}'))
            payload = (self.root / 'public' / part['path']).read_bytes()
            self.assertLessEqual(len(payload), 7)
            self.assertEqual(hashlib.sha256(payload).hexdigest(), part['sha256'])
            reconstructed.extend(payload)
        self.assertEqual(bytes(reconstructed), self.payload)
        self.assertEqual(hashlib.sha256(reconstructed).hexdigest(), result['sha256'])
        self.assertNotIn('path', result)

    def test_changed_input_is_rejected_before_public_copy(self):
        self.source.write_bytes(b'x' * len(self.payload))
        with self.assertRaisesRegex(ValueError, 'fingerprint'):
            package_asset(self.spec, 'make', '.glb', self.root / 'public/assets')
        self.assertFalse((self.root / 'public').exists())

    def test_private_source_names_and_external_destinations_are_rejected(self):
        for stem in ('original', 'decoder', '../make', 'https://private.example/file'):
            with self.subTest(stem=stem), self.assertRaises(ValueError):
                package_asset(self.spec, stem, '.glb', self.root / 'assets')
        for url in ('https://example.com/', '//example.com/', '/safe/../secret/', '/safe/?token=x', '/safe/#x'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                public_url(url)

    def test_symlinks_are_not_accepted_as_private_inputs_or_public_files(self):
        link = self.root / 'linked.glb'
        link.symlink_to(self.source)
        with self.assertRaises(ValueError):
            verified_input({**self.spec, 'path': str(link)})
        with self.assertRaises(ValueError):
            inventory(self.root)

    def test_receipt_and_asset_record_do_not_disclose_input_path(self):
        result = package_asset(self.spec, 'make', '.glb', self.root / 'public/assets')
        record = inventory(self.root / 'public')
        self.assertNotIn(str(self.root), json.dumps([result, record]))
        self.assertEqual(result['bytes'], len(self.payload))

    def test_existing_package_cannot_be_overwritten(self):
        spec = {'schemaVersion': 1, 'galleryId': 'print-tests',
                'baseline': {'origin': 'https://worldifact.xodobrox.workers.dev',
                             'versionId': 'f626baa1-667a-436c-a975-e0a641870d79'},
                'models': [{'id': 'test'}]}
        with self.assertRaisesRegex(ValueError, 'overwrite'):
            build(spec, self.root)

    def test_extra_candidate_capacity_does_not_relax_exact_aggregate_or_per_file_byte_limits(self):
        full, remainder = divmod(MAX_PACKAGE_BYTES, PART_BYTES)
        records = [{'bytes': PART_BYTES} for _ in range(full)] + [{'bytes': remainder}]
        validate_package_budget(records)
        records[-1]['bytes'] += 1
        with self.assertRaisesRegex(ValueError, 'package byte limit'):
            validate_package_budget(records)
        with self.assertRaisesRegex(ValueError, 'static asset limit'):
            validate_package_budget([{'bytes': PART_BYTES + 1}])


if __name__ == '__main__':
    unittest.main()
