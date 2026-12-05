"""In-memory unit tests: never put original owner's images in public GitHub."""
import hashlib
import json
from pathlib import Path
import struct
import sys
from tempfile import NamedTemporaryFile
import unittest
import warnings
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools' / 'ultra_rapper'))
from verify_package import IMAGES, PREFIX, verify_reference_archive


class UltraRapperReferenceTests(unittest.TestCase):
    def archive(self, corrupt=False, duplicate=False, missing=False):
        img = b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR' + struct.pack('>II', 1, 1) + b'unit_test_bytes'
        expected = {'front_view_uncalibrated.png': (hashlib.sha256(img).hexdigest(), 1, 1)}
        manifest = {'project': 'WORLDIFACT ULTRA', 'images': {
            'front_view_uncalibrated.png': {'sha256': expected['front_view_uncalibrated.png'][0],
                                            'dimensions': [1, 1]}}}
        temp = NamedTemporaryFile(suffix='.zip', delete=False)
        temp.close()
        with ZipFile(temp.name, 'w') as archive:
            if not missing:
                archive.writestr(PREFIX + 'front_view_uncalibrated.png', img + (b'altered' if corrupt else b''))
            if duplicate:
                with warnings.catch_warnings():
                    warnings.simplefilter('ignore', UserWarning)
                    archive.writestr(PREFIX + 'front_view_uncalibrated.png', img)
            archive.writestr(PREFIX + 'reference_manifest.json', json.dumps(manifest))
            archive.writestr(PREFIX + 'CODEX_TASK.md', '# inert')
        return temp.name, expected

    def test_exact_archive_is_provenance_only(self):
        path, pinned = self.archive()
        try:
            with patch.dict(IMAGES, pinned, clear=True):
                result = verify_reference_archive(path)
            self.assertTrue(result['valid'])
            self.assertFalse(result['authorizes_gpu'])
            self.assertFalse(result['calibrated_cameras'])
            self.assertFalse(result['segmentation_masks_verified'])
        finally:
            Path(path).unlink()

    def test_one_changed_byte_fails_closed(self):
        path, pinned = self.archive(corrupt=True)
        try:
            with patch.dict(IMAGES, pinned, clear=True):
                with self.assertRaisesRegex(ValueError, 'sha256 mismatch'):
                    verify_reference_archive(path)
        finally:
            Path(path).unlink()

    def test_missing_or_duplicate_fails_closed(self):
        for change in ('missing', 'duplicate'):
            path, pinned = self.archive(**{change: True})
            try:
                with patch.dict(IMAGES, pinned, clear=True):
                    with self.assertRaisesRegex(ValueError, 'missing, repeated or unexpected'):
                        verify_reference_archive(path)
            finally:
                Path(path).unlink()


if __name__ == '__main__':
    unittest.main()
