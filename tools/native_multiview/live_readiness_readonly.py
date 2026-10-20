"""WORLDIFACT native H100 readiness: authenticated GET/HEAD only; zero paid calls.

Never log secrets, customer identities, signed URLs or private source bytes.
This is a strict BEFORE-SPEND gate, not an endpoint provisioning/dispatch tool.
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import os
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "runpod_worker"))
from tools.runpod_owner_v3.execute import Provider, CONTROL, rows
from storage import S3Store

SOURCE_SHA = "80571d593471f06e52635f544b280c2a63e9c490213c2473050fa89742e15e42"
MASK_SHA = "c3c9817bff7785d3153cfc337e6c4187ab13790c03443b5ae7445d80a75a3187"
SOURCE_BYTES = 5_190_569
MASK_BYTES = 24_389
PREFIX = "owner-sources/rapper-multiview/" + SOURCE_SHA + "/"
SOURCE_KEY = PREFIX + "WORLDIFACT_RAPPER_4VIEWS_PRIVATE_READY_20261020.zip"
MASK_KEY = PREFIX + "WORLDIFACT_RAPPER_FOUR_MASKS_DRAFT_20261020.zip"
HEX64 = re.compile(r"[a-f0-9]{64}")
IMAGE = re.compile(r"ghcr\.io/teslaeco/worldifact-native-mv@sha256:[a-f0-9]{64}")


class ReadinessError(ValueError):
    pass


def require(value, code):
    if not value:
        raise ReadinessError(code)


def read_exact(store, key: str, size: int, expected_sha256: str):
    """Read only one immutable owner path. Reject partial bytes, mismatched hashes."""
    try:
        obj = store.client.get_object(Bucket=store.bucket, Key=key)
    except Exception as error:
        response = getattr(error, "response", {})
        if (isinstance(response, dict)
                and response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 404):
            return None
        raise ReadinessError("PRIVATE_R2_SOURCE_GET_UNKNOWN") from None
    handle = obj["Body"]
    try:
        require(obj.get("ContentLength") == size, "PRIVATE_R2_SOURCE_SIZE_CHANGED")
        digest = hashlib.sha256()
        chunks = []
        total = 0
        while True:
            data = handle.read(1024 * 1024)
            if not data:
                break
            total += len(data)
            require(total <= size, "PRIVATE_R2_SOURCE_TOO_LARGE")
            digest.update(data)
            chunks.append(data)
        require(total == size and digest.hexdigest() == expected_sha256,
                "PRIVATE_R2_SOURCE_SHA_CHANGED")
        return b"".join(chunks)
    finally:
        handle.close()


def classify_input(source: bytes | None, masks: bytes | None):
    if source is None:
        return {"source": "MISSING_PRIVATE_SOURCE", "mask": "NOT_CHECKED", "reviewed": False}
    try:
        with zipfile.ZipFile(io.BytesIO(source)) as z:
            names = set(z.namelist())
            require({"front.png", "three_quarter.png", "right.png", "back.png",
                     "manifest.json"} <= names, "FOUR_VIEW_SOURCE_INVALID")
            require(z.testzip() is None, "FOUR_VIEW_CRC_INVALID")
            manifest = json.loads(z.read("manifest.json"))
            require(manifest.get("project") == "WORLDIFACT"
                    and manifest.get("variant") == "RAPPER_MULTI_VIEW"
                    and len(manifest.get("views", [])) == 4,
                    "FOUR_VIEW_MANIFEST_INVALID")
    except (ValueError, KeyError, OSError, zipfile.BadZipFile):
        raise ReadinessError("FOUR_VIEW_ARCHIVE_INVALID") from None
    if masks is None:
        return {"source": "HASH_VERIFIED_FOUR_VIEW", "mask": "MISSING_PRIVATE_MASK", "reviewed": False}
    try:
        with zipfile.ZipFile(io.BytesIO(masks)) as z:
            require(z.testzip() is None, "MASK_CRC_INVALID")
            manifest = json.loads(z.read("manifest.json"))
            views = ("front", "three_quarter", "right", "back")
            entries = manifest.get("masks")
            require(manifest.get("sourceSha256") == SOURCE_SHA
                    and isinstance(entries, list) and len(entries) == len(views)
                    and all(isinstance(entry, dict) for entry in entries)
                    and {entry.get("view") for entry in entries} == set(views)
                    and all(view + "_mask.png" in z.namelist() for view in views),
                    "MASK_MANIFEST_OR_SOURCE_MISMATCH")
            return {"source": "HASH_VERIFIED_FOUR_VIEW", "mask": "HASH_VERIFIED_DRAFT",
                    "reviewed": manifest.get("reviewedForeground") is True}
    except (ValueError, KeyError, OSError, zipfile.BadZipFile):
        raise ReadinessError("MASK_ARCHIVE_INVALID") from None


def gpu_readiness(provider):
    endpoints = rows(provider.request(CONTROL, "GET", "/v2/serverless"), "endpoints")
    pods = rows(provider.request(CONTROL, "GET", "/v2/pods"), "pods")
    require(not pods, "EXISTING_PODS_REQUIRE_REVIEW")
    require(all(ep.get("workers", {}).get("min") == 0 for ep in endpoints),
            "ALWAYS_ON_GPU_WORKERS_REQUIRE_REVIEW")
    catalogue = provider.request(CONTROL, "GET",
        "/v2/catalog/gpus?include=AVAILABILITY&product=SERVERLESS&count=1")
    require(isinstance(catalogue, dict)
            and isinstance(catalogue.get("gpus"), list)
            and len(catalogue["gpus"]) <= 300, "H100_CATALOGUE_UNKNOWN")
    choices = []
    for item in catalogue["gpus"]:
        if not isinstance(item, dict):
            continue
        price = item.get("price", {}).get("serverless") if isinstance(item.get("price"), dict) else None
        if (item.get("pool") == "ADA_80_PRO" and item.get("memory") == 80
                and re.search("H100", str(item.get("name", "")), re.I)
                and item.get("availability") in ("HIGH", "MEDIUM", "LOW")
                and type(price) in (int, float) and math.isfinite(price) and 0 < price <= 6):
            choices.append(price)
    if not choices:
        return {"h100": "NOT_AVAILABLE_OR_UNPRICED", "resourceCount": len(endpoints)}
    hourly = round(min(choices), 4)
    return {"h100": "PRICED", "rateUsdPerHour": hourly,
            "modeled40MinUsd": round(hourly * (1800+600+5)/3600, 4),
            "resourceCount": len(endpoints)}


def examine(store, provider, env):
    require(env.get("GITHUB_REPOSITORY") == "teslaeco/WORLDIFACT"
            and env.get("GITHUB_REF") == "refs/heads/main"
            and env.get("GITHUB_RUN_ATTEMPT") == "1",
            "TRUSTED_MAIN_FIRST_ATTEMPT_ONLY")
    gpu = gpu_readiness(provider)
    source = read_exact(store, SOURCE_KEY, SOURCE_BYTES, SOURCE_SHA)
    masks = read_exact(store, MASK_KEY, MASK_BYTES, MASK_SHA) if source else None
    files = classify_input(source, masks)
    image = env.get("NATIVE_H100_APPROVED_IMAGE", "")
    checkpoint = env.get("NATIVE_H100_CHECKPOINT_SHA256", "")
    bundle_ok = bool(IMAGE.fullmatch(image) and HEX64.fullmatch(checkpoint)
                     and env.get("NATIVE_H100_LICENSES_APPROVED") == "true")
    reasons = []
    if gpu["h100"] != "PRICED" or gpu.get("modeled40MinUsd", 100) > 6:
        reasons.append("H100_NOT_QUALIFIED_OR_OVER_6USD")
    if files["source"] != "HASH_VERIFIED_FOUR_VIEW":
        reasons.append("PRIVATE_R2_FOUR_VIEW_MISSING")
    if not files["reviewed"]:
        reasons.append("FOREGROUND_MASKS_UNAPPROVED")
    if not bundle_ok:
        reasons.append("IMMUTABLE_APACHE_GPU_BUNDLE_UNVERIFIED")
    return {"status": "READY_FOR_OWNER_BOUND_EXECUTION" if not reasons else "NO_GO",
            "reasons": reasons, "gpu": gpu, "input": files,
            "licensedImageConfigured": bundle_ok,
            "gpuCreation": 0, "providerPost": 0, "r2Writes": 0,
            "newModelGenerated": False, "totalBilledUsd": 0}


def main():
    try:
        result = examine(S3Store.from_env(),
                         Provider(os.environ.get("RUNPOD_API_KEY", "")), os.environ)
    except (ReadinessError, Exception):
        result = {"status": "UNKNOWN_OR_BLOCKED", "reasons": ["READINESS_PROBE_FAILED"],
                  "gpuCreation": 0, "providerPost": 0, "r2Writes": 0,
                  "newModelGenerated": False, "totalBilledUsd": 0}
    print(json.dumps(result, sort_keys=True))
    Path("native-h100-readiness.json").write_text(
        json.dumps(result, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
