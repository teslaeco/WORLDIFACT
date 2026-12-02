import copy
import json
from pathlib import Path
import tempfile
import unittest

import importlib.util

SOURCE = Path(__file__).resolve().parents[2] / "tools/unreal_test/runtime_preflight/host_preflight.py"
spec = importlib.util.spec_from_file_location("worldifact_host_preflight", SOURCE)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


def eligible_snapshot():
    return {"system": "Linux", "architecture": "x86_64",
            "engine": {"version": "5.8.4", "native_x86_64_editor": True, "editor_executable": True},
            "memory": {"effective_total_bytes": 64 * check.GIB, "effective_available_bytes": 50 * check.GIB},
            "disk_free_bytes": 200 * check.GIB,
            "vulkan": {"status": "passed", "device_types": ["PHYSICAL_DEVICE_TYPE_DISCRETE_GPU"]},
            "nvidia": {"status": "passed", "devices": [{"name": "test fixture"}]}}


class HostPolicyTests(unittest.TestCase):
    def test_cpu_fallback_uses_container_not_host_ram(self):
        memory = check.memory_snapshot("MemTotal: 134217728 kB\nMemAvailable: 100663296 kB\n",
                                       str(2 * check.GIB), str(check.GIB))
        self.assertEqual(memory["effective_total_bytes"], 2 * check.GIB)
        self.assertEqual(memory["effective_available_bytes"], check.GIB)
        snapshot = eligible_snapshot(); snapshot["memory"] = memory
        self.assertIn("effective_ram_below_task_threshold_or_unknown", check.evaluate(snapshot)["blockers"])

    def test_unlimited_leaf_does_not_hide_limited_parent(self):
        memory = check.effective_memory("MemTotal: 134217728 kB\nMemAvailable: 100663296 kB\n",
                                        [("max", "0"), (str(2 * check.GIB), str(check.GIB))], "test")
        self.assertEqual(memory["effective_available_bytes"], check.GIB)
        self.assertEqual(memory["effective_total_bytes"], 2 * check.GIB)

    def test_missing_current_does_not_invent_container_free_ram(self):
        memory = check.memory_snapshot("MemTotal: 134217728 kB\nMemAvailable: 100663296 kB\n", str(2 * check.GIB))
        self.assertIsNone(memory["effective_available_bytes"])

    def test_software_vulkan_does_not_pass_with_visible_cuda_card(self):
        snapshot = eligible_snapshot(); snapshot["vulkan"]["device_types"] = ["PHYSICAL_DEVICE_TYPE_CPU"]
        self.assertIn("hardware_vulkan_device_not_confirmed", check.evaluate(snapshot)["blockers"])

    def test_failed_vulkan_command_cannot_pass_from_partial_output(self):
        snapshot = eligible_snapshot(); snapshot["vulkan"]["status"] = "failed"
        self.assertEqual(check.evaluate(snapshot)["status"], "blocked")

    def test_arm_archive_host_is_not_execution_ready(self):
        snapshot = eligible_snapshot(); snapshot["architecture"] = "aarch64"
        self.assertIn("native_linux_x86_64_host_required", check.evaluate(snapshot)["blockers"])

    def test_missing_disk_plan_requires_review(self):
        result = check.evaluate(eligible_snapshot())
        self.assertEqual(result["status"], "manual_review")
        self.assertIn("disk_budget_not_supplied", result["review_items"])

    def test_disk_shortage_blocked(self):
        self.assertIn("insufficient_free_disk_for_requested_budget", check.evaluate(eligible_snapshot(), required_free_gib=201)["blockers"])

    def test_check_pass_does_not_claim_engine_or_renderer(self):
        result = check.evaluate(eligible_snapshot(), required_free_gib=100)
        self.assertEqual(result["status"], "host_checks_passed")
        for key in ("engine_started", "render_verified", "budget_enforced", "nanite_lumen_or_raytracing_verified"):
            self.assertIs(result[key], False)

    def test_nan_and_infinite_limits_rejected(self):
        for number in (float("nan"), float("inf"), 0, -2):
            with self.assertRaises(ValueError):
                check.evaluate(eligible_snapshot(), min_ram_gib=number)

    def test_windows_binary_cannot_qualify_as_native_linux(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "Engine/Build").mkdir(parents=True)
            (root / "Engine/Build/Build.version").write_text(json.dumps({"MajorVersion": 5, "MinorVersion": 8, "PatchVersion": 4}))
            binary = root / "Engine/Binaries/Linux/UnrealEditor"
            binary.parent.mkdir(parents=True); binary.write_bytes(b"MZ" + b"\x00" * 30); binary.chmod(0o755)
            result = check.inspect_engine(root)
            self.assertEqual(result["version"], "5.8.4")
            self.assertFalse(result["native_x86_64_editor"])

    def test_malformed_nvidia_output_not_treated_as_gpu(self):
        self.assertEqual(check.parse_nvidia("GPU,N/A,N/A,570\nGPU,nan,10,570\nGPU,10,20,570"), [])
        self.assertEqual(len(check.parse_nvidia("GPU,24576,24000,570.86")), 1)


if __name__ == "__main__":
    unittest.main()
