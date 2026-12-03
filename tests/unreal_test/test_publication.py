import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location('publication_builder', Path(__file__).parents[2] / 'tools/unreal_test/publication/build_worker.py')
builder = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(builder)


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.base = Path(self.directory.name)
        self.root = self.base / 'site'; self.root.mkdir()
        self.glb = 'models/test/test.glb'
        self.blend = 'models/test/test.blend'
        self.content = b'123456789'
        self.sha = hashlib.sha256(self.content).hexdigest()
        self.asset = {'glb': self.glb, 'glb_bytes': 9, 'glb_sha256': self.sha,
                      'blend': self.blend, 'blend_bytes': 9, 'blend_sha256': self.sha,
                      'views': [{'path': f'renders/test/{i}.jpg'} for i in range(10)], 'unreal_verified': False}
        self.catalog = {'assets': [self.asset]}
        self.mapping = {self.glb: {'parts': [{'key': 'private-parts/test/0.bin', 'size': 5}, {'key': 'private-parts/test/1.bin', 'size': 4}], 'size': 9, 'sha256': self.sha}}
        for path in [self.glb, self.blend, *[v['path'] for v in self.asset['views']], 'index.html', 'private-parts/test/0.bin']:
            target = self.root / path; target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(self.content)
        (self.base / 'worker.template.mjs').write_text('const allowlist = /*ALLOWLIST*/{};')

    def run_build(self):
        (self.root / 'catalog.json').write_text(json.dumps(self.catalog))
        (self.base / 'multipart-files.json').write_text(json.dumps(self.mapping))
        return builder.build(self.base)

    def test_original_slices_bind_parts_and_hide_private_paths(self):
        result = self.run_build()
        self.assertEqual(result['multipart_originals'], 1)
        source = (self.base / 'worker.mjs').read_text()
        allow = json.loads(source.removeprefix('const allowlist = ').removesuffix(';'))
        self.assertNotIn('private-parts/test/0.bin', allow)
        self.assertEqual(allow[self.glb]['size'], 9)
        self.assertEqual(allow[self.glb]['parts'][0]['sha256'], hashlib.sha256(b'12345').hexdigest())
        self.assertEqual(allow[self.glb]['parts'][1]['etag'], hashlib.md5(b'6789', usedforsecurity=False).hexdigest())

    def test_native_import_claim_requires_hash_bound_engine_receipt(self):
        self.asset['unreal_verified'] = True
        relative = 'engine-evidence/verified.json'
        self.asset['engine_review'] = {'report': relative, 'report_sha256': '0' * 64}
        with self.assertRaisesRegex(ValueError, 'receipt does not match'):
            self.run_build()
        path = self.root / relative
        path.parent.mkdir()
        receipt = {'source_sha256': '0' * 64, 'engine_version': '5.8.4', 'imported_assets': 3}
        path.write_text(json.dumps(receipt))
        self.asset['engine_review']['report_sha256'] = builder.digest(path)
        with self.assertRaisesRegex(ValueError, 'does not substantiate'):
            self.run_build()
        receipt['source_sha256'] = self.sha
        path.write_text(json.dumps(receipt))
        self.asset['engine_review']['report_sha256'] = builder.digest(path)
        self.run_build()

    def test_render_only_entry_keeps_both_source_files_private(self):
        self.asset['release_mode'] = 'renders'
        self.mapping = {}
        with self.assertRaisesRegex(ValueError, 'unpublished'):
            self.run_build()
        del self.asset['glb'], self.asset['blend']
        self.run_build()
        source = (self.base / 'worker.mjs').read_text()
        allow = json.loads(source.removeprefix('const allowlist = ').removesuffix(';'))
        self.assertNotIn(self.glb, allow)
        self.assertNotIn(self.blend, allow)
        self.assertIn('renders/test/0.jpg', allow)

    def test_multipart_requires_full_source_to_bind_part_order(self):
        (self.root / self.glb).unlink()
        with self.assertRaisesRegex(ValueError, 'Staged original required'): self.run_build()

    def test_multipart_paths_hashes_sizes_and_reused_keys_are_rejected(self):
        original = copy.deepcopy(self.mapping)
        mutations = [lambda m: m.update(size=8), lambda m: m.update(sha256='a' * 64),
                     lambda m: m['parts'][0].update(key='../secret'),
                     lambda m: m['parts'][0].update(key='models/private.bin'),
                     lambda m: m['parts'][1].update(key=m['parts'][0]['key']),
                     lambda m: m['parts'][0].update(size=builder.MAX_PART_BYTES + 1)]
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                self.mapping = copy.deepcopy(original); mutate(self.mapping[self.glb])
                with self.assertRaises(ValueError): self.run_build()

    def test_unlinked_multipart_original_is_rejected(self):
        self.mapping['models/private/secret.glb'] = self.mapping.pop(self.glb)
        with self.assertRaisesRegex(ValueError, 'catalog-linked'): self.run_build()

    def test_full_staged_file_must_match_streaming_receipt(self):
        (self.root / self.glb).write_bytes(b'xxxxxxxxx')
        with self.assertRaisesRegex(ValueError, 'Staged original'): self.run_build()

    def test_supplementary_original_is_explicit_and_verified(self):
        relative = 'scenes/pilot-flight/seated.glb'; target = self.root / relative
        target.parent.mkdir(parents=True); target.write_bytes(self.content)
        self.catalog['supplementary_files'] = [{'path': relative, 'size': 9, 'sha256': self.sha}]
        self.run_build()
        target.write_bytes(b'wrong')
        with self.assertRaisesRegex(ValueError, 'Supplementary artifact'): self.run_build()

    def test_staging_symlink_escape_is_rejected(self):
        outside = self.base / 'private'; outside.write_bytes(b'private')
        (self.root / 'leak.txt').symlink_to(outside)
        with self.assertRaisesRegex(ValueError, 'symlink'): self.run_build()

    def test_internal_symlink_cannot_publish_private_part_alias(self):
        (self.root / 'alias.bin').symlink_to(self.root / 'private-parts/test/0.bin')
        with self.assertRaisesRegex(ValueError, 'symlink'): self.run_build()

    def test_multiple_scenes_and_details_stay_separate_from_ten_views(self):
        scene = {'image': 'scenes/coast/hero.png', 'blend': 'scenes/coast/master.blend', 'views': [{'path': 'scenes/coast/viewpoint.png'}], 'unreal_verified': False}
        self.catalog['scenes'] = [scene]
        detail = {'path': 'renders/test/detail.png', 'source_sha256': self.sha}
        self.asset['details'] = [detail]
        for relative in [scene['image'], scene['blend'], scene['views'][0]['path'], detail['path'], 'scenes/coast/private.bin']:
            path = self.root / relative; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(b'proof')
        self.run_build()
        allow = json.loads((self.base / 'worker.mjs').read_text().removeprefix('const allowlist = ').removesuffix(';'))
        self.assertIn(scene['blend'], allow); self.assertIn(detail['path'], allow)
        self.assertNotIn('scenes/coast/private.bin', allow)
        self.assertEqual(len(self.asset['views']), 10)
        self.catalog.pop('scenes'); self.catalog['scene'] = scene
        self.run_build()  # Legacy single-scene catalogs remain valid.

    def test_detail_render_requires_current_model_hash(self):
        self.asset['details'] = [{'path': 'renders/test/detail.png', 'source_sha256': 'b' * 64}]
        with self.assertRaisesRegex(ValueError, 'another model'): self.run_build()


if __name__ == '__main__': unittest.main()
