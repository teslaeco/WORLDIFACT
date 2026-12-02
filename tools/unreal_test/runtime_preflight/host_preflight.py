"""Read-only Linux host checks. Never starts an engine, pod, or paid service."""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import struct
import subprocess
import sys

GIB = 1024 ** 3


def optional_text(path):
    try:
        return Path(path).read_text().strip()
    except (OSError, UnicodeError):
        return None


def finite_positive(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ValueError("Expected a finite positive number")
    return number


def memory_snapshot(meminfo, cgroup_max=None, cgroup_current=None):
    values = {key: int(amount) * 1024 for key, amount in
              re.findall(r"^(MemTotal|MemAvailable):\s+(\d+)\s+kB", meminfo or "", re.M)}
    limit = int(cgroup_max) if cgroup_max and cgroup_max.isdigit() else None
    current = int(cgroup_current) if cgroup_current and cgroup_current.isdigit() else None
    total = values.get("MemTotal")
    available = values.get("MemAvailable")
    if limit is not None:
        total = min(total, limit) if total is not None else limit
        if current is not None:
            remaining = max(0, limit - current)
            available = min(available, remaining) if available is not None else remaining
        else:
            available = None  # The host's available RAM is not the container's remaining RAM.
    return {"host_total_bytes": values.get("MemTotal"),
            "host_available_bytes": values.get("MemAvailable"),
            "cgroup_limit_bytes": limit, "cgroup_current_bytes": current,
            "effective_total_bytes": total, "effective_available_bytes": available}


def cgroup_files():
    # Resolve the current process's unified cgroup; root is the common container mount.
    locations = [Path("/sys/fs/cgroup")]
    for line in (optional_text("/proc/self/cgroup") or "").splitlines():
        if line.startswith("0::"):
            relative = line[3:].lstrip("/")
            if ".." not in Path(relative).parts:
                locations.insert(0, Path("/sys/fs/cgroup") / relative)
    for root in locations:
        if (root / "memory.max").is_file():
            pairs = []
            while root == Path("/sys/fs/cgroup") or Path("/sys/fs/cgroup") in root.parents:
                pairs.append((optional_text(root / "memory.max"), optional_text(root / "memory.current")))
                if root == Path("/sys/fs/cgroup"):
                    break
                root = root.parent
            return pairs, "cgroup-v2-visible-ancestors"
    legacy = Path("/sys/fs/cgroup/memory")
    limit = optional_text(legacy / "memory.limit_in_bytes")
    if limit is not None:
        return [(limit, optional_text(legacy / "memory.usage_in_bytes"))], "cgroup-v1-root-only"
    return [], "not_detected"


def effective_memory(meminfo, pairs, source):
    combined = memory_snapshot(meminfo)
    combined.pop("cgroup_limit_bytes")
    combined.pop("cgroup_current_bytes")
    limits = [memory_snapshot(meminfo, limit, current) for limit, current in pairs
              if limit is not None and limit.isdigit()]
    for key in ("effective_total_bytes", "effective_available_bytes"):
        values = [combined[key], *(item[key] for item in limits)]
        combined[key] = None if any(value is None for value in values) else min(values)
    combined["cgroup_source"] = source
    combined["visible_cgroup_limits"] = [{"limit_bytes": item["cgroup_limit_bytes"],
                                           "current_bytes": item["cgroup_current_bytes"]} for item in limits]
    return combined


def probe(command):
    executable = shutil.which(command[0])
    if executable is None:
        return {"status": "not_installed"}, ""
    try:
        result = subprocess.run([executable, *command[1:]], capture_output=True,
                                text=True, timeout=20, check=False)
        return {"status": "passed" if result.returncode == 0 else "failed",
                "exit_code": result.returncode}, result.stdout
    except subprocess.TimeoutExpired:
        return {"status": "timeout"}, ""
    except (OSError, UnicodeError):
        return {"status": "failed_to_execute"}, ""


def parse_nvidia(output):
    devices = []
    for row in csv.reader(io.StringIO(output)):
        if len(row) != 4:
            continue
        try:
            total, free = float(row[1]), float(row[2])
            if not all(math.isfinite(x) and x >= 0 for x in (total, free)) or free > total:
                continue
        except ValueError:
            continue
        devices.append({"name": row[0].strip(), "vram_total_mib": total,
                        "vram_free_mib": free, "driver_version": row[3].strip()})
    return devices


def parse_vulkan(output):
    return {"device_types": re.findall(r"deviceType\s*=\s*(\w+)", output),
            "device_names": re.findall(r"deviceName\s*=\s*([^\r\n]+)", output)}


def inspect_engine(root):
    result = {"root_provided": root is not None, "version": None,
              "native_x86_64_editor": False, "editor_executable": False}
    if root is None:
        return result
    root = Path(root)
    try:
        version = json.loads((root / "Engine/Build/Build.version").read_text())
        parts = [version[k] for k in ("MajorVersion", "MinorVersion", "PatchVersion")]
        if all(type(p) is int and p >= 0 for p in parts):
            result["version"] = ".".join(map(str, parts))
    except (OSError, ValueError, KeyError, TypeError):
        pass
    binary = root / "Engine/Binaries/Linux/UnrealEditor"
    try:
        with binary.open("rb") as handle:
            header = handle.read(20)
        result["native_x86_64_editor"] = (len(header) == 20 and header[:6] == b"\x7fELF\x02\x01"
                                          and struct.unpack_from("<H", header, 18)[0] == 62)
        result["editor_executable"] = binary.is_file() and os.access(binary, os.X_OK)
    except OSError:
        pass
    return result


def evaluate(snapshot, min_ram_gib=32, required_free_gib=None, target_version="5.8.4"):
    min_ram_gib = finite_positive(min_ram_gib)
    if required_free_gib is not None:
        required_free_gib = finite_positive(required_free_gib)
    blockers, reviews = [], []
    if snapshot["system"] != "Linux" or snapshot["architecture"] not in ("x86_64", "AMD64"):
        blockers.append("native_linux_x86_64_host_required")
    engine = snapshot["engine"]
    if engine["version"] != target_version:
        blockers.append("target_engine_version_not_found")
    if not engine["native_x86_64_editor"] or not engine["editor_executable"]:
        blockers.append("native_editor_binary_not_found")
    memory = snapshot["memory"]
    if memory["effective_total_bytes"] is None or memory["effective_total_bytes"] < min_ram_gib * GIB:
        blockers.append("effective_ram_below_task_threshold_or_unknown")
    if memory["effective_available_bytes"] is None or memory["effective_available_bytes"] < min_ram_gib * GIB:
        reviews.append("available_ram_below_task_threshold_or_unknown")
    if memory.get("cgroup_source") == "cgroup-v1-root-only":
        reviews.append("legacy_cgroup_nested_limits_not_verified")
    if memory.get("cgroup_source") == "not_detected":
        reviews.append("container_memory_limits_not_detected")
    types = snapshot["vulkan"].get("device_types", [])
    hardware_types = {"PHYSICAL_DEVICE_TYPE_DISCRETE_GPU", "PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU"}
    if snapshot["vulkan"]["status"] != "passed" or not hardware_types.intersection(types):
        blockers.append("hardware_vulkan_device_not_confirmed")
    # nvidia-smi alone never certifies Vulkan or an editor renderer.
    if required_free_gib is None:
        reviews.append("disk_budget_not_supplied")
    elif snapshot["disk_free_bytes"] < required_free_gib * GIB:
        blockers.append("insufficient_free_disk_for_requested_budget")
    return {"status": "blocked" if blockers else "manual_review" if reviews else "host_checks_passed",
            "blockers": blockers, "review_items": reviews,
            "policy": {"min_ram_gib": min_ram_gib, "required_free_gib": required_free_gib,
                       "target_engine_version": target_version,
                       "thresholds_are_task_policy_not_a_guarantee": True},
            "engine_started": False, "render_verified": False,
            "nanite_lumen_or_raytracing_verified": False, "budget_enforced": False}


def collect(engine_root=None, disk_path="."):
    pairs, cgroup = cgroup_files()
    nv, nvout = probe(["nvidia-smi", "--query-gpu=name,memory.total,memory.free,driver_version", "--format=csv,noheader,nounits"])
    vk, vkout = probe(["vulkaninfo", "--summary"])
    return {"system": platform.system(), "architecture": platform.machine(),
            "cpu_count": os.cpu_count(), "cpu_affinity_count": len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
            "memory": effective_memory(optional_text("/proc/meminfo"), pairs, cgroup),
            "disk_free_bytes": shutil.disk_usage(disk_path).free,
            "engine": inspect_engine(engine_root),
            "nvidia": {**nv, "devices": parse_nvidia(nvout)},
            "vulkan": {**vk, **parse_vulkan(vkout)}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine-root")
    parser.add_argument("--disk-path", default=".")
    parser.add_argument("--min-ram-gib", type=finite_positive, default=32)
    parser.add_argument("--required-free-gib", type=finite_positive)
    parser.add_argument("--report", required=True, help="New JSON path; existing reports are refused")
    args = parser.parse_args(argv)
    with Path(args.report).open("x") as output:
        snapshot = collect(args.engine_root, args.disk_path)
        report = {"schema_version": 1, "kind": "read_only_host_preflight", "snapshot": snapshot,
                  "assessment": evaluate(snapshot, args.min_ram_gib, args.required_free_gib)}
        json.dump(report, output, indent=2, allow_nan=False)
        output.write("\n")
    print(json.dumps(report["assessment"]))
    return 0 if report["assessment"]["status"] == "host_checks_passed" else 2


if __name__ == "__main__":
    sys.exit(main())
