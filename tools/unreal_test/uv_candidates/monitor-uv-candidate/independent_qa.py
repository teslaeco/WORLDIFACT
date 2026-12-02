"""Independent read-only binary comparison; no Blender, renderer or engine claims."""
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import struct

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / "music-assets/studio-monitor/studio-monitor.glb"
CANDIDATE = ROOT / "studio-monitor-uv-candidate.glb"
DTYPES = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
WIDTHS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


class Parsed:
    def __init__(self, path):
        self.raw = path.read_bytes()
        assert struct.unpack_from("<4sII", self.raw) == (b"glTF", 2, len(self.raw))
        self.document = None
        self.binary = None
        cursor = 12
        while cursor < len(self.raw):
            length, kind = struct.unpack_from("<II", self.raw, cursor)
            cursor += 8
            assert length % 4 == 0 and cursor + length <= len(self.raw)
            payload = self.raw[cursor:cursor + length]
            if kind == 0x4E4F534A:
                assert self.document is None and self.binary is None
                self.document = json.loads(payload)
            elif kind == 0x004E4942:
                assert self.document is not None and self.binary is None
                self.binary = payload
            else:
                raise AssertionError("Unexpected GLB chunk")
            cursor += length
        assert self.document is not None and self.binary is not None
        assert len(self.document["buffers"]) == 1 and "uri" not in self.document["buffers"][0]
        assert 0 <= len(self.binary) - self.document["buffers"][0]["byteLength"] <= 3

    def array(self, index):
        accessor = self.document["accessors"][index]
        assert "sparse" not in accessor, "This fixture comparison does not silently ignore sparse data"
        view = self.document["bufferViews"][accessor["bufferView"]]
        assert view["buffer"] == 0
        dtype = np.dtype(DTYPES[accessor["componentType"]])
        width = WIDTHS[accessor["type"]]
        count = accessor["count"]
        stride = view.get("byteStride", dtype.itemsize * width)
        inner_offset = accessor.get("byteOffset", 0)
        assert inner_offset + (count - 1) * stride + dtype.itemsize * width <= view["byteLength"]
        return np.ndarray((count, width), dtype=dtype, buffer=self.binary,
                          offset=view.get("byteOffset", 0) + inner_offset,
                          strides=(stride, dtype.itemsize)).copy()

    def image(self, image):
        assert "uri" not in image
        view = self.document["bufferViews"][image["bufferView"]]
        offset = view.get("byteOffset", 0)
        return self.binary[offset:offset + view["byteLength"]]


def same_bytes(a, b):
    return a.dtype == b.dtype and a.shape == b.shape and a.tobytes() == b.tobytes()


def twice_uv_area(uv):
    delta_a = uv[:, 1] - uv[:, 0]
    delta_b = uv[:, 2] - uv[:, 0]
    return np.abs(delta_a[:, 0] * delta_b[:, 1] - delta_a[:, 1] * delta_b[:, 0])


