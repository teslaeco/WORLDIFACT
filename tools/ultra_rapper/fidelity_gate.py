"""WORLDIFACT ULTRA: real geometry/PBR and multiview quality admission gate.

This module never creates a provider job, spends money, changes a balance,
reads a secret, or uploads anything. It deliberately refuses high-poly 8K
images that do not preserve character anatomy and four camera views.
"""
from __future__ import annotations

import hashlib
import json
import re
import struct
from pathlib import Path

MAX_GLB_BYTES = 512 * 1024 * 1024
VIEWS = ("front", "three_quarter", "side", "back")
ROLES = {
    "head": ("head", "sandstone", "face"),
    "eyes": ("eye", "iris", "pupil"),
    "cap": ("cap", "hat"),
    "hoodie": ("hoodie", "sweatshirt", "hood"),
    "cargo": ("cargo", "pants", "trousers"),
    "sneakers": ("sneaker", "shoe"),
    "chain": ("chain", "necklace"),
    "watch": ("watch", "wrist"),
}


class QualityRejected(ValueError):
    pass


def demand(ok, code):
    if not ok:
        raise QualityRejected(code)


def image_size(raw: bytes):
    """Verify encoded image dimensions, not file/texture names."""
    if raw[:8] == b"\x89PNG\r\n\x1a\n" and len(raw) >= 24:
        w, h = struct.unpack_from(">II", raw, 16)
        demand(0 < w <= 16384 and 0 < h <= 16384, "IMAGE_DIMENSIONS_INVALID")
        return w, h
    if raw[:2] != b"\xff\xd8":
        raise QualityRejected("EMBEDDED_IMAGE_UNSUPPORTED")
    at = 2
    while at + 4 < len(raw):
        if raw[at] != 0xff:
            at += 1
            continue
        while at < len(raw) and raw[at] == 0xff:
            at += 1
        if at >= len(raw):
            break
        marker = raw[at]
        at += 1
        if marker in (0xd8, 0xd9, 0x01) or 0xd0 <= marker <= 0xd7:
            continue
        if at + 2 > len(raw):
            break
        length = int.from_bytes(raw[at:at+2], "big")
        if length < 2 or at + length > len(raw):
            break
        if marker in (0xc0, 0xc1, 0xc2, 0xc3, 0xc5, 0xc6, 0xc7, 0xc9, 0xca, 0xcb, 0xcd, 0xce, 0xcf):
            demand(length >= 7, "JPEG_SIZE_INVALID")
            h, w = struct.unpack_from(">HH", raw, at+3)
            demand(0 < w <= 16384 and 0 < h <= 16384, "JPEG_SIZE_INVALID")
            return w, h
        at += length
    raise QualityRejected("JPEG_HEADER_INVALID")


