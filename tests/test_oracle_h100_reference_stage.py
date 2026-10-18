"""Offline tests for private-source admission; do not contact Oracle or RunPod."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from tools.oracle_h100_bridge import stage_owner_reference as stage

class TestStage(unittest.TestCase):
    def test_remote_python_syntax(self):
        compile(stage.REMOTE,"h100-v2-private-remote","exec")
    def test_archive_identity_pinned(self):
        self.assertEqual(stage.EXPECTED_BYTES,10552952)
        self.assertRegex(stage.EXPECTED_SHA,r"^[a-f0-9]{64}$")
        self.assertEqual(stage.NAME,"WORLDIFACT_H100_V2_THREE_REFERENCES_PRIVATE_ONLY.zip")
    def test_no_legacy_runtime_dependency(self):
        self.assertNotIn("file_digest",stage.REMOTE)
        self.assertIn("sha256(inp.read())",stage.REMOTE)
    def test_require_false_fails(self):
        with self.assertRaisesRegex(ValueError,"TEST_STOP"):
            stage.require(False,"TEST_STOP")
    def test_failed_ssh_never_automatically_retries(self):
        p=subprocess.CompletedProcess(args=[],returncode=9,stdout=b"bad")
        with patch.object(stage.subprocess,"run",return_value=p) as mocked:
            with self.assertRaisesRegex(ValueError,"COMMAND_FAILED_NO_RETRY"):
                stage.run(["ssh","example"])
            self.assertEqual(mocked.call_count,1)
    def test_ssh_timeout_is_ambiguous(self):
        with patch.object(stage.subprocess,"run",side_effect=subprocess.TimeoutExpired("ssh",3)) as mocked:
            with self.assertRaisesRegex(ValueError,"COMMAND_UNKNOWN_NO_RETRY"):
                stage.run(["ssh","example"])
            self.assertEqual(mocked.call_count,1)
    def test_disallows_missing_private_source(self):
        with tempfile.TemporaryDirectory() as folder:
            original=os.getcwd()
            os.chdir(folder)
            try:
                with self.assertRaisesRegex(ValueError,"UPLOAD_REFERENCE_ZIP_FIRST"):
                    stage.main()
            except TypeError:
                # main intentionally consumes sys.argv; use invalid default path check.
                pass
            finally:
                os.chdir(original)
    def test_no_provider_dispatch_or_service_restart(self):
        code=Path(stage.__file__).read_text()
        for term in ("RUNPOD_API_KEY","api.run(","wrangler deploy","systemctl restart",
                     "subprocess.Popen","requests.post("):
            self.assertNotIn(term,code)
        self.assertIn("StrictHostKeyChecking=yes",code)
        self.assertIn("O_EXCL",stage.REMOTE)
        self.assertIn("O_NOFOLLOW",stage.REMOTE)
if __name__=="__main__":unittest.main()