def main():
    before, after = Parsed(SOURCE), Parsed(CANDIDATE)
    source_hash = hashlib.sha256(before.raw).hexdigest()
    candidate_hash = hashlib.sha256(after.raw).hexdigest()
    assert source_hash == "988f32964aaf8bf7fcd55fcc5306280968bb69691ac65d31468afd0d2aca794d"
    a, b = before.document, after.document
    changed_sections = {"accessors", "bufferViews", "buffers", "meshes"}
    assert {k: v for k, v in a.items() if k not in changed_sections} == {
        k: v for k, v in b.items() if k not in changed_sections}
    assert b["accessors"][:len(a["accessors"])] == a["accessors"]
    assert b["bufferViews"][:len(a["bufferViews"])] == a["bufferViews"]
    assert after.binary[:len(before.binary)] == before.binary
    assert {k: v for k, v in a["buffers"][0].items() if k != "byteLength"} == {
        k: v for k, v in b["buffers"][0].items() if k != "byteLength"}
    assert len(a["meshes"]) == len(b["meshes"])

    images = []
    for index, (old, new) in enumerate(zip(a.get("images", []), b.get("images", []))):
        old_bytes, new_bytes = before.image(old), after.image(new)
        assert old_bytes == new_bytes
        with Image.open(io.BytesIO(old_bytes)) as image:
            dimensions = list(image.size)
        images.append({"index": index, "sha256": hashlib.sha256(old_bytes).hexdigest(),
                       "bytes": len(old_bytes), "dimensions": dimensions, "bytes_exact": True})

    total_triangles = 0
    primitive_count = 0
    changed_uv_triangles = []
    target_receipt = None
    for mesh_index, (mesh_a, mesh_b) in enumerate(zip(a["meshes"], b["meshes"])):
        assert {k: v for k, v in mesh_a.items() if k != "primitives"} == {
            k: v for k, v in mesh_b.items() if k != "primitives"}
        assert len(mesh_a["primitives"]) == len(mesh_b["primitives"])
        for primitive_index, (pa, pb) in enumerate(zip(mesh_a["primitives"], mesh_b["primitives"])):
            primitive_count += 1
            assert {k: v for k, v in pa.items() if k not in ("attributes", "indices")} == {
                k: v for k, v in pb.items() if k not in ("attributes", "indices")}
            assert pa.get("mode", 4) == 4
            assert set(pa["attributes"]) == set(pb["attributes"])
            assert "TANGENT" not in pa["attributes"] and "TANGENT" not in pb["attributes"]
            old_indices = before.array(pa["indices"]).reshape(-1, 3)
            new_indices = after.array(pb["indices"]).reshape(-1, 3)
            assert old_indices.shape == new_indices.shape
            total_triangles += len(old_indices)
            target = mesh_index == 0 and primitive_index == 0
            if not target:
                assert pa == pb and same_bytes(old_indices, new_indices)
            expanded_old, expanded_new = {}, {}
            for semantic in pa["attributes"]:
                old_attr, new_attr = before.array(pa["attributes"][semantic]), after.array(pb["attributes"][semantic])
                expanded_old[semantic], expanded_new[semantic] = old_attr[old_indices], new_attr[new_indices]
                if not target or semantic != "TEXCOORD_0":
                    assert same_bytes(expanded_old[semantic], expanded_new[semantic]), (mesh_index, primitive_index, semantic)
                if target:
                    assert len(new_attr) - len(old_attr) == 165
                    assert same_bytes(old_attr, new_attr[:len(old_attr)])
            if "TEXCOORD_0" not in expanded_old:
                continue
            uv_old, uv_new = expanded_old["TEXCOORD_0"], expanded_new["TEXCOORD_0"]
            bits_old = uv_old.view(np.uint8).reshape(len(old_indices), -1)
            bits_new = uv_new.view(np.uint8).reshape(len(new_indices), -1)
            changed = np.flatnonzero(np.any(bits_old != bits_new, axis=1))
            changed_uv_triangles.extend({"mesh": mesh_index, "primitive": primitive_index, "triangle": int(t)} for t in changed)
            if not target:
                assert len(changed) == 0
                continue
            points = expanded_old["POSITION"].astype(np.float64)
            area3 = np.linalg.norm(np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0]), axis=1)
            uv_area_old = twice_uv_area(uv_old.astype(np.float64))
            uv_area_new = twice_uv_area(uv_new.astype(np.float64))
            collapsed = np.flatnonzero((area3 > 1e-20) & (uv_area_old <= 1e-14))
            assert np.array_equal(collapsed, changed) and len(changed) == 55
            assert np.all(np.isfinite(uv_new))
            assert np.all(uv_area_new[changed] > 1e-14)
            remaining = np.flatnonzero((area3 > 1e-20) & (uv_area_new <= 1e-14))
            assert len(remaining) == 0
            healthy = np.setdiff1d(np.arange(len(old_indices)), collapsed)
            assert same_bytes(uv_old[healthy], uv_new[healthy])
            assert same_bytes(old_indices[healthy], new_indices[healthy])
            corner_changes = np.any(uv_old[changed].view(np.uint8).reshape(55, 3, -1) !=
                                    uv_new[changed].view(np.uint8).reshape(55, 3, -1), axis=2)
            assert np.all(corner_changes.sum(axis=1) == 1)
            original_count = len(before.array(pa["attributes"]["POSITION"]))
            assert np.array_equal(new_indices[changed].ravel(), np.arange(original_count, original_count + 165))
            target_receipt = {"mesh": 0, "primitive": 0, "triangles": len(old_indices),
                "collapsed_nonzero_geometry_uv_before": 55, "collapsed_nonzero_geometry_uv_after": 0,
                "changed_triangles": changed.tolist(), "changed_uv_corners": int(corner_changes.sum()),
                "cloned_attribute_vertices": 165, "healthy_uv_bit_exact": True,
                "healthy_triangle_indices_bit_exact": True,
                "repaired_uv_twice_area_min": float(uv_area_new[changed].min())}

    assert total_triangles == 57686 and len(changed_uv_triangles) == 55
    assert target_receipt is not None
    report = {"status": "independent_glb_binary_qa_pass_candidate_not_accepted",
        "checked_utc": datetime.now(timezone.utc).isoformat(),
        "source_glb_sha256": source_hash, "candidate_glb_sha256": candidate_hash,
        "total_triangle_count": total_triangles, "primitive_count": primitive_count,
        "all_expanded_non_uv_attributes_bit_exact": True,
        "all_expanded_position_normal_and_material_assignments_exact": True,
        "nodes_transforms_scenes_materials_textures_samplers_images_metadata_exact": True,
        "all_original_buffer_bytes_exact": True,
        "all_existing_accessor_and_buffer_view_metadata_exact": True,
        "all_other_primitives_and_their_uvs_exact": True,
        "tangent_present": False, "images": images,
        "target": target_receipt,
        "only_changed_uv_triangle_count": len(changed_uv_triangles),
        "unreal_tested": False, "browser_tested": False, "visual_acceptance": "pending",
        "source_and_candidate_mutated": False,
        "editable_blend_independently_reviewed": False,
        "editable_blend_limitation": "This independent proof applies only to GLB. The author reports custom-normal quantization in the separate editable .blend; it is not certified normal-exact here."}
    (ROOT / "independent-qa.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"status": report["status"], "triangles": total_triangles,
                      "changed_uv_triangles": len(changed_uv_triangles), "image_count": len(images),
                      "candidate_sha256": candidate_hash}))


if __name__ == "__main__":
    main()
