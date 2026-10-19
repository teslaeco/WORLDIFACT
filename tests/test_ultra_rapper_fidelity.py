"""Pure CPU tests, no GPU, no paid API, no actual owner's private image contents."""
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "ultra_rapper"))
from fidelity_gate import (QualityRejected, VIEWS, assess, image_size, inspect_glb,
                           scratch_preflight, silhouette_metrics)

MIB = 1024**2
GIB = 1024**3


def candidate():
    return {
        "sha256": "a"*64, "triangles": 200_000, "uvPrimitives": 8,
        "parts": {s: True for s in
                  ("head", "eyes", "cap", "hoodie", "cargo", "sneakers", "chain", "watch")},
        "materials": [{"material": s,
                       "baseColor": (8192, 8192) if s in ("sandstone_head", "hoodie") else (4096, 4096),
                       "normal": (8192, 8192) if s in ("sandstone_head", "hoodie") else (4096, 4096),
                       "metallicRoughness": (8192, 8192) if s in ("sandstone_head", "hoodie") else (4096, 4096)}
                      for s in ("sandstone_head", "hoodie", "cap", "cargo", "sneakers", "chain", "watch")],
    }


def views():
    return {view: {"renderSha256": hex(i+1)[2:].zfill(64),
                   "silhouette": {"full": .94, "head_cap": .93, "torso": .92, "shoes": .90},
                   "eyeLandmarksReviewed": True, "handsShoesReviewed": True,
                   "clayAndPbrReviewed": True}
            for i, view in enumerate(VIEWS)}


def glb_with_png():
    png = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + struct.pack(">II", 8192, 8192) + b"\x00"*4
    binary = png + b"\x00"*((-len(png))%4)
    g = {"asset":{"version":"2.0"}, "buffers":[{"byteLength":len(binary)}],
         "bufferViews":[{"buffer":0, "byteOffset":0, "byteLength":len(png)}],
         "images":[{"bufferView":0, "mimeType":"image/png"}],
         "textures":[{"source":0}],
         "accessors":[{"count":30000}],
         "materials":[{"name":"sandstone_head", "pbrMetallicRoughness":{
               "baseColorTexture":{"index":0},"metallicRoughnessTexture":{"index":0}},
               "normalTexture":{"index":0}}],
         "nodes":[{"name":"eye cap hoodie cargo pants sneaker chain watch"}],
         "meshes":[{"primitives":[{"mode":4, "indices":0,
              "attributes":{"TEXCOORD_0":0,"NORMAL":0}, "material":0}]}]}
    j = json.dumps(g, separators=(",",":")).encode()
    j += b" "*((-len(j))%4)
    body = struct.pack("<I4s",len(j),b"JSON")+j+struct.pack("<I4s",len(binary),b"BIN\x00")+binary
    return struct.pack("<4sII",b"glTF",2,len(body)+12)+body


class UltraRapperFidelityTests(unittest.TestCase):
    def test_image_dimensions_from_bytes_not_filename(self):
        self.assertEqual(image_size(b"\x89PNG\r\n\x1a\n"+b"\x00"*8+struct.pack(">II",8192,8192)), (8192,8192))
        with self.assertRaisesRegex(QualityRejected,"EMBEDDED_IMAGE_UNSUPPORTED"):
            image_size(b"fake_8K.png")

    def test_real_binary_glb_required(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"model.glb"
            path.write_bytes(glb_with_png())
            data=inspect_glb(path)
            self.assertEqual(data["triangles"], 10000)
            self.assertEqual(data["materials"][0]["baseColor"], (8192,8192))
            path.write_bytes(b"fake3d"+b"x"*64)
            with self.assertRaises(QualityRejected):
                inspect_glb(path)

    def test_perfectly_matching_silhouettes(self):
        sample=[[False,True,True,False]]*8
        m=silhouette_metrics(sample,sample)
        self.assertEqual(m, {"full":1.0,"head_cap":1.0,"torso":1.0,"shoes":1.0})

    def test_mismatched_shoes_are_visible(self):
        ref=[[False,True,True,False]]*8
        rend=[row[:] for row in ref]
        for i in range(6,8):rend[i]=[False,False,True,True]
        m=silhouette_metrics(ref,rend)
        self.assertLess(m["shoes"], .75)

    def test_incomplete_character_cannot_pass_with_8k_header(self):
        c=candidate()
        c["parts"]["eyes"]=False
        with self.assertRaisesRegex(QualityRejected,"CHARACTER_PARTS_MISSING"):
            assess(c,views(),human_accepted=True)

    def test_fake_8k_atlas_not_enough(self):
        c=candidate()
        c["materials"][0]["normal"]=(384,384)
        with self.assertRaisesRegex(QualityRejected,"PBR_MAP_MISSING_OR_BELOW_4K"):
            assess(c,views(),human_accepted=True)

    def test_8k_textures_without_four_views_cannot_pass(self):
        report=views()
        del report["back"]
        with self.assertRaisesRegex(QualityRejected,"FOUR_VIEWS_REQUIRED"):
            assess(candidate(),report,human_accepted=True)

    def test_deformed_face_or_shoes_block_acceptance(self):
        report=views()
        report["side"]["silhouette"]["head_cap"]=.33
        with self.assertRaisesRegex(QualityRejected,"SILHOUETTE_DEFORMED:side"):
            assess(candidate(),report,human_accepted=True)
        report=views()
        report["front"]["handsShoesReviewed"]=False
        with self.assertRaisesRegex(QualityRejected,"HUMAN_GEOMETRY_REVIEW_REQUIRED:front"):
            assess(candidate(),report,human_accepted=True)

    def test_owner_acceptance_mandatory_even_for_math_perfect_model(self):
        with self.assertRaisesRegex(QualityRejected,"OWNER_VISUAL_ACCEPTANCE_REQUIRED"):
            assess(candidate(),views())
        self.assertEqual(assess(candidate(),views(),human_accepted=True)["status"],"ACCEPTED")

    def test_render_reuse_fails(self):
        report=views()
        report["back"]["renderSha256"]=report["front"]["renderSha256"]
        with self.assertRaisesRegex(QualityRejected,"FOUR_DISTINCT_RENDERS_REQUIRED"):
            assess(candidate(),report,human_accepted=True)

    def test_runpod_ephemeral_scratch_cannot_be_only_persistence(self):
        with self.assertRaisesRegex(QualityRejected,"PERSISTENT_R2_REQUIRED"):
            scratch_preflight(200*GIB,estimated_peak_bytes=100*GIB,durable_r2=False)
        with self.assertRaisesRegex(QualityRejected,"RUNPOD_SCRATCH_INSUFFICIENT"):
            scratch_preflight(80*GIB,estimated_peak_bytes=100*GIB,durable_r2=True)
        ok=scratch_preflight(200*GIB,estimated_peak_bytes=100*GIB,durable_r2=True)
        self.assertFalse(ok["mayDeletePodBeforeR2Receipt"])


if __name__ == "__main__":
    unittest.main()
