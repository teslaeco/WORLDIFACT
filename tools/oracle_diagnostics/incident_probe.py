"""Bounded metadata read for the 2026-10-19 Oracle incident.

This module has no executable entry point and never imports installed code.
The companion owner Cloud Shell runner supplies only a validated optional UUID.
"""
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import subprocess
import time

ROOT = Path("/home/opc/froge-connector")
REVISION = "worldifact-oracle-incident-readonly-20261019-v1"
REVIEWED_SERVER = "c3e6b1e2894515ceabb4ec6570b8e68a5398664743212a36ba16a77be8200150"
ADMISSION_REVISION = "oracle-durable-admission-v1"
FROM = dt.datetime(2026, 10, 19, 3, tzinfo=dt.timezone.utc).timestamp()
TO = dt.datetime(2026, 10, 19, 4, tzinfo=dt.timezone.utc).timestamp()
ROW_LIMIT = 25
DB_SECONDS = 9
UUID = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
STATES = frozenset(("queued", "generating", "retrying", "building",
                    "succeeded", "failed", "cancelled"))
PHASES = frozenset(("staged", "authorized", "queued", "uncertain", "blocked"))
SERVICE_STATES = frozenset(("active", "inactive", "failed", "activating", "deactivating"))
# Exact schemas from the pinned original server and durable_inbox.py.
# Each tuple is (name, declared type, NOT NULL, primary-key position).
SCHEMAS = {
    "jobs": (
        ("id", "TEXT", 0, 1), ("prompt", "TEXT", 1, 0),
        ("state", "TEXT", 1, 0), ("detail", "TEXT", 1, 0),
        ("created", "REAL", 1, 0), ("updated", "REAL", 1, 0)),
    "admissions": (
        ("id", "TEXT", 0, 1), ("owner", "TEXT", 1, 0),
        ("fingerprint", "TEXT", 1, 0), ("payload_sha256", "TEXT", 1, 0),
        ("payload", "BLOB", 1, 0), ("phase", "TEXT", 1, 0),
        ("preparations", "INTEGER", 1, 0), ("created", "REAL", 1, 0),
        ("updated", "REAL", 1, 0)),
}
READ_COLUMNS = {
    "jobs": frozenset(("id", "state", "created", "updated")),
    "admissions": frozenset(("id", "phase", "preparations", "created", "updated")),
    "sqlite_master": frozenset(("name", "type")),
}


class Refused(ValueError):
    pass


def validate_job_id(job_id):
    if job_id is not None and (not isinstance(job_id, str) or not UUID.fullmatch(job_id)):
        raise Refused("INVALID_JOB_ID")
    return job_id


def safe_path(path):
    path = Path(path).absolute()
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise Refused("UNSAFE_PATH")
    return path


def regular(path, maximum):
    path = safe_path(path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= maximum:
            raise Refused("UNEXPECTED_FILE")
        raw = stream.read(maximum + 1)
        if len(raw) != info.st_size:
            raise Refused("CONCURRENT_FILE_CHANGE")
        return raw


def database_path(root, table):
    path = safe_path(Path(root) / "state" / (table + ".sqlite"))
    info = path.stat()
    if not stat.S_ISREG(info.st_mode):
        raise Refused("UNSAFE_DATABASE")
    for suffix in ("-wal", "-shm", "-journal"):
        companion = Path(str(path) + suffix)
        if os.path.lexists(companion):
            safe_path(companion)
            if not stat.S_ISREG(companion.stat().st_mode):
                raise Refused("UNSAFE_DATABASE_COMPANION")
    # Header bytes 18/19 are SQLite file-format read/write versions (2 = WAL).
    # Do not use immutable=1: it can hide committed transactions in a live WAL.
    # Refuse an incomplete WAL set instead of allowing SQLite to create it.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        header = stream.read(100)
    if len(header) >= 20 and header[:16] == b"SQLite format 3\x00" and 2 in header[18:20]:
        if not all(Path(str(path) + suffix).is_file() for suffix in ("-wal", "-shm")):
            raise Refused("WAL_COMPANIONS_UNAVAILABLE")
    return path, (info.st_dev, info.st_ino)


def sql_authorizer(action, first, second, database, source):
    if action == sqlite3.SQLITE_READ:
        return sqlite3.SQLITE_OK if first in READ_COLUMNS and second in READ_COLUMNS[first] else sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION:
        return sqlite3.SQLITE_OK if second in ("substr", "typeof") else sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_TRANSACTION:
        return sqlite3.SQLITE_OK if first in ("BEGIN", "ROLLBACK") else sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_PRAGMA:
        allowed = (first == "quick_check" and second == "1") or (
            first == "table_info" and second in SCHEMAS)
        return sqlite3.SQLITE_OK if allowed else sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_DENY


def readonly_connection(path):
    connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=3)
    try:
        connection.execute("PRAGMA query_only=ON")
        connection.execute("PRAGMA trusted_schema=OFF")
        connection.execute("PRAGMA temp_store=MEMORY")
        connection.set_authorizer(sql_authorizer)
        return connection
    except BaseException:
        connection.close()
        raise


