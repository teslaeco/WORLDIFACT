import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import build_worker


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'demo').mkdir()
        (self.root / 'demo/index.html').write_text('<!doctype html><title>Fixture</title>')
        self.template = Path(__file__).with_name('worker.template.mjs').read_text()

    def build(self, names):
        return build_worker.build(self.root, names, self.template)

    def test_selected_files_only_and_integrity(self):
        (self.root / 'private.txt').write_text('not selected')
        worker, receipt = self.build(['demo/index.html'])
        self.assertNotIn('private.txt', worker)
        self.assertEqual(list(receipt['files']), ['demo/index.html'])
        self.assertEqual(receipt['files']['demo/index.html']['size'], 37)
        self.assertEqual(receipt['status'], 'prepared_not_deployed')

    def test_zip_has_safe_download_name(self):
        (self.root / 'extension.zip').write_bytes(b'PK\x03\x04')
        _, receipt = self.build(['demo/index.html', 'extension.zip'])
        self.assertEqual(receipt['files']['extension.zip']['download'], 'extension.zip')

    def test_traversal_absolute_encoding_and_duplicate_refused(self):
        for value in ('../secret.txt', '/index.html', './demo/index.html', 'x//index.html', 'x/../index.html', '%69ndex.html', 'bad\\name.txt'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.build(['demo/index.html', value])
        with self.assertRaises(ValueError):
            self.build(['demo/index.html', 'demo/index.html'])

    def test_symlink_alias_refused(self):
        (self.root / 'alias.html').symlink_to(self.root / 'demo/index.html')
        with self.assertRaises(ValueError):
            self.build(['demo/index.html', 'alias.html'])

    def test_symlink_parent_refused(self):
        (self.root / 'alias').symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.build(['demo/index.html', 'alias/demo/index.html'])

    def test_missing_unknown_type_and_no_index_refused(self):
        (self.root / 'secret.pem').write_text('dummy')
        for names in (['demo/index.html', 'missing.js'], ['demo/index.html', 'secret.pem'], []):
            with self.subTest(names=names), self.assertRaises(ValueError):
                self.build(names)

    def test_per_file_and_total_budgets(self):
        with patch.object(build_worker, 'MAX_FILE_BYTES', 10), self.assertRaises(ValueError):
            self.build(['demo/index.html'])
        with patch.object(build_worker, 'MAX_TOTAL_BYTES', 10), self.assertRaises(ValueError):
            self.build(['demo/index.html'])

    def test_invalid_utf8_refused(self):
        (self.root / 'bad.js').write_bytes(b'\xff')
        with self.assertRaises(UnicodeDecodeError):
            self.build(['demo/index.html', 'bad.js'])

    def test_template_must_have_one_marker(self):
        for template in ('no marker', '__TOUCH_CONTROL_ASSETS__ __TOUCH_CONTROL_ASSETS__'):
            with self.assertRaises(ValueError):
                build_worker.build(self.root, ['demo/index.html'], template)


if __name__ == '__main__':
    unittest.main()
