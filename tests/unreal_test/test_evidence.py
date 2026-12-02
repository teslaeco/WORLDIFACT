"""Synthetic integrity fixtures only; these tests are not model/render evidence."""
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "unreal_test"))
from evidence import VIEWS, sha256, verify


def png(index):
    def chunk(kind, value):
        return struct.pack(">I", len(value)) + kind + value + struct.pack(">I", zlib.crc32(kind + value))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 1, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(bytes([0, index, 0, 0, (index + 1) % 256, 1, 0]))) + chunk(b"IEND", b"")


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        def artifact(name, content):
            path = self.root / name
            path.write_bytes(content)
            return {"path": name, "bytes": len(content), "sha256": sha256(path)}
        doc = json.dumps({"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
            "nodes": [{"mesh": 0}], "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
            "buffers": [{"byteLength": 36}], "bufferViews": [{"buffer": 0, "byteLength": 36}],
            "accessors": [{"bufferView": 0, "componentType": 5126, "type": "VEC3", "count": 3}]}).encode()
        doc += b" " * (-len(doc) % 4)
        binary = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0)
        body = struct.pack("<II", len(doc), 0x4E4F534A) + doc + struct.pack("<II", len(binary), 0x004E4942) + binary
        glb = artifact("fixture.glb", b"glTF" + struct.pack("<II", 2, len(body) + 12) + body)
        blend = artifact("fixture.blend", b"BLENDER-v400fixture")
        self.data = {"schema": "worldifact-asset-evidence-v1", "status": "generated", "coordinate_frame": "z_up_front_negative_y",
                     "artifacts": {"glb": glb, "blend": blend},
                     "geometry": {"vertices": 3, "triangles": 1, "mesh_objects": 1,
                                  "source_sha256": glb["sha256"], "measurement_tool": "Blender", "decimated": False},
                     "captures": [], "pbr": {}, "visual_review": {"accepted": False}}
        for i, (name, direction) in enumerate(VIEWS.items()):
            self.data["captures"].append(dict(artifact(name + ".png", png(i)), view=name,
                                             camera_direction=list(direction), source_sha256=glb["sha256"]))
        for i, name in enumerate(("base_color", "normal", "roughness", "metallic"), 20):
            self.data["pbr"][name] = dict(artifact(name + ".png", png(i)), dimensions=[2, 1], source_sha256=glb["sha256"])

    def test_unreviewed_evidence_never_claims_unreal_or_publication(self):
        result = verify(self.data, self.root)
        self.assertTrue(result["evidence_valid"])
        self.assertFalse(result["publication_ready"])
        self.assertFalse(result["unreal_verified"])

    def test_missing_bottom_view_is_rejected(self):
        self.data["captures"] = [x for x in self.data["captures"] if x["view"] != "bottom"]
        self.assertFalse(verify(self.data, self.root)["evidence_valid"])

    def test_reused_file_and_wrong_camera_are_rejected(self):
        entry = self.data["captures"][1]
        entry.update({k: self.data["captures"][0][k] for k in ("path", "bytes", "sha256")})
        entry["camera_direction"] = [0, -1, 0]
        result = verify(self.data, self.root)
        self.assertIn("capture file reused for multiple views", result["errors"])
        self.assertIn("wrong capture camera direction", result["errors"])

    def test_modified_bytes_rejected_even_with_same_filename(self):
        (self.root / "front.png").write_bytes(png(255))
        self.assertFalse(verify(self.data, self.root)["evidence_valid"])

    def test_external_path_rejected(self):
        self.data["artifacts"]["blend"]["path"] = "../private.blend"
        self.assertFalse(verify(self.data, self.root)["evidence_valid"])

    def test_false_8k_claim_rejected(self):
        self.data["pbr"]["base_color"]["dimensions"] = [8192, 8192]
        self.assertFalse(verify(self.data, self.root)["evidence_valid"])

    def test_stale_material_and_geometry_hashes_rejected(self):
        self.data["geometry"]["source_sha256"] = "0" * 64
        self.data["pbr"]["normal"]["source_sha256"] = "1" * 64
        self.assertFalse(verify(self.data, self.root)["evidence_valid"])

    def test_no_artificial_triangle_cap(self):
        self.assertTrue(verify(self.data, self.root)["evidence_valid"])
        self.assertIsNone(verify(self.data, self.root)["triangle_ceiling"])

    def test_inflated_triangle_claim_rejected(self):
        self.data["geometry"]["triangles"] = 100_000_000
        self.assertIn("Blender and GLB triangle counts differ", verify(self.data, self.root)["errors"])

    def test_placeholder_rejected(self):
        self.data["status"] = "placeholder"
        self.assertFalse(verify(self.data, self.root)["evidence_valid"])

    def test_visual_check_is_bound_to_source(self):
        self.data["visual_review"] = {"accepted": True, "reviewer": "Fixture reviewer",
            "source_sha256": self.data["artifacts"]["glb"]["sha256"],
            **{name: True for name in ("silhouette", "materials", "uv_alignment", "detail", "all_ten_views")}}
        self.assertTrue(verify(self.data, self.root)["publication_ready"])
        self.data["visual_review"]["source_sha256"] = "0" * 64
        self.assertFalse(verify(self.data, self.root)["publication_ready"])

    def test_truncated_png_header_is_not_image_evidence(self):
        entry = self.data["captures"][0]
        path = self.root / entry["path"]
        path.write_bytes(path.read_bytes()[:24])
        entry.update(bytes=path.stat().st_size, sha256=sha256(path))
        self.assertFalse(verify(self.data, self.root)["evidence_valid"])

    def test_copied_pixels_under_distinct_names_are_rejected(self):
        first, second = self.data["captures"][:2]
        target = self.root / second["path"]
        target.write_bytes((self.root / first["path"]).read_bytes())
        second.update(bytes=target.stat().st_size, sha256=sha256(target))
        self.assertIn("capture pixels reused for multiple views", verify(self.data, self.root)["errors"])

    def mutate_glb(self, mutate):
        path = self.root / "fixture.glb"
        raw = path.read_bytes()
        size = struct.unpack_from("<I", raw, 12)[0]
        doc = json.loads(raw[20:20 + size])
        mutate(doc)
        content = json.dumps(doc).encode()
        content += b" " * (-len(content) % 4)
        body = struct.pack("<II", len(content), 0x4E4F534A) + content + raw[20 + size:]
        path.write_bytes(b"glTF" + struct.pack("<II", 2, len(body) + 12) + body)
        self.data["artifacts"]["glb"].update(bytes=path.stat().st_size, sha256=sha256(path))
        return path

    def test_forged_accessor_count_cannot_inflate_real_geometry(self):
        from evidence import glb_triangles
        path = self.mutate_glb(lambda doc: doc["accessors"][0].update(count=3_000_000))
        with self.assertRaisesRegex(ValueError, "exceeds its buffer view"):
            glb_triangles(path)

    def test_negative_node_index_is_invalid(self):
        from evidence import glb_triangles
        path = self.mutate_glb(lambda doc: doc["scenes"][0].update(nodes=[-1]))
        with self.assertRaisesRegex(ValueError, "node index"):
            glb_triangles(path)

    def test_explicit_positive_x_frame_and_normalized_directions(self):
        import math
        self.data["coordinate_frame"] = "z_up_front_positive_x"
        for entry in self.data["captures"]:
            x, y, z = entry["camera_direction"]
            length = math.sqrt(x*x+y*y+z*z)
            entry["camera_direction"] = [-y/length, x/length, z/length]
        self.assertTrue(verify(self.data, self.root)["evidence_valid"])


if __name__ == "__main__":
    unittest.main()