def iso_timestamp(value):
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value < 253402300799:
        raise Refused("INVALID_RECORD_METADATA")
    return dt.datetime.fromtimestamp(value, dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def record(table, row):
    job_id, state, created, updated, preparations = row
    validate_job_id(job_id)
    if job_id is None:
        raise Refused("INVALID_RECORD_METADATA")
    allowed = STATES if table == "jobs" else PHASES
    result = {
        "id": job_id,
        "state" if table == "jobs" else "phase": state if state in allowed else "UNKNOWN",
        "createdAt": iso_timestamp(created),
        "updatedAt": iso_timestamp(updated),
    }
    if table == "admissions":
        if type(preparations) is not int or not 0 <= preparations <= 3:
            raise Refused("INVALID_RECORD_METADATA")
        result["preparations"] = preparations
    return result


def read_database(root, table, job_id=None, clock=time.monotonic):
    validate_job_id(job_id)
    if table not in SCHEMAS:
        raise Refused("INVALID_DATABASE_SELECTION")
    result = {"status": "UNAVAILABLE", "schema": "UNKNOWN", "quickCheck": "UNKNOWN",
              "records": [], "truncated": False, "invalidRecords": 0,
              "requestedJob": "NOT_REQUESTED" if job_id is None else "UNCONFIRMED"}
    connection = None
    try:
        path, identity = database_path(root, table)
        connection = readonly_connection(path)
        deadline = clock() + DB_SECONDS
        connection.set_progress_handler(lambda: int(clock() >= deadline), 1000)
        connection.execute("BEGIN")
        kind = connection.execute("SELECT type FROM sqlite_master WHERE name=?", (table,)).fetchone()
        # Refuse views and unknown schema; never infer a column or execute a view.
        columns = connection.execute('PRAGMA table_info("' + table + '")').fetchmany(33)
        actual = tuple((c[1], c[2].upper(), c[3], c[5]) for c in columns)
        if kind != ("table",) or actual != SCHEMAS[table]:
            result.update(status="REFUSED", schema="MISMATCH", reason="SCHEMA_MISMATCH")
            return result
        result["schema"] = "MATCH"
        checked = connection.execute("PRAGMA quick_check(1)").fetchone()
        result["quickCheck"] = "PASS" if checked == ("ok",) else "FAIL"
        if result["quickCheck"] != "PASS":
            result.update(status="REFUSED", reason="SQLITE_INTEGRITY_NOT_OK")
            return result
        state = "state" if table == "jobs" else "phase"
        preparations = "CASE WHEN typeof(preparations)='integer' THEN preparations ELSE NULL END" if table == "admissions" else "NULL"
        # Bound projected strings even if unexpected live metadata is malformed.
        projection = (
            "substr(id,1,37),substr(" + state + ",1,32),"
            "CASE WHEN typeof(created) IN ('integer','real') THEN created ELSE NULL END,"
            "CASE WHEN typeof(updated) IN ('integer','real') THEN updated ELSE NULL END," + preparations)
        if job_id is None:
            where = "((created>=? AND created<?) OR (updated>=? AND updated<?))"
            bindings = (FROM, TO, FROM, TO, ROW_LIMIT + 1)
        else:
            where = "id=?"
            bindings = (job_id, 2)
        query = ("SELECT " + projection + " FROM " + table + " WHERE " + where
                 + " ORDER BY updated DESC,created DESC,id ASC LIMIT ?")
        rows = connection.execute(query, bindings).fetchall()
        result["truncated"] = len(rows) > ROW_LIMIT
        for row in rows[:ROW_LIMIT]:
            try:
                result["records"].append(record(table, row))
            except (Refused, TypeError, ValueError, OverflowError):
                result["invalidRecords"] += 1
        if job_id is not None:
            result["requestedJob"] = "FOUND" if result["records"] else "INVALID_METADATA" if rows else "NOT_FOUND"
        current = path.stat()
        if (current.st_dev, current.st_ino) != identity:
            raise Refused("DATABASE_REPLACED_DURING_READ")
        if connection.total_changes != 0:
            raise Refused("UNEXPECTED_DATABASE_CHANGE")
        result["status"] = "REVIEW" if result["invalidRecords"] or any(
            r.get("state", r.get("phase")) == "UNKNOWN" for r in result["records"]) else "COMPLETE"
    except FileNotFoundError:
        result.update(status="MISSING", reason="DATABASE_NOT_FOUND", records=[])
        if job_id is not None:
            result["requestedJob"] = "UNCONFIRMED"
    except Refused as error:
        result.update(status="REFUSED", reason=str(error), records=[])
        if job_id is not None:
            result["requestedJob"] = "UNCONFIRMED"
    except (OSError, sqlite3.Error, ValueError, TypeError):
        result.update(status="UNAVAILABLE", reason="BOUNDED_DATABASE_READ_FAILED", records=[])
        if job_id is not None:
            result["requestedJob"] = "UNCONFIRMED"
    finally:
        if connection is not None:
            connection.close()
    return result


def service_state(unit, runner=subprocess.run):
    try:
        response = runner(["systemctl", "--user", "is-active", unit],
                          capture_output=True, text=True, timeout=9)
        value = response.stdout.strip()
        return value if value in SERVICE_STATES else "UNKNOWN"
    except (OSError, subprocess.TimeoutExpired, AttributeError):
        return "UNKNOWN"


def snapshot(root=ROOT, job_id=None, service_reader=service_state):
    validate_job_id(job_id)
    root = safe_path(root)
    report = {
        "revision": REVISION, "mode": "READ_ONLY", "checkedAt": iso_timestamp(time.time()),
        "selection": "INCIDENT_WINDOW" if job_id is None else "EXACT_JOB",
        "window": {"from": iso_timestamp(FROM), "toExclusive": iso_timestamp(TO),
                   "match": "created OR updated", "rowLimitPerDatabase": ROW_LIMIT},
        "databaseWrites": 0, "paidProviderCalls": 0, "gpuCalls": 0, "serviceRestarts": 0,
        "sourceHash": "UNKNOWN", "sourceIdentity": "UNKNOWN", "runtimeReceipt": "UNKNOWN",
        "worker": service_reader("froge-worker.service"), "tunnel": service_reader("froge-tunnel.service"),
        "freeGiB": None,
        "databaseSnapshots": "SEPARATE_READ_TRANSACTIONS",
        "absenceProvesNoProviderSpend": False,
    }
    try:
        source_hash = hashlib.sha256(regular(root / "server.py", 4 * 1024 * 1024)).hexdigest()
        report.update(sourceHash=source_hash, sourceIdentity="REVIEWED_DURABLE"
                      if source_hash == REVIEWED_SERVER else "OTHER_VERSION_PRESERVE")
    except (OSError, Refused):
        pass
    try:
        marker = json.loads(regular(root / ".worldifact-durable-admission-runtime.json", 16384))
        report["runtimeReceipt"] = "DURABLE_RECEIPT_PRESENT" if isinstance(marker, dict) and marker.get(
            "revision") == ADMISSION_REVISION else "DIFFERENT_RECEIPT"
    except FileNotFoundError:
        report["runtimeReceipt"] = "MISSING"
    except (OSError, Refused, ValueError):
        report["runtimeReceipt"] = "UNREADABLE"
    try:
        report["freeGiB"] = round(shutil.disk_usage(root).free / 1073741824, 2)
    except OSError:
        pass
    report["jobs"] = read_database(root, "jobs", job_id)
    report["admissions"] = read_database(root, "admissions", job_id)
    return report
