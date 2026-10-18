"""Offline safety tests; no Oracle VM network, secrets or paid jobs."""
import subprocess
import unittest
from unittest.mock import patch
from tools.oracle_h100_bridge import inspect_oracle_status as checker

class InspectorTests(unittest.TestCase):
    def test_vm_code_parses_without_execution(self):
        compile(checker.REMOTE, "remote_oracle_readonly.py", "exec")
    def test_old_lease_identity_fixed(self):
        self.assertEqual(checker.RELEASE, "7f357323fafb362bd72cf05799a4bba8f5100d52")
        self.assertEqual(len(checker.REVIEWED_SERVER), 64)
    def test_readonly_not_installer_or_gpu(self):
        remote=checker.REMOTE
        for op in ("CREATE TABLE", "DELETE FROM", "UPDATE jobs", "INSERT INTO",
                   "systemctl --user restart", "subprocess.Popen", "runpodctl", "requests.post"):
            self.assertNotIn(op, remote)
        self.assertIn("mode=ro",remote)
        self.assertIn("PRAGMA query_only=ON",remote)
        self.assertIn("safeToAttemptProductionUpdate",remote)
    def test_ambiguous_cli_is_stopped_not_retried(self):
        with patch.object(checker.subprocess,"run",side_effect=subprocess.TimeoutExpired("ssh",2)) as m:
            with self.assertRaisesRegex(checker.Refused,"READONLY_CHECK_UNCONFIRMED"):
                checker.call(["ssh","test"])
            self.assertEqual(m.call_count,1)
    def test_unknown_vm_fails(self):
        with patch.object(checker,"call",return_value=b'["a", "b"]'):
            with self.assertRaisesRegex(checker.Refused,"EXPECTED_ONE_ORACLE_RESOURCE"):
                checker.one(["search"],{})
    def test_single_known_host_policy(self):
        import inspect
        s=inspect.getsource(checker.main)
        self.assertIn("StrictHostKeyChecking=yes",s)
        self.assertIn("BatchMode=yes",s)

if __name__=="__main__": unittest.main()
