"""Catalog boundary checks; synthetic fixtures do not establish visual quality."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "unreal_test"))
import test_evidence
from prepare_gallery import read_manifest


class GalleryTests(unittest.TestCase):
    def setUp(self):
        test_evidence.EvidenceTests.setUp(self)
        views = [{"view": x["view"] if "_" not in x["view"] else "diagonal-" + x["view"].replace("_", "-"),
                  "image": x["path"], "camera_direction": x["camera_direction"], "source_sha256": x["source_sha256"]} for x in self.data["captures"]]
        self.entry = {"id": "textile-loom", "glb": "fixture.glb", "blend": "fixture.blend",
                      "objects": 1, "evaluated_triangles": 1, "views": views}
        self.manifest = {"materials_note": "Synthetic test fixture", "coordinate_frame": "z_up_front_negative_y", "assets": [self.entry]}
        self.path = self.root / "gallery-input.json"

    def read(self):
        self.path.write_text(json.dumps(self.manifest))
        return read_manifest(self.path)

    def test_optional_asset_has_measured_geometry_and_render_hashes(self):
        result = self.read()[0]
        self.assertEqual(result["triangles"], 1)
        self.assertEqual(len(result["views"]), 10)
        self.assertEqual(result["views"][0]["source_dimensions"], [2, 1])
        self.assertEqual(result["views"][0]["source_png_sha256"], self.data["captures"][0]["sha256"])
        self.assertFalse(result["unreal_verified"])

    def test_ten_duplicate_camera_labels_do_not_count_as_ten_views(self):
        self.entry["views"] = [self.entry["views"][0]] * 10
        with self.assertRaisesRegex(ValueError, "duplicate camera"):
            self.read()

    def test_external_asset_source_is_rejected(self):
        self.entry["glb"] = "../another.glb"
        with self.assertRaisesRegex(ValueError, "escapes"):
            self.read()

    def test_stale_geometry_receipt_is_rejected(self):
        self.entry["evaluated_triangles"] = 2
        with self.assertRaisesRegex(ValueError, "triangle count differs"):
            self.read()


if __name__ == "__main__":
    unittest.main()