def inspect_glb(path: str | Path):
    """Parse actual GLB v2 contents and verify embedded 8K PBR image bindings."""
    path = Path(path)
    demand(path.is_file() and 20 <= path.stat().st_size <= MAX_GLB_BYTES,
           "GLB_MISSING_OR_OVERSIZED")
    data = path.read_bytes()
    magic, version, size = struct.unpack_from("<4sII", data, 0)
    demand(magic == b"glTF" and version == 2 and size == len(data), "INVALID_GLB_HEADER")
    at, chunks = 12, {}
    while at + 8 <= len(data):
        length, kind = struct.unpack_from("<I4s", data, at)
        at += 8
        demand(length >= 0 and at + length <= len(data) and kind not in chunks,
               "INVALID_GLB_CHUNK")
        chunks[kind] = data[at:at+length]
        at += length
    demand(at == len(data) and b"JSON" in chunks and b"BIN\x00" in chunks,
           "GLB_JSON_OR_BINARY_MISSING")
    document = json.loads(chunks[b"JSON"].decode("utf-8"))
    demand(document.get("asset", {}).get("version") == "2.0", "GLTF_VERSION_MISSING")
    views = document.get("bufferViews", [])
    accessors = document.get("accessors", [])
    materials = document.get("materials", [])
    textures = document.get("textures", [])
    images = document.get("images", [])
    meshes = document.get("meshes", [])
    names = " ".join(str(x.get("name", "")) for coll in
                     (document.get("nodes", []), meshes, materials) for x in coll).lower()
    components = {role: any(word in names for word in variants)
                  for role, variants in ROLES.items()}
    triangles = 0
    uv_primitives = 0
    for mesh in meshes:
        for primitive in mesh.get("primitives", []):
            if primitive.get("mode", 4) != 4:
                continue
            index = primitive.get("indices")
            demand(type(index) is int and 0 <= index < len(accessors), "INDEXED_TRIANGLES_REQUIRED")
            count = accessors[index].get("count", 0)
            demand(type(count) is int and count % 3 == 0, "TRIANGLE_INDICES_INVALID")
            triangles += count // 3
            if "TEXCOORD_0" in primitive.get("attributes", {}) and "NORMAL" in primitive.get("attributes", {}):
                uv_primitives += 1
    demand(triangles >= 10_000 and uv_primitives > 0, "GLB_NOT_DETAILED_3D")
    image_dims = {}
    binary = chunks[b"BIN\x00"]
    for idx, img in enumerate(images):
        view_index = img.get("bufferView")
        demand(type(view_index) is int and 0 <= view_index < len(views),
               "EXTERNAL_OR_INVALID_EMBEDDED_IMAGE")
        view = views[view_index]
        offset, size = view.get("byteOffset", 0), view.get("byteLength", -1)
        demand(type(offset) is int and type(size) is int and 0 <= offset <= len(binary)
               and 0 < size <= len(binary)-offset, "EMBEDDED_IMAGE_OUT_OF_BOUNDS")
        image_dims[idx] = image_size(binary[offset:offset+size])

    def texture_dimensions(spec):
        if type(spec) is not dict or type(spec.get("index")) is not int:
            return None
        idx = spec["index"]
        if idx < 0 or idx >= len(textures):
            return None
        tex = textures[idx]
        origin = tex.get("source")
        return image_dims.get(origin)

    pbr_maps = []
    for material in materials:
        pbr = material.get("pbrMetallicRoughness", {})
        pbr_maps.append({
            "material": material.get("name", ""),
            "baseColor": texture_dimensions(pbr.get("baseColorTexture")),
            "normal": texture_dimensions(material.get("normalTexture")),
            "metallicRoughness": texture_dimensions(pbr.get("metallicRoughnessTexture")),
            "metallicFactor": pbr.get("metallicFactor"),
        })
    return {
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "triangles": triangles,
        "uvPrimitives": uv_primitives,
        "materials": pbr_maps,
        "parts": components,
    }


