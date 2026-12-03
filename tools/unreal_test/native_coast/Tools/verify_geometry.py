"""Verify all geometry assets in the distributed project with the Python standard library."""
import hashlib
import json
import math
import struct
from pathlib import Path

GEOMETRY = Path(__file__).resolve().parents[1] / "Content" / "Geometry"
EXPECTED = {"Coast": 645054, "Coupe": 108908, "Shuttle": 179880}


def check_record(record):
    model = record["id"]
    raw = (GEOMETRY / (model + ".wfc")).read_bytes()
    if hashlib.sha256(raw).hexdigest() != record["packed_sha256"]:
        raise ValueError(f"{model}: checksum mismatch")
    offset = 0

    def take(size):
        nonlocal offset
        end = offset + size
        if end > len(raw):
            raise ValueError(f"{model}: truncated asset")
        chunk = memoryview(raw)[offset:end]
        offset = end
        return chunk

    def uint():
        return struct.unpack("<I", take(4))[0]

    def string():
        return bytes(take(uint())).decode("utf-8")

    if bytes(take(4)) != b"WFC2":
        raise ValueError(f"{model}: wrong file type")
    materials = uint()
    for _ in range(materials):
        string()
        values = struct.unpack("<9f", take(36))
        if not all(map(math.isfinite, values)):
            raise ValueError(f"{model}: invalid material")
    sections = uint()
    triangles = 0
    for _ in range(sections):
        name = string()
        material, x, y, z, vertices, indices = struct.unpack("<I3fII", take(24))
        if not name or material >= materials or indices % 3 or not all(map(math.isfinite, (x, y, z))):
            raise ValueError(f"{model}: invalid section header")
        for vertex in struct.iter_unpack("<8f", take(32 * vertices)):
            normal_squared = sum(value * value for value in vertex[3:6])
            if not all(map(math.isfinite, vertex)) or not 0.97 <= normal_squared <= 1.03:
                raise ValueError(f"{model}: invalid vertex in {name}")
        if any(i >= vertices for (i,) in struct.iter_unpack("<I", take(4 * indices))):
            raise ValueError(f"{model}: out-of-range index in {name}")
        triangles += indices // 3
    if offset != len(raw) or sections != record["sections"] or triangles != EXPECTED[model] or triangles != record["triangles"]:
        raise ValueError(f"{model}: geometry count mismatch")
    return triangles


if __name__ == "__main__":
    records = json.loads((GEOMETRY / "geometry.json").read_text())
    if sorted(item["id"] for item in records) != sorted(EXPECTED):
        raise ValueError("Expected the coast, coupe and shuttle exactly once")
    for item in records:
        print(f'{item["id"]}: {check_record(item):,} triangles, {item["sections"]} sections, SHA-256 verified')
