"""Fail closed on 4-view H100 V2 engine readiness. No provider calls.

A healthy pipeline must supply *real* runtime measurements, not user/client
assertions. This file is an offline safety gate, not an installed engine.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

SHA = re.compile(r"[0-9a-f]{64}")
V2_SOURCE = "4aeae715881d51b3df297a5e54b47aaa318b1ecc54bed986cd9322c08921965e"
CAMERA_VIEWS = ("front", "right_exposed_profile", "left_armored_profile", "back")
MODEL_H100_ID = "worldifact-h100-v2-fourview-20261018"


class Refusal(ValueError):
    pass


@dataclass(frozen=True)
class Claim:
    engine_name: str
    version_sha: str
    weight_sha: str
    asset_license_approved: bool
    dependency_license_approved: bool
    full_input_sha: str
    consumed_view_hashes: dict
    masks_verified: bool
    camera_poses_verified: bool
    runtime_4view_smoke_pass: bool
    geometric_qc_pass: bool
    gpu_idle_before_job: bool
    original_job_id: str
    no_automatic_retry: bool
    user_job_permission: bool


def qualified(data: Claim):
    if not isinstance(data, Claim):
        raise Refusal("ENGINE_EVIDENCE_ABSENT")
    if not data.engine_name or "front-only" in data.engine_name.lower():
        raise Refusal("NO_GENUINE_FOUR_VIEW_ENGINE")
    if (not SHA.fullmatch(data.version_sha or "")
            or not SHA.fullmatch(data.weight_sha or "")):
        raise Refusal("CODE_AND_MODEL_WEIGHTS_NOT_PINNED")
    if not data.asset_license_approved or not data.dependency_license_approved:
        raise Refusal("COMMERCIAL_DEPENDENCY_LICENSE_NOT_APPROVED")
    if data.full_input_sha != V2_SOURCE:
        raise Refusal("WRONG_OWNER_REFERENCE")
    if not isinstance(data.consumed_view_hashes, dict) or set(data.consumed_view_hashes) != set(CAMERA_VIEWS):
        raise Refusal("MISSING_RUNTIME_VIEW_CONSUMPTION")
    if any(not isinstance(s, str) or not SHA.fullmatch(s)
           for s in data.consumed_view_hashes.values()):
        raise Refusal("UNVERIFIED_VIEW_HASH")
    if not data.masks_verified or not data.camera_poses_verified:
        raise Refusal("UNCALIBRATED_MULTIVIEW_SOURCE")
    if not data.runtime_4view_smoke_pass or not data.geometric_qc_pass:
        raise Refusal("FOUR_VIEW_GEOMETRIC_QA_NOT_PROVEN")
    if not data.gpu_idle_before_job or not data.no_automatic_retry:
        raise Refusal("POSSIBLE_IDLE_GPU_OR_REPEAT_CHARGE")
    if (not data.user_job_permission or not isinstance(data.original_job_id, str)
            or not re.fullmatch("[a-f0-9]{8}-[a-f0-9-]{27,36}", data.original_job_id)):
        raise Refusal("SINGLE_PAID_JOB_NOT_AUTHORIZED")
    return "FOUR_VIEW_ENGINE_CANDIDATE_PREQUALIFIED_REQUIRES_PROVIDER_CHECK"


CANDIDATES = {
    "existing_trellis2": {
        "multi_view": False,
        "commercial_dependencies": "UNKNOWN",
        "reason": "CURRENT_PRODUCTION_CODE_FEEDS_SINGLE_IMAGE",
    },
    "trellis2_pr104": {
        "multi_view": "UNMERGED_EXPERIMENTAL",
        "commercial_dependencies": "UNVERIFIED_NVIDIA_NVDIFFRAST",
        "reason": "UNTESTED_MULTIVIEW_GEOMETRY_AND_COMMERCIAL_LICENSE",
    },
    "reli3d": {
        "multi_view": True,
        "commercial_dependencies": "BLOCKED_BY_NVDIFFRAST_UNLESS_SEPARATELY_LICENSED",
        "reason": "ALSO_NEEDS_CAMERA_POSES_AND_RGBA_MASKS",
    },
    "mapanything_apache": {
        "multi_view": True,
        "commercial_dependencies": "SOURCE_AND_WEIGHTS_APACHE_2_0",
        "reason": "GEOMETRY_CAMERA_RECONSTRUCTION_NOT_VERIFIED_AS_HIGH_FIDELITY_CHARACTER",
    },
}


def current_no_go():
    return {
        "status": "BLOCKED_TRUE_4VIEW_H100",
        "sourceR2": "VERIFIED_10552952_SHA256",
        "sourceSha256": V2_SOURCE,
        "commerciallyAcceptedEngine": None,
        "approvedPaidJob": False,
        "modelActuallyGenerated": False,
        "GPUCharge": 0,
        "candidates": CANDIDATES,
    }


if __name__ == "__main__":
    import json
    print(json.dumps(current_no_go(), sort_keys=True))
