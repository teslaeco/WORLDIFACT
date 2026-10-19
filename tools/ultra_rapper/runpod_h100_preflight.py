"""Run on an *authorized* Runpod worker to verify the owner Rapper input and disk.
No provider calls, no GPU allocation, no secrets shown. A preflight is not a
permission slip for new paid inference; authorization is independently scoped.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import shutil
import sys
import zipfile
from pathlib import Path

EXPECTED = {
    "hero_front.png": "fa2f5636855bd4b2a8c16cb22e61ecafe4f7daa0f3e15ec9df206cc8fd9ed7d5",
    "multiview_design_sheet.png": "984e78667d9d5dbebed4765a75e42e3ff81327f53f1053f81a43685ae97b45ff",
    "front_view_uncalibrated.png": "60d3fb2a3fc8d59c47e49c7b8d5328ce27bf8ad0506da31583d719536a23d648",
    "three_quarter_view_uncalibrated.png": "9f9db64b54197ed932cc7226c2c91b89f50b89d9ff3948c8750e2610f97d2ec2",
    "side_view_uncalibrated.png": "19b00f482e4f55a1d0c2d2256c7563b9c516ccb2b73529a8339af5c25562446b",
    "back_view_uncalibrated.png": "f7cb422049962543e364c484b96cf1815bb3c49856cf857c6af6f22c3b582200",
}
INNER_ZIP = "WORLDIFACT_ULTRA_Rapper_References_20261019.zip"
PREFIX = "WORLDIFACT_ULTRA_Rapper/"
MIN_FREE_GIB = 180


def verify_source(archive: str | Path):
    """Verify exact user source, no other robot image can replace it."""
    archive = Path(archive)
    if not archive.is_file():
        raise ValueError("OWNER_SOURCE_ARCHIVE_MISSING")
    with zipfile.ZipFile(archive) as z:
        files = z.namelist()
        need = {PREFIX + name for name in EXPECTED}
        if len(files) != len(set(files)) or not need.issubset(set(files)):
            raise ValueError("OWNER_IMAGES_MISSING_OR_REPEATED")
        for name, digest in EXPECTED.items():
            info = z.getinfo(PREFIX + name)
            if info.file_size > 16 * 1024**2 or info.flag_bits & 1:
                raise ValueError("OWNER_IMAGE_INVALID_OR_ENCRYPTED")
            with z.open(info) as stream:
                sha = hashlib.sha256()
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    sha.update(chunk)
            if sha.hexdigest() != digest:
                raise ValueError("OWNER_IMAGE_SHA_MISMATCH")
    return True


def require_persistent_storage(capability: str):
    if capability not in ("VERIFIED_OWNER_R2", "VERIFIED_OWNER_RUNPOD_NETWORK_VOLUME"):
        raise ValueError("NO_VERIFIED_DURABLE_STORAGE")
    return capability


def examine(archive: str | Path, working_dir: str | Path, *, persistence: str):
    verify_source(archive)
    require_persistent_storage(persistence)
    free = shutil.disk_usage(working_dir).free
    if free < MIN_FREE_GIB * 1024**3:
        raise ValueError("RUNPOD_SCRATCH_INSUFFICIENT")
    try:
        import torch
    except ImportError:
        raise ValueError("CUDA_RUNTIME_NOT_INSTALLED") from None
    if not torch.cuda.is_available():
        raise ValueError("NATIVE_CUDA_WORKER_REQUIRED")
    gpu = torch.cuda.get_device_properties(0)
    is_h100 = gpu.major >= 9 and gpu.total_memory >= 75 * 1024**3
    if not is_h100:
        raise ValueError("REAL_SM90_H100_NOT_VERIFIED")
    return {"status": "INPUT_AND_H100_PREFLIGHT_PASSED",
            "originalReferenceHashesValidated": len(EXPECTED),
            "gpu": gpu.name, "sm": [gpu.major, gpu.minor],
            "scratchFreeGiB": round(free / 1024**3, 2),
            "durableStore": persistence, "paidInferenceStarted": False,
            "automaticRetryAuthorized": False,
            "commercialEngineLicenseApproved": False}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("owner_private_zip")
    ap.add_argument("--scratch", default="/workspace")
    ap.add_argument("--persistent-scope", required=True,
                    choices=["VERIFIED_OWNER_R2", "VERIFIED_OWNER_RUNPOD_NETWORK_VOLUME"])
    args = ap.parse_args()
    try:
        print(json.dumps(examine(args.owner_private_zip, args.scratch,
                                 persistence=args.persistent_scope), sort_keys=True))
    except Exception as exc:
        # Error reasons contain fixed code words, never owner file contents or tokens.
        reason = str(exc) if isinstance(exc, ValueError) else "PREFLIGHT_UNEXPECTED_FAILURE"
        print(json.dumps({"status": "BLOCKED", "reason": reason,
                          "paidInferenceStarted": False}, sort_keys=True))
        sys.exit(2)
