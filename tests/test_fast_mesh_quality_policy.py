"""FAST draft triangle-count regression; no model calls, GPU or secrets."""
from __future__ import annotations
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tools" / "fast_preview" / "fast_preview.py"
SPEC = importlib.util.spec_from_file_location("worldifact_fast_policy_quality", SOURCE)
fast = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fast)


class FastMeshQualityTests(unittest.TestCase):
    def test_fast_prompt_does_not_force_100k_or_2k_texture(self):
        prompt = fast.task("A detailed watch case", "Keep all small details")
        self.assertNotIn("at most 100000", prompt)
        self.assertNotIn("maps up to 2048", prompt)
        self.assertIn("actual mesh triangles", prompt)
        self.assertIn("never decimate", prompt)

    def test_large_valid_mesh_can_be_retained(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "generation-profile.json").write_text(
                json.dumps({"profile": fast.PROFILE}), encoding="utf-8"
            )
            def real_candidate(path, execution):
                self.assertEqual(Path(path), folder)
                self.assertEqual(execution, "one-owner-job")
                return {
                    "result": {"triangles": 1_400_000},
                    "identity": (42 * 1024 * 1024, "a" * 64),
                    "info": {"revision": 1},
                    "path": folder / "model.glb",
                }
            module = types.ModuleType("blender_mcp")
            module.current_candidate = real_candidate
            original = sys.modules.get("blender_mcp")
            try:
                sys.modules["blender_mcp"] = module
                result = fast.checked_candidate(folder, "one-owner-job")
                self.assertIsNotNone(result)
                self.assertEqual(result["result"]["triangles"], 1_400_000)
            finally:
                if original is None:
                    sys.modules.pop("blender_mcp", None)
                else:
                    sys.modules["blender_mcp"] = original

    def test_hard_transport_bound_still_protects_memory(self):
        self.assertGreaterEqual(fast.MAX_BYTES, 64 * 1024 * 1024)
        self.assertLessEqual(fast.MAX_BYTES, 256 * 1024 * 1024)

    def test_no_independent_material_parts_ceiling(self):
        scene = {"subject_type": "prop", "parts": [{}] * 90,
                 "materials": [{}] * 25}
        fast.fast_scene_guard(scene)

    def test_portrait_is_not_silently_sent_to_text_only_draft(self):
        with self.assertRaisesRegex(ValueError, "portraits"):
            fast.fast_scene_guard({"subject_type": "portrait"})

    def test_renderer_patch_has_no_300k_or_2k_resizing_rule(self):
        source = (ROOT / "tools" / "fast_preview" / "apply.py").read_text(encoding="utf-8")
        self.assertNotIn("triangles <= 300000", source)
        self.assertNotIn("len(objects) > 128", source)
        self.assertNotIn("image.scale(max(1,round(width*factor))", source)
        self.assertIn("if heads or triangles < 1:", source)

if __name__ == "__main__":
    unittest.main()
