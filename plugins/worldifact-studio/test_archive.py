import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from archive import HERE, UPLOAD, build, validate


class UploadArchiveTest(unittest.TestCase):
    def test_build_matches_downloadable_zip_and_includes_hidden_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            candidate = Path(tmp) / UPLOAD
            digest = build(candidate)
            self.assertEqual(digest, validate(HERE / UPLOAD))
            with ZipFile(candidate) as archive:
                archive.extractall(tmp)
            self.assertEqual((Path(tmp) / ".codex-plugin/plugin.json").read_bytes(),
                             (HERE / "package/.codex-plugin/plugin.json").read_bytes())

    def test_owner_package_points_to_standalone_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            outer = Path(tmp) / "WORLDIFACT-Studio-0.2.1-PAKIET-WLASCICIELA.zip"
            with ZipFile(outer, "w") as archive:
                archive.write(HERE / UPLOAD, "WORLDIFACT-Studio-0.2.1-SZKIC.zip")
            check = subprocess.run([sys.executable, HERE / "archive.py", "check", outer],
                                   capture_output=True, text=True)
            self.assertEqual(check.returncode, 1)
            self.assertIn(f"Owner package selected. Choose {UPLOAD}", check.stderr)


if __name__ == "__main__":
    unittest.main()
