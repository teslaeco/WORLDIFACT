"""Verify local asset evidence; successful parsing is not visual acceptance.

No network, provider calls, decimation, uploads or credentials are used.
Paths in a manifest must stay inside its asset directory.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct

VIEWS = {
    "front": (0, -1, 0), "back": (0, 1, 0),
    "left": (-1, 0, 0), "right": (1, 0, 0),
    "top": (0, 0, 1), "bottom": (0, 0, -1),
    "front_left": (-1, -1, .65), "front_right": (1, -1, .65),
    "back_left": (-1, 1, .65), "back_right": (1, 1, .65),
}
PBR_CHANNELS = {"base_color", "normal", "roughness", "metallic"}


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def local_file(root, item):
    if not isinstance(item, dict) or not isinstance(item.get("path"), str):
        raise ValueError("artifact requires a relative path")
    relative = Path(item["path"])
    if relative.is_absolute():
        raise ValueError("absolute artifact paths are not portable")
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError("artifact is missing or escapes the asset directory")
    if path.stat().st_size != item.get("bytes") or path.stat().st_size == 0:
        raise ValueError("artifact byte count mismatch")
    if sha256(path) != item.get("sha256"):
        raise ValueError("artifact SHA-256 mismatch")
    return path


def png_size(path):
    with path.open("rb") as stream:
        header = stream.read(24)
    if len(header) != 24 or header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
        raise ValueError("expected a PNG with an IHDR header")
    return struct.unpack(">II", header[16:24])


def glb_triangles(path):
    """Count scene triangle primitives from real GLB accessors, rejecting empty shells."""
    document = None
    binary_bytes = 0
    with path.open("rb") as stream:
        header = stream.read(12)
        if len(header) != 12 or header[:4] != b"glTF" or struct.unpack("<II", header[4:]) != (2, path.stat().st_size):
            raise ValueError("invalid GLB header/length")
        while stream.tell() < path.stat().st_size:
            chunk = stream.read(8)
            if len(chunk) != 8:
                raise ValueError("truncated GLB chunk")
            size, kind = struct.unpack("<II", chunk)
            if size % 4 or stream.tell() + size > path.stat().st_size:
                raise ValueError("invalid GLB chunk size")
            if kind == 0x4E4F534A:
                if document is not None or size > 16 * 1024 * 1024:
                    raise ValueError("invalid/oversized GLB JSON")
                document = json.loads(stream.read(size))
            else:
                if kind == 0x004E4942:
                    binary_bytes += size
                stream.seek(size, 1)
    if not isinstance(document, dict) or not document.get("meshes") or not binary_bytes:
        raise ValueError("GLB has no embedded mesh data")
    for buffer in document.get("buffers", []):
        if buffer.get("uri") or type(buffer.get("byteLength")) is not int or buffer["byteLength"] > binary_bytes:
            raise ValueError("GLB buffer is external or incomplete")
    for view in document.get("bufferViews", []):
        if view.get("buffer", 0) != 0 or view.get("byteOffset", 0) < 0 or view.get("byteLength", 0) <= 0 or view.get("byteOffset", 0) + view.get("byteLength", 0) > binary_bytes:
            raise ValueError("GLB buffer view is out of bounds")
    nodes = document.get("nodes", [])
    scenes = document.get("scenes", [])
    if not scenes:
        raise ValueError("GLB has no scene")
    roots = scenes[document.get("scene", 0)].get("nodes", [])
    def count_node(index, ancestry):
        if index in ancestry:
            raise ValueError("cyclic GLB node hierarchy")
        node = nodes[index]
        if "EXT_mesh_gpu_instancing" in node.get("extensions", {}):
            raise ValueError("instanced GLB needs an expanded independent measurement")
        count = 0
        if "mesh" in node:
            for primitive in document["meshes"][node["mesh"]]["primitives"]:
                if primitive.get("mode", 4) != 4:
                    raise ValueError("non-triangle primitive needs explicit conversion before review")
                accessor = document["accessors"][primitive.get("indices", primitive["attributes"]["POSITION"])]
                value = accessor["count"]
                if type(value) is not int or value <= 0 or value % 3:
                    raise ValueError("invalid triangle index/vertex count")
                count += value // 3
        return count + sum(count_node(child, ancestry | {index}) for child in node.get("children", []))
    triangles = sum(count_node(index, set()) for index in roots)
    if triangles <= 0:
        raise ValueError("GLB active scene has no triangles")
    return triangles


def verify(manifest, root):
    errors = []
    def require(condition, reason):
        if not condition:
            errors.append(reason)
    require(manifest.get("schema") == "worldifact-asset-evidence-v1", "unsupported schema")
    require(manifest.get("status") != "placeholder", "placeholder cannot pass asset QA")
    artifacts = manifest.get("artifacts", {})
    checked = {}
    for role in ("glb", "blend"):
        try:
            path = local_file(root, artifacts.get(role))
            checked[role] = path
            with path.open("rb") as stream:
                header = stream.read(12)
            if role == "glb":
                declared_triangles = glb_triangles(path)
                require(declared_triangles == manifest.get("geometry", {}).get("triangles"), "Blender and GLB triangle counts differ")
            else:
                # Compressed .blend needs independent Blender opening; no magic-only acceptance.
                require(header[:7] == b"BLENDER", "expected uncompressed editable BLEND")
        except (ValueError, OSError, TypeError, KeyError, IndexError) as error:
            errors.append(f"{role}: {error}")
    geometry = manifest.get("geometry", {})
    for field in ("vertices", "triangles", "mesh_objects"):
        require(type(geometry.get(field)) is int and geometry[field] > 0, f"missing measured geometry.{field}")
    require(geometry.get("source_sha256") == artifacts.get("glb", {}).get("sha256"), "geometry measurements are not bound to GLB")
    require(geometry.get("measurement_tool") == "Blender", "independent Blender measurement required")
    require(geometry.get("decimated") is False, "full source geometry preservation not confirmed")
    captures = manifest.get("captures", [])
    require(isinstance(captures, list), "captures must be a list")
    captures = captures if isinstance(captures, list) else []
    names = [entry.get("view") for entry in captures if isinstance(entry, dict)]
    require(len(names) == 10 and set(names) == set(VIEWS), "exactly six cardinal and four diagonal captures required")
    captured_paths = set()
    for entry in captures:
        try:
            path = local_file(root, entry)
            require(path not in captured_paths, "capture file reused for multiple views")
            captured_paths.add(path)
            width, height = png_size(path)
            require(width > 0 and height > 0, "empty capture dimensions")
            require(entry.get("source_sha256") == artifacts.get("glb", {}).get("sha256"), "capture is not bound to GLB")
            position = entry.get("camera_direction")
            require(isinstance(position, list) and len(position) == 3 and
                    all(type(x) in (float, int) and math.isfinite(x) for x in position) and
                    tuple(position) == VIEWS.get(entry.get("view")), "wrong capture camera direction")
        except (ValueError, OSError, TypeError, AttributeError) as error:
            errors.append(f"capture: {error}")
    textures = manifest.get("pbr", {})
    require(PBR_CHANNELS <= textures.keys(), "baked PBR channels missing")
    for channel, entry in textures.items():
        try:
            path = local_file(root, entry)
            actual = list(png_size(path))
            require(actual == entry.get("dimensions"), f"{channel}: declared resolution differs from PNG")
            require(entry.get("source_sha256") == artifacts.get("glb", {}).get("sha256"), f"{channel}: bake is not bound to GLB")
        except (ValueError, OSError, TypeError, AttributeError) as error:
            errors.append(f"{channel}: {error}")
    review = manifest.get("visual_review", {})
    visually_accepted = (review.get("accepted") is True and
                         isinstance(review.get("reviewer"), str) and bool(review["reviewer"].strip()) and
                         review.get("source_sha256") == artifacts.get("glb", {}).get("sha256") and
                         all(review.get(k) is True for k in ("silhouette", "materials", "uv_alignment", "detail", "all_ten_views")))
    # A pipeline pass never fabricates a human/agent visual review or an Unreal test.
    return {"schema": "worldifact-asset-validation-v1", "evidence_valid": not errors,
            "visual_accepted": visually_accepted, "unreal_verified": False,
            "publication_ready": not errors and visually_accepted,
            "errors": errors, "triangle_ceiling": None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.manifest.read_text(), parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
        if not isinstance(data, dict):
            raise ValueError("manifest must be an object")
        result = verify(data, args.manifest.parent)
    except (ValueError, OSError, TypeError, AttributeError) as error:
        result = {"evidence_valid": False, "publication_ready": False, "errors": [str(error)]}
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if result["evidence_valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
