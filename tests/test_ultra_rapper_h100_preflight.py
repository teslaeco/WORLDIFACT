"""CPU-only tests for owner-only preflight; never call provider or print a key."""
import hashlib
import io
import json
import pathlib
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "ultra_rapper"))
import runpod_h100_preflight as p


class RunpodRapperPreflightTests(unittest.TestCase):
    def source(self, *, alter=False):
        raw=b"\x89PNG\r\n\x1a\n" + b"private-test-image" + (b"x" if alter else b"")
        expected=hashlib.sha256(b"\x89PNG\r\n\x1a\n" + b"private-test-image").hexdigest()
        directory=tempfile.TemporaryDirectory()
        path=pathlib.Path(directory.name)/"private.zip"
        with ZipFile(path,"w") as z:
            z.writestr(p.PREFIX+"hero_front.png",raw)
        return directory,path,{"hero_front.png": expected}

    def test_exact_one_owned_reference_passes_with_synthetic_pin(self):
        folder,path,expected=self.source()
        try:
            with patch.dict(p.EXPECTED,expected,clear=True):
                self.assertTrue(p.verify_source(path))
        finally:folder.cleanup()

    def test_changed_bytes_refused(self):
        folder,path,expected=self.source(alter=True)
        try:
            with patch.dict(p.EXPECTED,expected,clear=True):
                with self.assertRaisesRegex(ValueError,"OWNER_IMAGE_SHA_MISMATCH"):
                    p.verify_source(path)
        finally:folder.cleanup()

    def test_missing_source_refused(self):
        with self.assertRaisesRegex(ValueError,"OWNER_SOURCE_ARCHIVE_MISSING"):
            p.verify_source("/no-such-private-source.zip")

    def test_ephemeral_disk_does_not_count_as_persistent(self):
        with self.assertRaisesRegex(ValueError,"NO_VERIFIED_DURABLE_STORAGE"):
            p.require_persistent_storage("EPHEMERAL_POD_DISK")
        self.assertEqual(p.require_persistent_storage("VERIFIED_OWNER_R2"), "VERIFIED_OWNER_R2")
        self.assertEqual(p.require_persistent_storage("VERIFIED_OWNER_RUNPOD_NETWORK_VOLUME"),
                         "VERIFIED_OWNER_RUNPOD_NETWORK_VOLUME")

    def test_real_cuda_sm90_required_before_reporting_ready(self):
        folder,path,expected=self.source()
        try:
            fake=torch=types.SimpleNamespace()
            fake.cuda=types.SimpleNamespace(is_available=lambda:True,
               get_device_properties=lambda _:types.SimpleNamespace(name="NVIDIA A100",major=8,minor=0,total_memory=80*1024**3))
            with patch.dict(p.EXPECTED,expected,clear=True),patch.dict(sys.modules,{"torch":fake}):
                with patch.object(p.shutil,"disk_usage",return_value=types.SimpleNamespace(free=230*1024**3)):
                    with self.assertRaisesRegex(ValueError,"REAL_SM90_H100_NOT_VERIFIED"):
                        p.examine(path,path.parent,persistence="VERIFIED_OWNER_R2")
        finally:folder.cleanup()

    def test_valid_synthetic_gpu_does_not_start_paid_gpu(self):
        folder,path,expected=self.source()
        try:
            fake=types.SimpleNamespace(cuda=types.SimpleNamespace(
                is_available=lambda:True,
                get_device_properties=lambda _:types.SimpleNamespace(name="NVIDIA H100",major=9,minor=0,total_memory=80*1024**3)))
            with patch.dict(p.EXPECTED,expected,clear=True),patch.dict(sys.modules,{"torch":fake}):
                with patch.object(p.shutil,"disk_usage",return_value=types.SimpleNamespace(free=230*1024**3)):
                    result=p.examine(path,path.parent,persistence="VERIFIED_OWNER_RUNPOD_NETWORK_VOLUME")
            self.assertFalse(result["paidInferenceStarted"])
            self.assertFalse(result["commercialEngineLicenseApproved"])
        finally:folder.cleanup()


if __name__=="__main__":
    unittest.main()
