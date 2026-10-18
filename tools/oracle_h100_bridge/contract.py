"""WORLDIFACT Oracle -> on-demand H100 *contract*, not an active dispatcher.

This module validates metadata for ONE owner-reviewed job. It never opens a
network connection, reads credentials, mutates points, or starts GPUs. Only a
future audited server-side controller may apply these rules to durable records.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Mapping

SHA = re.compile(r"[a-f0-9]{64}")
UUID4 = re.compile(r"[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}")
ROLES = ("orthographic", "cinematic", "turnaround")
CANONICAL = "ef78fd74dc8a0974afe280bf89194afbe21694a040363e08596296ee008e9dbe"
EXPECTED = {
    "orthographic": CANONICAL,
    "cinematic": "657011c6c2a330c88b6155a953c4b901981faed6c0f2f241885cc6739ac33c58",
    "turnaround": "6f207ba5cbd3d18c851a102a55864b34489b5809ee6a05a875885c937a180436",
}
V1_SCOPE = "881f163cc40c9edb9d9c690696e65e1cfec57b2f501d6f42df598e4a1f7fc3e6"
V1_ID = "cd97df75-f4ad-4488-9a9d-551cd48691e5"
REQUIRED_GAME = frozenset({
    "raw/decoder.npz", "raw/engine.json", "raw/original.glb", "raw/texture-evidence.json",
    "outputs/game.glb", "outputs/source.blend", "outputs/qa.initial.json",
    "outputs/qa.json", "outputs/print-qa.json", "outputs/scene-report.json",
    *(f"outputs/{kind}_{view}.png" for kind in ("pbr", "clay")
      for view in ("front", "three_quarter", "side", "back")),
})
REQUIRED_MAKE = frozenset("outputs/make." + x for x in ("glb", "stl", "3mf", "blend"))
STATES = (
    "DRAFT", "SOURCE_DURABLE", "ADMITTED", "PROVIDER_SUBMITTED",
    "GAME_DURABLE", "GPU_RELEASED", "FULL_BYTES_VERIFIED",
    "VISUAL_REVIEW_REQUIRED", "GAME_ACCEPTED", "FAILED_RECOVERABLE",
)
NEXT = {
    "DRAFT": {"SOURCE_DURABLE", "FAILED_RECOVERABLE"},
    "SOURCE_DURABLE": {"ADMITTED", "FAILED_RECOVERABLE"},
    "ADMITTED": {"PROVIDER_SUBMITTED", "FAILED_RECOVERABLE"},
    "PROVIDER_SUBMITTED": {"GAME_DURABLE", "FAILED_RECOVERABLE"},
    "GAME_DURABLE": {"GPU_RELEASED", "FAILED_RECOVERABLE"},
    "GPU_RELEASED": {"FULL_BYTES_VERIFIED", "FAILED_RECOVERABLE"},
    "FULL_BYTES_VERIFIED": {"VISUAL_REVIEW_REQUIRED", "FAILED_RECOVERABLE"},
    "VISUAL_REVIEW_REQUIRED": {"GAME_ACCEPTED", "FAILED_RECOVERABLE"},
    "GAME_ACCEPTED": set(),
    "FAILED_RECOVERABLE": set(),
}


class ContractRejected(ValueError):
    pass


def require(test: bool, code: str) -> None:
    if not test:
        raise ContractRejected(code)


def exact_fields(record: Any, expected: set[str], code: str) -> Mapping[str, Any]:
    require(type(record) is dict and set(record) == expected, code)
    return record


def validate_job(value: Any) -> dict:
    """A single immutable identity, exactly one canonical source and two guides.

    No database, provider or R2 claim is established by this validation alone.
    The actual image/engine/source proofs must be separately read and verified.
    """
    v = exact_fields(value,
        {"schemaVersion", "revision", "jobId", "scope", "oracleReceiptSha256",
         "references", "mode", "paidDispatchAuthorized", "automaticRetryAllowed"},
        "JOB_FIELDS_INVALID")
    require(v["schemaVersion"] == 1 and v["revision"] == "worldifact-oracle-h100-bridge-v1",
            "BRIDGE_REVISION_CHANGED")
    require(type(v["jobId"]) is str and UUID4.fullmatch(v["jobId"]) and v["jobId"] != V1_ID,
            "JOB_ID_INVALID_OR_REUSED")
    require(type(v["scope"]) is str and SHA.fullmatch(v["scope"]) and v["scope"] != V1_SCOPE,
            "SCOPE_INVALID_OR_REUSED")
    require(type(v["oracleReceiptSha256"]) is str and SHA.fullmatch(v["oracleReceiptSha256"]),
            "ORACLE_DURABLE_RECEIPT_MISSING")
    refs = exact_fields(v["references"], set(ROLES), "REFERENCE_ROLES_INVALID")
    for role in ROLES:
        require(type(refs[role]) is str and refs[role] == EXPECTED[role],
                "REFERENCE_SOURCE_IDENTITY_CHANGED")
    require(v["mode"] == "TRUE_MULTIVIEW_4", "SINGLE_FRONT_VIEW_UNSUPPORTED")
    require(v["paidDispatchAuthorized"] is False and v["automaticRetryAllowed"] is False,
            "PAID_ACTIVATION_MUST_BE_SEPARATE")
    return {
        "revision": v["revision"],
        "jobId": v["jobId"],
        "scope": v["scope"],
        "oracleReceiptSha256": v["oracleReceiptSha256"],
        "references": dict(refs),
        "mode": v["mode"],
        "paidDispatchAuthorized": False,
        "automaticRetryAllowed": False,
    }


def validate_checkpoint(value: Any, job: dict, *, stage: str) -> dict:
    """Metadata checkpoint binding; never substitute for an independent R2 read."""
    c = exact_fields(value, {"jobId", "scope", "stage", "sha256", "verifiedBy"},
                     "CHECKPOINT_FIELDS_INVALID")
    require(c["jobId"] == job["jobId"] and c["scope"] == job["scope"]
            and c["stage"] == stage and type(c["sha256"]) is str
            and SHA.fullmatch(c["sha256"]) and c["verifiedBy"] == "TRUSTED_SERVER",
            "CHECKPOINT_IDENTITY_OR_ORIGIN_INVALID")
    return dict(c)


def validate_assets(files: Any, job: dict, *, make: bool = False) -> dict:
    """Reject partial/foreign assets; sizes/hashes still need independent R2 GET."""
    expected = REQUIRED_GAME | (REQUIRED_MAKE if make else set())
    require(type(files) is list and len(files) == len(expected), "INCOMPLETE_ASSET_LIST")
    verified = {}
    prefix = f"jobs/{job['scope']}/{job['jobId']}/"
    for value in files:
        a = exact_fields(value, {"key", "bytes", "sha256"}, "ASSET_FIELDS_INVALID")
        key = a["key"]
        require(type(key) is str and key.startswith(prefix), "CROSS_JOB_ARTIFACT")
        relative = key[len(prefix):]
        require(relative in expected and relative not in verified, "UNKNOWN_OR_DUPLICATE_ARTIFACT")
        maximum = 1024**3 if relative == "raw/decoder.npz" else 256*1024**2
        if relative.endswith(".json"):
            maximum = 262144
        require(type(a["bytes"]) is int and 0 < a["bytes"] <= maximum
                and type(a["sha256"]) is str and SHA.fullmatch(a["sha256"]),
                "UNVERIFIED_ASSET_METADATA")
        verified[relative] = {"key": key, "bytes": a["bytes"], "sha256": a["sha256"]}
    require(set(verified) == expected, "MISSING_REQUIRED_ARTIFACT")
    return verified


def next_state(job: dict, current: str, target: str, *, evidence: Any = None) -> str:
    """Fail-closed state machine. This function does not contact a provider."""
    require(current in STATES and target in NEXT[current], "INVALID_STATE_TRANSITION")
    if target in ("SOURCE_DURABLE", "ADMITTED", "PROVIDER_SUBMITTED",
                  "GAME_DURABLE", "GPU_RELEASED", "FULL_BYTES_VERIFIED",
                  "VISUAL_REVIEW_REQUIRED", "GAME_ACCEPTED"):
        validate_checkpoint(evidence, job, stage=target)
    if target == "GAME_ACCEPTED":
        require(evidence.get("verifiedBy") == "TRUSTED_SERVER",
                "VISUAL_ACCEPTANCE_NOT_ATTESTED")
    return target


def safe_status(job: dict, current: str) -> dict:
    """No owner/private URLs, auth, customer ledger or model text in response."""
    require(current in STATES, "INVALID_STATE")
    return {"revision": job["revision"], "status": current,
            "gameAvailable": current == "GAME_ACCEPTED",
            "makeAvailable": False, "supplierAccepted": False,
            "newPaidRequestAllowed": False}
