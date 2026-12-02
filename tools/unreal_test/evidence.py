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


def png_info(path, require_variation=False):
    """Decode PNG pixels; headers alone are not usable image evidence."""
    from PIL import Image
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(path) as source:
            if source.format != "PNG":
                raise ValueError("expected a PNG image")
            source.verify()
        with Image.open(path) as source:
            source.load()
            pixels = source.convert("RGBA")
            extrema = pixels.getextrema()
            if require_variation and (extrema[3][1] == 0 or all(low == high for low, high in extrema[:3])):
                raise ValueError("capture is blank or has no visible pixel variation")
            digest = hashlib.sha256(struct.pack("<II", *pixels.size) + pixels.tobytes()).hexdigest()
            return list(pixels.size), digest


def png_size(path):
    return png_info(path)[0]


def camera_matches(direction, name, frame):
    if frame not in ("z_up_front_negative_y", "z_up_front_positive_x"):
        return False
    if not isinstance(direction, (list, tuple)) or len(direction) != 3 or not all(type(x) in (float, int) and math.isfinite(x) for x in direction):
        return False
    expected = VIEWS.get(name)
    if expected is None:
        return False
    if frame == "z_up_front_positive_x":
        expected = (-expected[1], expected[0], expected[2])
    length = math.sqrt(sum(x * x for x in direction))
    if not length:
        return False
    actual = [x / length for x in direction]
    if "_" in name:
        # Four upper corner views may use different elevations, but must be
        # genuinely diagonal in plan and above the object's center.
        return (all(actual[i] * expected[i] > 0 for i in range(3)) and
                abs(abs(actual[0]) - abs(actual[1])) < 1e-5 and actual[2] > 1e-5)
    length = math.sqrt(sum(x * x for x in expected))
    return all(abs(actual[i] - expected[i] / length) < 1e-5 for i in range(3))


