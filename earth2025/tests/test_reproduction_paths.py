"""Fresh-checkout checks for offline packaging and configurable experiment paths."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from importlib.util import module_from_spec, spec_from_file_location

EARTH = Path(__file__).resolve().parents[1]


class ReproductionTests(unittest.TestCase):
    def test_configured_results_and_archive_are_independent(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = Path(tmp) / "results"
            archive = Path(tmp) / "archive"
            command = [sys.executable, "-B", "-c",
                       "import json, training_paths as p; print(json.dumps([str(x) for x in "
                       "(p.SOURCE_ROOT, p.ROOT, p.index_for_verification(16), p.index_for_verification(32))]))"]
            env = dict(os.environ, PYTHONPATH=str(EARTH / "training"), EARTH_TRAIN_ROOT=str(results),
                       WORLDIFACT_ARCHIVE=str(archive))
            expected_index = Path("r9-width32-init-20261120") / "weights-index.json"
            paths = json.loads(subprocess.check_output(command, env=env, cwd=tmp))
            self.assertEqual(list(map(Path, paths)), [EARTH / "training", results,
                             results / "init16" / "weights-index.json", archive / expected_index])
            del env["WORLDIFACT_ARCHIVE"]
            paths = json.loads(subprocess.check_output(command, env=env, cwd=tmp))
            self.assertEqual(Path(paths[-1]), results / "reports" / expected_index)

    def test_unity_package_uses_shipped_sources_and_preserves_previous_output(self):
        spec = spec_from_file_location("unity_package", EARTH / "terrain/scripts/unity_package.py")
        package = module_from_spec(spec)
        spec.loader.exec_module(package)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "DCC").mkdir()
            fbx = out / "DCC/Aletsch.fbx"
            fbx.write_bytes(b"FBX example")
            texture = out / "Aletsch-Sentinel2B.jpg"
            texture.write_bytes(b"texture example")
            result = package.build(out)
            original = result.read_bytes()
            with tarfile.open(fileobj=io.BytesIO(original)) as tar:
                assets = {}
                for path in tar.getnames():
                    if path.endswith("/pathname"):
                        dest = tar.extractfile(path).read().decode()
                        guid = path.partition("/")[0]
                        assets[dest] = tar.extractfile(guid + "/asset").read()
                        self.assertIn(guid.encode(), tar.extractfile(guid + "/asset.meta").read())
            self.assertEqual(len(assets), 4)
            self.assertEqual(assets["Assets/WorldifactAletsch/Aletsch.fbx"], fbx.read_bytes())
            self.assertEqual(assets["Assets/WorldifactAletsch/Sentinel2B.jpg"], texture.read_bytes())
            self.assertIn(b"OpenField", assets["Assets/WorldifactAletsch/Editor/BuildAletsch.cs"])
            self.assertIn(b"Copernicus", assets["Assets/WorldifactAletsch/FieldCredit.txt"])
            texture.unlink()
            with self.assertRaises(FileNotFoundError):
                package.build(out)
            self.assertEqual(result.read_bytes(), original)
