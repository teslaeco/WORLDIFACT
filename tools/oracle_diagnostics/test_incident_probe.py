"""Real SQLite fixtures only; no OCI, SSH, provider or production runtime."""
import hashlib
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import incident_probe as probe
import cloud_shell_incident_probe as transport

PRIVATE = "PRIVATE_CUSTOMER_PROMPT_PHOTO_DETAIL_AND_CREDENTIAL_CANARY"
FIXTURES = Path(__file__).parent / "fixtures" / "incident_20261019"


def identifier(number):
    return "%08x-aaaa-4aaa-8aaa-aaaaaaaaaaaa" % number


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "state").mkdir()
        for table in ("jobs", "admissions"):
            with sqlite3.connect(self.path(table)) as db:
                db.executescript((FIXTURES / (table + "_schema.sql")).read_text())
        (self.root / "server.py").write_text("# Inert fixture, never imported\n" + PRIVATE)
        (self.root / ".worldifact-durable-admission-runtime.json").write_text(
            json.dumps({"revision": probe.ADMISSION_REVISION, "ignored": PRIVATE}))

    def path(self, table):
        return self.root / "state" / (table + ".sqlite")

    def job(self, number, state="failed", created=None, updated=None, db=None):
        created = probe.FROM + number if created is None else created
        updated = created if updated is None else updated
        values = (identifier(number), PRIVATE, state, PRIVATE, created, updated)
        if db is not None:
            db.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?)", values)
        else:
            with sqlite3.connect(self.path("jobs")) as connection:
                connection.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?)", values)

    def admission(self, number, phase="queued", preparations=1, created=None, updated=None):
        created = probe.FROM + number if created is None else created
        updated = created if updated is None else updated
        with sqlite3.connect(self.path("admissions")) as db:
            db.execute("INSERT INTO admissions VALUES (?,?,?,?,?,?,?,?,?)",
                       (identifier(number), PRIVATE, PRIVATE, PRIVATE, PRIVATE.encode(),
                        phase, preparations, created, updated))

    def snapshot(self, job_id=None):
        return probe.snapshot(self.root, job_id, service_reader=lambda _: "active")

    def files(self):
        return {str(p.relative_to(self.root)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.root.rglob("*") if p.is_file()}

    def test_both_actual_schemas_metadata_and_unchanged_database_bytes(self):
        self.job(1)
        self.admission(1)
        self.admission(2, phase="authorized")
        before = self.files()
        report = self.snapshot()
        self.assertEqual(self.files(), before)
        self.assertEqual(report["jobs"]["quickCheck"], "PASS")
        self.assertEqual(report["admissions"]["quickCheck"], "PASS")
        self.assertEqual([r["id"] for r in report["jobs"]["records"]], [identifier(1)])
        self.assertEqual([r["id"] for r in report["admissions"]["records"]],
                         [identifier(2), identifier(1)])
        self.assertEqual(report["admissions"]["records"][0]["phase"], "authorized")
        self.assertEqual(report["runtimeReceipt"], "DURABLE_RECEIPT_PRESENT")
        self.assertNotIn(PRIVATE, json.dumps(report))
        for private_key in ('"owner"', '"fingerprint"', '"payload_sha256"', '"prompt"', '"detail"', '"payload"'):
            self.assertNotIn(private_key, json.dumps(report))
        self.assertFalse(report["absenceProvesNoProviderSpend"])
        transport.check_response(json.dumps(report))

    def test_window_is_half_open_and_includes_older_jobs_updated_during_incident(self):
        self.job(1, created=probe.FROM, updated=probe.FROM)
        self.job(2, created=probe.FROM - 5, updated=probe.FROM + 6)
        self.job(3, created=probe.TO, updated=probe.TO)
        self.job(4, created=probe.FROM - 2, updated=probe.FROM - 1)
        records = probe.read_database(self.root, "jobs")["records"]
        self.assertEqual([r["id"] for r in records], [identifier(2), identifier(1)])

    def test_latest_records_are_bounded_and_truncation_is_reported(self):
        for number in range(1, probe.ROW_LIMIT + 5):
            self.job(number)
        result = probe.read_database(self.root, "jobs")
        self.assertTrue(result["truncated"])
        self.assertEqual(len(result["records"]), probe.ROW_LIMIT)
        self.assertEqual(result["records"][0]["id"], identifier(probe.ROW_LIMIT + 4))
        self.assertEqual(result["records"][-1]["id"], identifier(5))

    def test_exact_original_uuid_can_find_older_record_and_disambiguates_absence(self):
        self.job(1, created=probe.FROM - 86400, updated=probe.FROM - 100)
        self.job(2)
        self.admission(2)
        report = self.snapshot(identifier(1))
        self.assertEqual(report["selection"], "EXACT_JOB")
        self.assertEqual(report["jobs"]["requestedJob"], "FOUND")
        self.assertEqual(report["jobs"]["records"][0]["id"], identifier(1))
        self.assertEqual(report["admissions"]["requestedJob"], "NOT_FOUND")
        self.assertNotIn(identifier(2), json.dumps(report))
        self.assertFalse(report["absenceProvesNoProviderSpend"])
        transport.check_response(json.dumps(report), identifier(1))
        with self.assertRaisesRegex(probe.Refused, "^UNEXPECTED_VM_RESPONSE$"):
            transport.check_response(json.dumps(report), identifier(2))

    def test_missing_database_is_not_created_and_is_not_reported_as_job_absence(self):
        self.path("admissions").unlink()
        before = self.files()
        report = self.snapshot(identifier(1))
        self.assertEqual(report["admissions"]["status"], "MISSING")
        self.assertEqual(report["admissions"]["requestedJob"], "UNCONFIRMED")
        self.assertFalse(self.path("admissions").exists())
        self.assertEqual(self.files(), before)

    def test_unknown_schema_and_view_are_refused_without_guessing_columns(self):
        self.path("jobs").unlink()
        with sqlite3.connect(self.path("jobs")) as db:
            db.execute("CREATE TABLE jobs (id TEXT PRIMARY KEY,state TEXT,created REAL)")
        result = probe.read_database(self.root, "jobs")
        self.assertEqual(result["reason"], "SCHEMA_MISMATCH")
        self.assertEqual(result["records"], [])
        self.path("jobs").unlink()
        with sqlite3.connect(self.path("jobs")) as db:
            db.execute("CREATE TABLE hidden (secret TEXT)")
            db.execute("INSERT INTO hidden VALUES (?)", (PRIVATE,))
            db.execute("CREATE VIEW jobs AS SELECT secret AS id FROM hidden")
        result = probe.read_database(self.root, "jobs")
        self.assertEqual(result["status"], "REFUSED")
        self.assertEqual(result["reason"], "SCHEMA_MISMATCH")
        self.assertNotIn(PRIVATE, json.dumps(result))

    def test_private_columns_and_writes_are_denied_by_actual_sqlite_authorizer(self):
        self.job(1)
        self.admission(1)
        before = self.files()
        for table, columns in (("jobs", ("prompt", "detail")),
                               ("admissions", ("owner", "fingerprint", "payload_sha256", "payload"))):
            db = probe.readonly_connection(self.path(table))
            try:
                for column in columns:
                    with self.assertRaises(sqlite3.DatabaseError):
                        db.execute("SELECT " + column + " FROM " + table).fetchall()
                with self.assertRaises(sqlite3.DatabaseError):
                    db.execute("DELETE FROM " + table)
                with self.assertRaises(sqlite3.DatabaseError):
                    db.execute("PRAGMA journal_mode=WAL")
                with self.assertRaises(sqlite3.DatabaseError):
                    db.execute("ATTACH DATABASE ':memory:' AS outside")
            finally:
                db.close()
        self.assertEqual(self.files(), before)

    def test_committed_wal_rows_visible_uncommitted_rows_hidden_no_checkpoint(self):
        db = sqlite3.connect(self.path("jobs"))
        self.addCleanup(db.close)
        self.assertEqual(db.execute("PRAGMA journal_mode=WAL").fetchone()[0], "wal")
        db.execute("PRAGMA wal_autocheckpoint=0")
        self.job(1, db=db)
        db.commit()
        self.job(2, db=db)  # A concurrent writer has not committed this row.
        protected = [self.path("jobs"), Path(str(self.path("jobs")) + "-wal")]
        before = {str(p): p.read_bytes() for p in protected}
        names_before = {p.name for p in (self.root / "state").iterdir()}
        result = probe.read_database(self.root, "jobs")
        self.assertEqual(result["status"], "COMPLETE", result)
        self.assertEqual([r["id"] for r in result["records"]], [identifier(1)])
        self.assertEqual({str(p): p.read_bytes() for p in protected}, before)
        self.assertEqual({p.name for p in (self.root / "state").iterdir()}, names_before)
        db.commit()
        result = probe.read_database(self.root, "jobs")
        self.assertEqual([r["id"] for r in result["records"]], [identifier(2), identifier(1)])

    def test_wal_without_existing_companions_is_refused_without_creating_files(self):
        db = sqlite3.connect(self.path("jobs"))
        db.execute("PRAGMA journal_mode=WAL")
        self.job(1, db=db)
        db.commit()
        db.close()  # Last connection checkpoints and removes WAL companions.
        before = self.files()
        result = probe.read_database(self.root, "jobs")
        self.assertEqual(result["reason"], "WAL_COMPANIONS_UNAVAILABLE")
        self.assertEqual(self.files(), before)

    def test_symlinked_database_parent_and_companions_are_not_followed(self):
        target = self.path("jobs")
        target.unlink()
        target.symlink_to(self.root / "server.py")
        result = probe.read_database(self.root, "jobs")
        self.assertEqual(result["reason"], "UNSAFE_PATH")
        target.unlink()
        with sqlite3.connect(target) as db:
            db.executescript((FIXTURES / "jobs_schema.sql").read_text())
        companion = Path(str(target) + "-journal")
        companion.symlink_to(self.root / "server.py")
        self.assertEqual(probe.read_database(self.root, "jobs")["reason"], "UNSAFE_PATH")
        companion.unlink()
        (self.root / "state").rename(self.root / "real-state")
        (self.root / "state").symlink_to(self.root / "real-state", target_is_directory=True)
        self.assertEqual(probe.read_database(self.root, "jobs")["reason"], "UNSAFE_PATH")

    def test_invalid_metadata_is_bounded_and_never_printed_raw(self):
        self.job(1, state=PRIVATE * 10000)
        self.job(2, created=PRIVATE, updated=probe.FROM + 2)
        with sqlite3.connect(self.path("jobs")) as db:
            db.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?)",
                       (PRIVATE * 10000, PRIVATE, "failed", PRIVATE, probe.FROM, probe.FROM))
        result = probe.read_database(self.root, "jobs")
        self.assertEqual(result["status"], "REVIEW")
        self.assertEqual(result["invalidRecords"], 2)
        self.assertEqual(result["records"][0]["state"], "UNKNOWN")
        self.assertNotIn(PRIVATE, json.dumps(result))
        self.assertLess(len(json.dumps(result)), 1000)

    def test_corrupt_database_fails_closed_without_repair(self):
        self.path("jobs").write_bytes(b"not a SQLite database " + PRIVATE.encode())
        before = self.files()
        result = probe.read_database(self.root, "jobs")
        self.assertEqual(result["status"], "UNAVAILABLE")
        self.assertEqual(result["records"], [])
        self.assertEqual(self.files(), before)
        self.assertNotIn(PRIVATE, json.dumps(result))

    def test_large_query_is_interrupted_at_budget(self):
        with sqlite3.connect(self.path("jobs")) as db:
            for number in range(1, 2001):
                self.job(number, db=db)
        ticks = iter([0, 1000])
        result = probe.read_database(self.root, "jobs", clock=lambda: next(ticks, 1000))
        self.assertEqual(result["status"], "UNAVAILABLE")
        self.assertEqual(result["records"], [])

    def test_uuid_rejected_before_database_or_transport_access(self):
        for value in ("../../config.json", "a' OR 1=1 --", identifier(1) + ";id", "x", 123):
            with self.subTest(value=value), patch.object(probe, "database_path") as opening:
                with self.assertRaises(probe.Refused):
                    probe.read_database(self.root, "jobs", value)
                opening.assert_not_called()
            with patch.object(transport, "call") as remote:
                with self.assertRaises(probe.Refused):
                    transport.main(value)
                remote.assert_not_called()

    def test_missing_runtime_receipt_and_different_source_do_not_claim_installation(self):
        (self.root / ".worldifact-durable-admission-runtime.json").unlink()
        report = self.snapshot()
        self.assertEqual(report["runtimeReceipt"], "MISSING")
        self.assertEqual(report["sourceIdentity"], "OTHER_VERSION_PRESERVE")

    def test_transport_refuses_unexpected_fields_and_unsanitized_metadata_values(self):
        self.job(1)
        self.admission(1)
        report = self.snapshot()
        changes = [
            (("sourceHash",), PRIVATE), (("worker",), PRIVATE), (("checkedAt",), PRIVATE),
            (("databaseWrites",), False), (("freeGiB",), float("nan")),
            (("jobs", "reason"), PRIVATE), (("jobs", "records", 0, "id"), None),
            (("jobs", "records", 0, "state"), PRIVATE),
            (("jobs", "records", 0, "detail"), PRIVATE),
            (("jobs", "records", 0, "createdAt"), PRIVATE),
            (("admissions", "records", 0, "phase"), PRIVATE),
            (("admissions", "records", 0, "preparations"), True),
        ]
        for keys, unexpected in changes:
            with self.subTest(keys=keys):
                changed = json.loads(json.dumps(report))
                parent = changed
                for key in keys[:-1]:
                    parent = parent[key]
                parent[keys[-1]] = unexpected
                with self.assertRaisesRegex(probe.Refused, "^UNEXPECTED_VM_RESPONSE$"):
                    transport.check_response(json.dumps(changed))

    def test_owner_transport_preserves_original_lane_and_does_not_update_host_trust(self):
        report = self.snapshot()
        with patch.object(transport, "payload", return_value=b"inert reviewed fixture") as payload, \
                patch.object(transport.Path, "is_file", return_value=True), \
                patch.object(transport.Path, "is_symlink", return_value=False), \
                patch.object(transport, "one", side_effect=["ocid1.instance.fixture", "8.8.8.8"]) as one, \
                patch.object(transport, "call", return_value=json.dumps(report).encode()) as remote, \
                patch("sys.stdout", new_callable=io.StringIO) as output:
            transport.main()
        payload.assert_called_once_with(None)
        self.assertEqual(one.call_count, 2)
        self.assertEqual(one.call_args_list[0].args[0][0:3], ["search", "resource", "structured-search"])
        self.assertIn("displayName = 'froge-blender'", one.call_args_list[0].args[0][4])
        self.assertEqual(one.call_args_list[0].args[1]["OCI_CLI_AUTH"], "instance_obo_user")
        self.assertEqual(one.call_args_list[0].args[1]["OCI_CLI_PROFILE"], "eu-amsterdam-1")
        args = remote.call_args.args[0]
        self.assertEqual(args[0:4], ["ssh", "-F", "/dev/null", "-T"])
        self.assertIn("StrictHostKeyChecking=yes", args)
        self.assertIn("UpdateHostKeys=no", args)
        self.assertIn("BatchMode=yes", args)
        self.assertIn("IdentitiesOnly=yes", args)
        self.assertEqual(args[-2:], ["opc@8.8.8.8", "python3 -B -"])
        self.assertTrue(output.getvalue().endswith("WORLDIFACT_ORACLE_INCIDENT_AUDIT_DONE_NO_WRITES\n"))
        self.assertNotIn(PRIVATE, output.getvalue())