def glb_triangles(path):
    """Validate embedded accessor ranges/indices and count active-scene triangles."""
    def item(sequence, index, label):
        if type(index) is not int or index < 0 or not isinstance(sequence, list) or index >= len(sequence):
            raise ValueError("invalid GLB " + label + " index")
        return sequence[index]
    def integer(value, label, minimum=0):
        if type(value) is not int or value < minimum:
            raise ValueError("invalid GLB " + label)
        return value
    document = None
    binary_bytes = binary_offset = None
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
                if document is not None or binary_offset is not None or size > 16 * 1024 * 1024:
                    raise ValueError("invalid/oversized GLB JSON")
                document = json.loads(stream.read(size))
            else:
                if kind == 0x004E4942:
                    if binary_offset is not None or document is None:
                        raise ValueError("invalid GLB BIN chunk order/count")
                    binary_bytes, binary_offset = size, stream.tell()
                stream.seek(size, 1)
    if not isinstance(document, dict) or not document.get("meshes") or not binary_bytes:
        raise ValueError("GLB has no embedded mesh data")
    buffers = document.get("buffers", [])
    if len(buffers) != 1 or buffers[0].get("uri"):
        raise ValueError("GLB requires one embedded buffer")
    buffer_size = integer(buffers[0].get("byteLength"), "buffer length", 1)
    if buffer_size > binary_bytes or binary_bytes - buffer_size > 3:
        raise ValueError("GLB buffer is incomplete")
    for view in document.get("bufferViews", []):
        if view.get("buffer", 0) != 0:
            raise ValueError("GLB buffer view references an external buffer")
        start = integer(view.get("byteOffset", 0), "buffer view offset")
        length = integer(view.get("byteLength"), "buffer view length", 1)
        if start + length > buffer_size:
            raise ValueError("GLB buffer view is out of bounds")
    components = {5121: (1, "B"), 5123: (2, "H"), 5125: (4, "I"), 5126: (4, "f")}
    def accessor(index, position):
        value = item(document.get("accessors"), index, "accessor")
        if value.get("sparse") or value.get("normalized"):
            raise ValueError("sparse/normalized accessors need an expanded independent measurement")
        component = value.get("componentType")
        if component not in ((5126,) if position else (5121, 5123, 5125)) or value.get("type") != ("VEC3" if position else "SCALAR"):
            raise ValueError("invalid GLB position/index accessor type")
        view = item(document.get("bufferViews"), value.get("bufferView"), "buffer view")
        count = integer(value.get("count"), "accessor count", 1)
        width, code = components[component]
        element_size = width * (3 if position else 1)
        stride = integer(view.get("byteStride", element_size), "accessor stride", element_size)
        offset = integer(value.get("byteOffset", 0), "accessor offset")
        if stride % width or offset % width or ("byteStride" in view and stride > 252):
            raise ValueError("invalid GLB accessor alignment/stride")
        if offset + (count - 1) * stride + element_size > view["byteLength"]:
            raise ValueError("GLB accessor exceeds its buffer view")
        return count, binary_offset + view.get("byteOffset", 0) + offset, stride, code
    checked_positions, checked_indices = set(), set()
    def validate_values(index, position, vertex_count=None):
        count, start, stride, code = accessor(index, position)
        key = (index, vertex_count)
        checked = checked_positions if position else checked_indices
        if key in checked:
            return count
        fmt = struct.Struct("<" + code * (3 if position else 1))
        # Bounded batches avoid allocating the entire mesh index/vertex buffer.
        with path.open("rb") as stream:
            for first in range(0, count, 65536):
                batch = min(65536, count - first)
                stream.seek(start + first * stride)
                raw = stream.read((batch - 1) * stride + fmt.size)
                for i in range(batch):
                    values = fmt.unpack_from(raw, i * stride)
                    if position and not all(math.isfinite(x) for x in values):
                        raise ValueError("non-finite GLB vertex position")
                    if not position and values[0] >= vertex_count:
                        raise ValueError("GLB triangle index exceeds its vertex accessor")
        checked.add(key)
        return count
    scene = item(document.get("scenes"), document.get("scene", 0), "scene")
    visited = set()
    def count_node(index):
        if index in visited:
            raise ValueError("cyclic or repeated GLB scene node")
        node = item(document.get("nodes"), index, "node")
        visited.add(index)
        if "EXT_mesh_gpu_instancing" in node.get("extensions", {}):
            raise ValueError("instanced GLB needs an expanded independent measurement")
        count = 0
        if "mesh" in node:
            mesh = item(document["meshes"], node["mesh"], "mesh")
            for primitive in mesh["primitives"]:
                if primitive.get("mode", 4) != 4:
                    raise ValueError("non-triangle primitive needs explicit conversion before review")
                vertices = validate_values(primitive["attributes"]["POSITION"], True)
                size = validate_values(primitive["indices"], False, vertices) if "indices" in primitive else vertices
                if size % 3:
                    raise ValueError("invalid triangle index/vertex count")
                count += size // 3
        return count + sum(count_node(child) for child in node.get("children", []))
    triangles = sum(count_node(index) for index in scene.get("nodes", []))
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
        except (ValueError, OSError, TypeError, KeyError, IndexError, struct.error) as error:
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
    captured_paths, captured_pixels = set(), set()
    frame = manifest.get("coordinate_frame")
    require(frame in ("z_up_front_negative_y", "z_up_front_positive_x"), "explicit supported coordinate frame required")
    for entry in captures:
        try:
            path = local_file(root, entry)
            require(path not in captured_paths, "capture file reused for multiple views")
            captured_paths.add(path)
            dimensions, pixel_hash = png_info(path, require_variation=True)
            require(pixel_hash not in captured_pixels, "capture pixels reused for multiple views")
            captured_pixels.add(pixel_hash)
            width, height = dimensions
            require(width > 0 and height > 0, "empty capture dimensions")
            require(entry.get("source_sha256") == artifacts.get("glb", {}).get("sha256"), "capture is not bound to GLB")
            require(camera_matches(entry.get("camera_direction"), entry.get("view"), frame), "wrong capture camera direction")
        except (ValueError, OSError, TypeError, AttributeError, SyntaxError) as error:
            errors.append(f"capture: {error}")
    textures = manifest.get("pbr", {})
    require(PBR_CHANNELS <= textures.keys(), "baked PBR channels missing")
    for channel, entry in textures.items():
        try:
            path = local_file(root, entry)
            actual = list(png_size(path))
            require(actual == entry.get("dimensions"), f"{channel}: declared resolution differs from PNG")
            require(entry.get("source_sha256") == artifacts.get("glb", {}).get("sha256"), f"{channel}: bake is not bound to GLB")
        except (ValueError, OSError, TypeError, AttributeError, SyntaxError) as error:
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
    except (ValueError, OSError, TypeError, AttributeError, SyntaxError) as error:
        result = {"evidence_valid": False, "publication_ready": False, "errors": [str(error)]}
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if result["evidence_valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
