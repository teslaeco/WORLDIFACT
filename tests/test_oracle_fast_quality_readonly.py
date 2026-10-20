"""Oracle FAST live probe never changes worker state or uses network."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sqlite3
import hashlib

SRC=Path(__file__).resolve().parents[1]/"tools"/"fast_quality_v2"/"oracle_readonly_status.py"
SPEC=importlib.util.spec_from_file_location("oracle_fast_readonly",SRC)
o=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(o)

class ReadOnlyProbeTests(unittest.TestCase):
    def populate(self,home):
        for name in o.KNOWN:
            item=home/name
            item.parent.mkdir(parents=True,exist_ok=True)
            item.write_bytes(b"fixture"+name.encode())
        (home/"state").mkdir()
        db=sqlite3.connect(home/"state"/"jobs.sqlite")
        db.execute("CREATE TABLE jobs(state TEXT)")
        db.commit();db.close()

    def test_unknown_source_rejected_without_modification(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);self.populate(root)
            with patch.object(o,"service",return_value="active"):
                result=o.snapshot(root)
            self.assertEqual(result["sourceIdentity"],"DIFFERENT_RELEASE_NEEDS_RECONCILIATION")
            self.assertEqual(result["pendingJobs"],0)
            self.assertFalse(result["readyToUpgrade"])
            self.assertEqual(result["paidAstraCalls"],0)
            self.assertEqual(result["serviceRestarts"],0)

    def test_busy_queue_reported(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);self.populate(root)
            db=sqlite3.connect(root/"state"/"jobs.sqlite")
            db.execute("INSERT INTO jobs VALUES ('running')")
            db.commit();db.close()
            with patch.object(o,"service",return_value="active"):
                result=o.snapshot(root)
            self.assertEqual(result["pendingJobs"],1)
            self.assertFalse(result["readyToUpgrade"])

    def test_missing_source_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            with patch.object(o,"service",return_value="active"):
                r=o.snapshot(Path(d))
            self.assertFalse(r["readyToUpgrade"])
            self.assertEqual(r["sourceIdentity"],"MISSING_OR_UNSAFE")

    def test_missing_operator_credentials_are_classified_without_values(self):
        self.assertEqual(o.admission_status("", "", ""), "ORACLE_MAINTENANCE_HOST_MISSING")
        self.assertEqual(o.admission_status("1.1.1.1", "", "a"), "ORACLE_MAINTENANCE_KNOWN_HOSTS_MISSING")
        self.assertEqual(o.admission_status("1.1.1.1", "something", ""), "ORACLE_MAINTENANCE_SSH_KEY_MISSING")
        self.assertEqual(o.admission_status("invalid-hostname", "something", "something"),
                         "ORACLE_MAINTENANCE_HOST_NOT_IP")
        self.assertEqual(o.admission_status("127.0.0.1", "something", "something"),
                         "ORACLE_MAINTENANCE_HOST_NOT_GLOBAL_IPV4")

    def test_incorrect_ssh_known_host_or_key_rejected(self):
        self.assertEqual(o.admission_status("1.1.1.1", "untrusted", "untrusted"),
                         "ORACLE_MAINTENANCE_HOST_KEY_FORMAT_INVALID")
        known="1.1.1.1 ssh-ed25519 "+"A"*43
        self.assertEqual(o.admission_status("1.1.1.1", known, "wrong"),
                         "ORACLE_MAINTENANCE_KEY_FORMAT_INVALID")

    def test_no_secret_values_are_returned(self):
        with tempfile.TemporaryDirectory() as d:
            with patch.object(o,"service",return_value="active"):
                r=o.snapshot(Path(d))
            self.assertNotIn("apiKey",r)
            self.assertNotIn("host",r)
            self.assertNotIn("token",r)

if __name__=="__main__":
    unittest.main()
