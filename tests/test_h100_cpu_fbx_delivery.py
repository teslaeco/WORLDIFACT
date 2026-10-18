"""Offline CPU FBX delivery safety tests. No Blender/GPU/provider account accessed."""
import tempfile
from pathlib import Path
import unittest
from tools.runpod_h100_print import cpu_fbx_delivery as script

class LocalSourceTests(unittest.TestCase):
    def test_fbx_size_and_name_contract(self):
        self.assertEqual(script.BYTES,159786744)
        self.assertEqual(script.EXPECTED,
          "6b1a00fd87b189850d3f2e208ce946703a94087edac6a4bc98c50512fafce3a7")
        self.assertLess(script.MAX_FBX, 512*1024*1024)
    def test_bad_original_file_blocks_sealing(self):
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp)
            (d/"game.glb").write_bytes(b"FAKE")
            with self.assertRaisesRegex(script.Refused,"ORIGINAL_GAME_CHANGED_BEFORE_EXPORT"):
                script.seal(d,d/"sealed")
    def test_missing_fbx_never_claims_success(self):
        self.assertGreater(script.BYTES,0)
        with tempfile.TemporaryDirectory() as temp:
            out=Path(temp)/"sealed"
            with self.assertRaises(script.Refused):
                script.seal(Path(temp),out)
            self.assertFalse(out.exists())
    def test_local_reader_cannot_access_other_keys(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/"game.fbx";p.write_bytes(b"offline")
            local=script.LocalRead(p,"a"*64)
            with self.assertRaisesRegex(script.Refused,"LOCAL_READ_SCOPE_INVALID"):
                local.get_object(Bucket="wrong-bucket",Key="untrusted")
            with self.assertRaisesRegex(script.Refused,"LOCAL_READ_SCOPE_INVALID"):
                local.get_object(Bucket=script.BUCKET,Key="other-scope/private")
if __name__=="__main__":unittest.main()