class TransportTests(unittest.TestCase):
    def test_service_read_has_no_restart_and_redacts_unexpected_stdout(self):
        calls = []
        def runner(args, **kwargs):
            calls.append((args, kwargs))
            return SimpleNamespace(stdout=PRIVATE, returncode=1)
        self.assertEqual(probe.service_state("froge-worker.service", runner), "UNKNOWN")
        self.assertEqual(calls[0][0], ["systemctl", "--user", "is-active", "froge-worker.service"])
        self.assertEqual(calls[0][1]["timeout"], 9)

    def test_oci_requires_one_resource_and_never_includes_raw_error_output(self):
        env = {"OCI_CLI_AUTH": "instance_obo_user"}
        with patch.object(transport, "call", return_value=b'["first","second"]'):
            with self.assertRaisesRegex(probe.Refused, "^EXPECTED_ONE_ORACLE_RESOURCE$"):
                transport.one(["search"], env)
        with patch.object(transport.subprocess, "run", return_value=SimpleNamespace(
                returncode=1, stdout=PRIVATE.encode(), stderr=PRIVATE.encode())):
            with self.assertRaisesRegex(probe.Refused, "^READONLY_CHECK_FAILED$"):
                transport.call(["oci", "--region", transport.REGION, "search"])

    def test_remote_program_has_fixed_root_and_only_validated_uuid_interpolation(self):
        raw = transport.payload(identifier(1))
        compile(raw, "remote-incident-probe", "exec")
        self.assertIn(b'ROOT = Path("/home/opc/froge-connector")', raw)
        self.assertIn(("snapshot(ROOT, " + repr(identifier(1)) + ")").encode(), raw)
        self.assertNotIn(b"from incident_probe import", raw)


if __name__ == "__main__":
    unittest.main()
