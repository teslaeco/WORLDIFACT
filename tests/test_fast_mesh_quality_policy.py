"""Immutable FAST V1 plus staged quality V2; no Oracle service or model calls."""
from __future__ import annotations
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest

ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("fast_upgrade",ROOT/"tools"/"fast_quality_v2"/"prepare.py")
upgrade=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(upgrade)


class FastQualityV2Tests(unittest.TestCase):
    def test_original_v1_blobs_unchanged(self):
        old=ROOT/"tools"/"fast_preview"
        self.assertEqual(upgrade.git_blob((old/"fast_preview.py").read_bytes()),upgrade.FAST_BLOB)
        self.assertEqual(upgrade.git_blob((old/"apply.py").read_bytes()),upgrade.APPLY_BLOB)

    def test_v2_stages_without_touching_v1(self):
        legacy=(ROOT/"tools"/"fast_preview"/"fast_preview.py").read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/"candidate"
            report=upgrade.stage(dest)
            self.assertEqual(report["installed"],False)
            self.assertEqual(report["triangleTarget"],None)
            self.assertEqual(report["paidGpuCalls"],0)
            self.assertEqual(legacy,(ROOT/"tools"/"fast_preview"/"fast_preview.py").read_bytes())
            src=(dest/"fast_preview.py").read_text()
            renderer=(dest/"apply.py").read_text()
            self.assertNotIn("MAX_TRIANGLES = 300000",src)
            self.assertNotIn("Target at most 100000",src)
            self.assertNotIn("len(scene.get('parts', [])) > 48",src)
            self.assertNotIn("triangles <= 300000",renderer)
            self.assertNotIn("len(objects) > 128",renderer)
            self.assertNotIn("image.scale(max(1,round(width*factor))",renderer)
            self.assertIn("fast-quality-v2",src)
            with self.assertRaises(upgrade.UpgradeRefused):upgrade.stage(dest)

    def test_large_real_candidate_admitted_without_face_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            place=Path(tmp)
            upgrade.stage(place/"stage")
            policy=place/"stage"/"fast_preview.py"
            spec=importlib.util.spec_from_file_location("fast_quality_candidate",policy)
            fast=importlib.util.module_from_spec(spec);spec.loader.exec_module(fast)
            root=place/"job";root.mkdir()
            (root/"generation-profile.json").write_text(json.dumps({"profile":fast.PROFILE}))
            module=types.ModuleType("blender_mcp")
            module.current_candidate=lambda *_:{
                "result":{"triangles":1_400_000},
                "identity":(42*1024*1024,"a"*64),
                "info":{"revision":1},
                "path":root/"model.glb"}
            old=sys.modules.get("blender_mcp")
            try:
                sys.modules["blender_mcp"]=module
                candidate=fast.checked_candidate(root,"owner")
                self.assertEqual(candidate["result"]["triangles"],1_400_000)
                fast.fast_scene_guard({"subject_type":"prop","parts":[{}]*99,"materials":[{}]*25})
                with self.assertRaises(ValueError):
                    fast.fast_scene_guard({"subject_type":"portrait"})
            finally:
                if old is None:sys.modules.pop("blender_mcp",None)
                else:sys.modules["blender_mcp"]=old

    def test_original_immutable_source_refused_when_tampered(self):
        original=(ROOT/"tools"/"fast_preview"/"fast_preview.py").read_text()
        p=(ROOT/"tools"/"fast_preview"/"apply.py").read_text()
        with self.assertRaises(upgrade.UpgradeRefused):
            upgrade.upgrade_source(original.replace("MAX_TRIANGLES = 300000","MAX_TRIANGLES = 1"),p)

    def test_quality_is_not_claimed_print_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            report=upgrade.stage(Path(tmp)/"candidate")
            self.assertEqual(report["referencePhotoMode"],"QUALITY_ONLY")
            self.assertEqual(report["maxTransportBytes"],128*1024*1024)


if __name__=="__main__": unittest.main()