def silhouette_metrics(expected, actual):
    """Input: equal-sized rows of boolean binary reference and true model silhouettes."""
    demand(type(expected) is list and type(actual) is list and
           len(expected) >= 4 and len(expected) == len(actual), "SILHOUETTE_ROWS_INVALID")
    width = len(expected[0])
    demand(width >= 4 and all(len(x) == width for x in expected + actual),
           "SILHOUETTE_DIMENSIONS_MISMATCH")
    scores = {}
    n = len(expected)
    for region, low, high in (("full", 0, n), ("head_cap", 0, max(1, n//3)),
                              ("torso", n//3, 2*n//3), ("shoes", 2*n//3, n)):
        overlap = union = area_expected = area_actual = 0
        for refrow, rendrow in zip(expected[low:high], actual[low:high]):
            for a, b in zip(refrow, rendrow):
                demand(type(a) is bool and type(b) is bool, "SILHOUETTE_IS_NOT_BINARY")
                overlap += a and b
                union += a or b
                area_expected += a
                area_actual += b
        demand(union > 0 and area_expected > 0 and area_actual > 0,
               "SILHOUETTE_EMPTY_REGION")
        scores[region] = round(overlap/union, 6)
    return scores


def assess(candidate: dict, views: dict, *, human_accepted=False):
    """Do not confuse 8K atlas headers with faithful final model acceptance."""
    demand(type(candidate) is dict and isinstance(candidate.get("parts"), dict),
           "CANDIDATE_ABSENT")
    missing = [role for role in ROLES if candidate["parts"].get(role) is not True]
    demand(not missing, "CHARACTER_PARTS_MISSING:" + ",".join(missing))
    demand(candidate.get("triangles", 0) >= 100_000 and candidate.get("uvPrimitives", 0) > 0,
           "INSUFFICIENT_REAL_GEOMETRY")
    materials = candidate.get("materials", [])
    demand(type(materials) is list and len(materials) >= 6, "PBR_MATERIAL_SEPARATION_MISSING")
    for m in materials:
        for key in ("baseColor", "normal", "metallicRoughness"):
            dims = m.get(key)
            demand(isinstance(dims, (list, tuple)) and len(dims) == 2
                   and all(type(i) is int and i >= 4096 for i in dims),
                   "PBR_MAP_MISSING_OR_BELOW_4K:" + str(m.get("material", "")))
    # A *true* separately mapped 8K primary surface; simply upscaling a shared
    # tiny crop is NOT evidence of photographic detail and still needs human QA.
    primary = [m for m in materials if any(w in str(m.get("material", "")).lower()
                for w in ("head", "sandstone", "face", "hoodie"))]
    demand(primary and all(all(i >= 8192 for i in m[key]) for m in primary
                            for key in ("baseColor", "normal", "metallicRoughness")),
           "PRIMARY_CHARACTER_PBR_NOT_8K")
    demand(isinstance(views, dict) and set(views) == set(VIEWS), "FOUR_VIEWS_REQUIRED")
    hashes = set()
    for name in VIEWS:
        v = views[name]
        demand(isinstance(v, dict) and
               re.fullmatch("[a-f0-9]{64}", v.get("renderSha256", "")) is not None,
               "RENDER_SHA_MISSING")
        hashes.add(v["renderSha256"])
        scores = v.get("silhouette", {})
        demand(all(isinstance(scores.get(k), (float, int))
                   and scores[k] >= th for k, th in
                   (("full", .86), ("head_cap", .83), ("torso", .82), ("shoes", .75))),
               "SILHOUETTE_DEFORMED:" + name)
        demand(v.get("eyeLandmarksReviewed") is True and
               v.get("handsShoesReviewed") is True and
               v.get("clayAndPbrReviewed") is True,
               "HUMAN_GEOMETRY_REVIEW_REQUIRED:" + name)
    demand(len(hashes) == 4, "FOUR_DISTINCT_RENDERS_REQUIRED")
    demand(human_accepted is True, "OWNER_VISUAL_ACCEPTANCE_REQUIRED")
    return {"status": "ACCEPTED", "triangles": candidate["triangles"],
            "modelSha256": candidate["sha256"], "views": VIEWS}


def scratch_preflight(free_bytes: int, *, estimated_peak_bytes: int, durable_r2: bool):
    """Ephemeral Pod disk is scratch only. Always persist output in private R2."""
    demand(type(free_bytes) is int and type(estimated_peak_bytes) is int
           and free_bytes > 0 and estimated_peak_bytes > 0, "SCRATCH_CAPACITY_INVALID")
    demand(durable_r2 is True, "PERSISTENT_R2_REQUIRED_BEFORE_GPU")
    # Keep a fixed 20 GiB or 25% spare for native builds/checkpoints/large exports.
    spare = max(20 * 1024**3, estimated_peak_bytes // 4)
    demand(free_bytes >= estimated_peak_bytes + spare, "RUNPOD_SCRATCH_INSUFFICIENT")
    return {"ready": True, "bytesFree": free_bytes, "bytesRequired": estimated_peak_bytes + spare,
            "ephemeral": True, "persistentStore": "PRIVATE_R2", "mayDeletePodBeforeR2Receipt": False}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("model_glb")
    args = parser.parse_args()
    result = inspect_glb(args.model_glb)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    # Structural inspection deliberately does not claim accepted human fidelity.
