"""Read existing Oracle incident metadata through the ORIGINAL owner SSH lane.

Run only in the existing eu-amsterdam-1 Oracle Cloud Shell with its original
SSH key and host trust. No new credential, grant, tunnel or maintenance command.
"""
import argparse
import datetime as dt
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys

from incident_probe import (FROM, TO, REVISION, ROW_LIMIT, PHASES, STATES,
                            SERVICE_STATES, UUID, Refused, iso_timestamp,
                            validate_job_id)

REGION = "eu-amsterdam-1"
OUTPUT_LIMIT = 32768


def require(value, code):
    if not value:
        raise Refused(code)


def call(args, env=None, payload=None, timeout=75):
    try:
        result = subprocess.run(args, input=payload, capture_output=True, env=env, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        raise Refused("READONLY_CHECK_UNCONFIRMED") from None
    require(result.returncode == 0 and 0 < len(result.stdout) <= OUTPUT_LIMIT, "READONLY_CHECK_FAILED")
    return result.stdout


def one(args, env):
    value = json.loads(call(["oci", "--region", REGION] + args, env=env).decode())
    require(type(value) is list and len(value) == 1 and type(value[0]) is str, "EXPECTED_ONE_ORACLE_RESOURCE")
    return value[0]


def payload(job_id):
    validate_job_id(job_id)
    source = Path(__file__).with_name("incident_probe.py")
    require(source.is_file() and not source.is_symlink(), "LOCAL_REVIEWED_PROBE_MISSING")
    raw = source.read_bytes()
    require(0 < len(raw) <= 32768, "LOCAL_PROBE_SIZE_REFUSED")
    compile(raw, "incident_probe.py", "exec")
    # UUID is validated above; only this validated literal enters the fixed program.
    invocation = "\nprint(json.dumps(snapshot(ROOT, " + repr(job_id) + "),sort_keys=True))\n"
    return raw + invocation.encode()


def valid_timestamp(value):
    if type(value) is not str or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z", value):
        return False
    try:
        return iso_timestamp(dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()) == value
    except (ValueError, OverflowError, OSError):
        return False


def check_response(raw, job_id=None):
    validate_job_id(job_id)
    require(type(raw) in (bytes, str) and 0 < len(raw) <= OUTPUT_LIMIT, "UNEXPECTED_VM_RESPONSE")
    value = json.loads(raw)
    require(isinstance(value, dict) and value.get("revision") == REVISION
            and value.get("mode") == "READ_ONLY"
            and all(type(value.get(key)) is int and value[key] == 0 for key in (
                "gpuCalls", "paidProviderCalls", "databaseWrites", "serviceRestarts")),
            "UNEXPECTED_VM_RESPONSE")
    require(set(value) == {
        "revision", "mode", "checkedAt", "selection", "window", "databaseWrites",
        "paidProviderCalls", "gpuCalls", "serviceRestarts", "sourceHash", "sourceIdentity",
        "runtimeReceipt", "worker", "tunnel", "freeGiB", "databaseSnapshots",
        "absenceProvesNoProviderSpend", "jobs", "admissions"}, "UNEXPECTED_VM_RESPONSE")
    require(valid_timestamp(value["checkedAt"])
            and value["selection"] == ("INCIDENT_WINDOW" if job_id is None else "EXACT_JOB")
            and value["window"] == {
                "from": iso_timestamp(FROM), "toExclusive": iso_timestamp(TO),
                "match": "created OR updated", "rowLimitPerDatabase": ROW_LIMIT}
            and value["databaseSnapshots"] == "SEPARATE_READ_TRANSACTIONS"
            and value["absenceProvesNoProviderSpend"] is False,
            "UNEXPECTED_VM_RESPONSE")
    require(type(value["sourceHash"]) is str and (value["sourceHash"] == "UNKNOWN"
            or re.fullmatch(r"[a-f0-9]{64}", value["sourceHash"]))
            and value["sourceIdentity"] in ("UNKNOWN", "REVIEWED_DURABLE", "OTHER_VERSION_PRESERVE")
            and value["runtimeReceipt"] in (
                "UNKNOWN", "DURABLE_RECEIPT_PRESENT", "DIFFERENT_RECEIPT", "MISSING", "UNREADABLE")
            and value["worker"] in tuple(SERVICE_STATES) + ("UNKNOWN",)
            and value["tunnel"] in tuple(SERVICE_STATES) + ("UNKNOWN",)
            and (value["freeGiB"] is None or (type(value["freeGiB"]) in (int, float)
                and math.isfinite(value["freeGiB"]) and value["freeGiB"] >= 0)),
            "UNEXPECTED_VM_RESPONSE")
    reasons = {
        "DATABASE_NOT_FOUND", "UNSAFE_PATH", "UNSAFE_DATABASE", "UNSAFE_DATABASE_COMPANION",
        "WAL_COMPANIONS_UNAVAILABLE", "SCHEMA_MISMATCH", "SQLITE_INTEGRITY_NOT_OK",
        "DATABASE_REPLACED_DURING_READ", "UNEXPECTED_DATABASE_CHANGE", "BOUNDED_DATABASE_READ_FAILED"}
    for table in ("jobs", "admissions"):
        item = value[table]
        expected = {
            "status", "schema", "quickCheck", "records", "truncated",
            "invalidRecords", "requestedJob"}
        require(isinstance(item, dict) and set(item) in (expected, expected | {"reason"}),
                "UNEXPECTED_VM_RESPONSE")
        require(item["status"] in ("UNAVAILABLE", "MISSING", "REFUSED", "REVIEW", "COMPLETE")
                and item["schema"] in ("UNKNOWN", "MATCH", "MISMATCH")
                and item["quickCheck"] in ("UNKNOWN", "PASS", "FAIL")
                and type(item["truncated"]) is bool
                and type(item["invalidRecords"]) is int and 0 <= item["invalidRecords"] <= ROW_LIMIT
                and item["requestedJob"] in (("NOT_REQUESTED",) if job_id is None else (
                    "UNCONFIRMED", "FOUND", "INVALID_METADATA", "NOT_FOUND"))
                and ("reason" not in item or (type(item["reason"]) is str and item["reason"] in reasons)),
                "UNEXPECTED_VM_RESPONSE")
        require(isinstance(item.get("records"), list) and len(item["records"]) <= ROW_LIMIT,
                "UNEXPECTED_VM_RESPONSE")
        require(job_id is None or len(item["records"]) <= 1, "UNEXPECTED_VM_RESPONSE")
        for row in item["records"]:
            expected = {"id", "createdAt", "updatedAt", "state"} if table == "jobs" else {
                "id", "createdAt", "updatedAt", "phase", "preparations"}
            require(isinstance(row, dict) and set(row) == expected, "UNEXPECTED_VM_RESPONSE")
            require(type(row["id"]) is str and UUID.fullmatch(row["id"])
                    and (job_id is None or row["id"] == job_id)
                    and valid_timestamp(row["createdAt"]) and valid_timestamp(row["updatedAt"]),
                    "UNEXPECTED_VM_RESPONSE")
            require(job_id is not None or any(
                iso_timestamp(FROM) <= row[key] < iso_timestamp(TO) for key in ("createdAt", "updatedAt")),
                "UNEXPECTED_VM_RESPONSE")
            if table == "jobs":
                require(row["state"] in tuple(STATES) + ("UNKNOWN",), "UNEXPECTED_VM_RESPONSE")
            else:
                require(row["phase"] in tuple(PHASES) + ("UNKNOWN",)
                        and type(row["preparations"]) is int and 0 <= row["preparations"] <= 3,
                        "UNEXPECTED_VM_RESPONSE")
    return value


def main(job_id=None):
    validate_job_id(job_id)
    remote = payload(job_id)
    key = Path.home() / "ssh-key-2026-09-06.key"
    require(key.is_file() and not key.is_symlink(), "ORIGINAL_SSH_KEY_MISSING")
    require(Path("/etc/oci/config").is_file(), "NOT_ORIGINAL_ORACLE_CLOUD_SHELL")
    env = os.environ.copy()
    env.update(OCI_CLI_CONFIG_FILE="/etc/oci/config", OCI_CLI_AUTH="instance_obo_user", OCI_CLI_PROFILE=REGION)
    instance = one(["search", "resource", "structured-search", "--query-text",
        "query instance resources where displayName = 'froge-blender' && lifeCycleState = 'RUNNING'",
        "--query", "data.items[].identifier", "--output", "json"], env)
    require(re.fullmatch(r"ocid1\.instance\.[A-Za-z0-9._-]+", instance), "VM_ID_CHANGED")
    address = one(["compute", "instance", "list-vnics", "--instance-id", instance, "--all",
                   "--query", 'data[]."public-ip"', "--output", "json"], env)
    require(ipaddress.ip_address(address).is_global, "UNSAFE_VM_ADDRESS")
    ssh = ["ssh", "-F", "/dev/null", "-T", "-i", str(key), "-o", "IdentitiesOnly=yes",
           "-o", "StrictHostKeyChecking=yes", "-o", "UpdateHostKeys=no",
           "-o", "BatchMode=yes", "-o", "ConnectTimeout=20",
           "-o", "ServerAliveInterval=10", "-o", "ServerAliveCountMax=2",
           "opc@" + address, "python3 -B -"]
    summary = check_response(call(ssh, payload=remote, timeout=110), job_id)
    print(json.dumps(summary, sort_keys=True, indent=2))
    print("WORLDIFACT_ORACLE_INCIDENT_AUDIT_DONE_NO_WRITES")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--job", help="Optional original UUID; exact lookup in both databases, including outside the window.")
    args = parser.parse_args()
    try:
        main(args.job)
    except Exception as error:
        code = str(error) if isinstance(error, Refused) else "READONLY_STATUS_UNCONFIRMED"
        if not re.fullmatch("[A-Z0-9_]{1,80}", code):
            code = "READONLY_STATUS_UNCONFIRMED"
        print("STOP: " + code + "; no retry or restart", file=sys.stderr)
        raise SystemExit(1)
