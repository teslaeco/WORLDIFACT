"""Actual Blender CPU export fixtures; not H100, robot, 8K or print certification.

Set BLENDER_BIN to the official Blender executable to enable these two tests.
An explicitly configured missing/broken Blender or dependency must fail, not skip.
Each fixture has a 180-second exporter deadline and an 8x8 embedded texture.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/runpod_worker"))
from engine import blender, EXPORT_CHECKPOINTS, H100_MAKE_CHECKPOINTS


def pilot_profile():
    return {"process": "FDM", "material": "PLA", "units": "mm", "heightMm": 200,
            "nozzleMm": .4, "lineWidthMm": .45, "layerHeightMm": .2,
            "minWallMm": 1.8, "minFeatureMm": 1.2, "clearanceMm": .3,
            "supportPolicy": "REVIEW_REQUIRED", "supplierAccepted": False}


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def glb_chunks(path):
    raw = path.read_bytes()
    magic, version, length = struct.unpack_from("<III", raw)
    if (magic, version, length) != (0x46546C67, 2, len(raw)):
        raise AssertionError("Invalid GLB header")
    chunks = {}
    offset = 12
    while offset < len(raw):
        size, kind = struct.unpack_from("<II", raw, offset)
        offset += 8
        chunks[kind] = raw[offset:offset + size]
        offset += size
    return json.loads(chunks[0x4E4F534A]), chunks[0x004E4942]


def glb_uvs(path):
    """Read stored glTF UV values, without an importer's own V convention."""
    import numpy as np
    document, binary = glb_chunks(path)
    layers = []
    for mesh in document["meshes"]:
        for primitive in mesh["primitives"]:
            accessor = document["accessors"][primitive["attributes"]["TEXCOORD_0"]]
            if accessor["componentType"] != 5126 or accessor["type"] != "VEC2":
                raise AssertionError("Fixture UVs must be float VEC2")
            view = document["bufferViews"][accessor["bufferView"]]
            offset = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
            layers.append(np.ndarray((accessor["count"], 2), dtype="<f4", buffer=binary,
                                     offset=offset, strides=(view.get("byteStride", 8), 4)).copy())
    # Blender can split vertices for normal/material/UV seams on export.
    return np.unique(np.round(np.concatenate(layers).astype(float), 6), axis=0)


def glb_world_vertices(path):
    import numpy as np
    import trimesh
    scene = trimesh.load_scene(str(path), process=False)
    parts = []
    for node in scene.graph.nodes_geometry:
        transform, name = scene.graph[node]
        parts.append(trimesh.transform_points(scene.geometry[name].vertices, transform))
    return np.concatenate(parts)


def stl_vertices(path):
    import numpy as np
    raw = path.read_bytes()
    count = struct.unpack_from("<I", raw, 80)[0]
    if len(raw) != 84 + 50 * count:
        raise AssertionError("Invalid binary STL size")
    record = np.dtype([("normal", "<f4", (3,)), ("vertices", "<f4", (3, 3)),
                       ("attributes", "<u2")])
    return np.frombuffer(raw, dtype=record, offset=84)["vertices"].reshape(-1, 3)


def three_mf_mesh(path):
    import numpy as np
    with zipfile.ZipFile(path) as archive:
        document = ET.fromstring(archive.read("3D/3dmodel.model"))
    if document.attrib.get("unit") != "millimeter":
        raise AssertionError("3MF must declare millimeter units")
    ns = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
    vertices = np.asarray([[float(vertex.attrib[axis]) for axis in "xyz"]
                           for vertex in document.findall(".//m:vertex", ns)])
    faces = np.asarray([[int(face.attrib[key]) for key in ("v1", "v2", "v3")]
                        for face in document.findall(".//m:triangle", ns)], dtype=int)
    return vertices, faces


def write_textured_fixture(path, *, open_large=False):
    """A tilted-top, off-origin box; no procedural robot replacement."""
    import numpy as np
    from PIL import Image
    import trimesh
    from trimesh.visual.material import PBRMaterial

    mesh = trimesh.creation.box(extents=(.8, 1, .9) if open_large else (.18, 1, .12))
    vertices = mesh.vertices.copy()
    vertices[:, 1] += .5
    top = vertices[:, 1] > .9
    vertices[top, 0] *= .8
    vertices[top, 2] *= .75
    vertices[top & (vertices[:, 0] > 0) & (vertices[:, 2] > 0), 1] = .9
    vertices += [.173, .321, -.089]
    mesh.vertices = vertices
    if open_large:
        # At 200 mm, this open model exceeds the explicit 128M voxel-cell
        # budget. The real exporter must retain all GAME evidence on refusal.
        mesh.update_faces(np.arange(len(mesh.faces)) != 0)
    if not open_large:
        # Real UV seams split every face's indices despite identical geometry.
        # MAKE must close its actual indexed topology, not just a QA copy.
        mesh.unmerge_vertices()
    v_coordinates = ([.08, .21, .32, .47, .59, .68, .83, .94] if open_large else
                     np.linspace(.08, .94, len(mesh.vertices)))
    uv = np.column_stack((np.linspace(.11, .89, len(mesh.vertices)), v_coordinates))
    pixels = np.zeros((8, 8, 3), dtype=np.uint8)
    pixels[:4] = [220, 35, 20]
    pixels[4:] = [20, 60, 220]
    pixels[::2, ::2] = [230, 195, 35]
    material = PBRMaterial(name="CPU fixture 8x8", baseColorTexture=Image.fromarray(pixels),
                           metallicFactor=.1, roughnessFactor=.55)
    mesh.visual = trimesh.visual.texture.TextureVisuals(uv=uv, material=material)
    path.write_bytes(trimesh.exchange.gltf.export_glb(trimesh.Scene(mesh)))


BLEND_INSPECTOR = r'''
import bpy, json, sys
from pathlib import Path
from mathutils import Vector
args = sys.argv[sys.argv.index('--') + 1:]
reports = {}
for filename in args[:-1]:
    with bpy.data.libraries.load(filename, link=False) as (old, loaded):
        source_scenes = list(old.scenes)
        source_objects = list(old.objects)
        loaded.scenes = old.scenes
    scenes = []
    for scene in loaded.scenes:
        meshes = [obj for obj in scene.objects if obj.type == 'MESH']
        points = [obj.matrix_world @ Vector(point) for obj in meshes for point in obj.bound_box]
        scenes.append({'name': scene.name,
            'objects': [{'name': obj.name, 'type': obj.type} for obj in scene.objects],
            'units': scene.unit_settings.system, 'scale': scene.unit_settings.scale_length,
            'display': scene.unit_settings.length_unit,
            'bounds': [[min(p[i] for p in points) for i in range(3)],
                       [max(p[i] for p in points) for i in range(3)]]})
    reports[Path(filename).name] = {'storedScenes': source_scenes,
        'storedObjects': source_objects, 'scenes': scenes}
Path(args[-1]).write_text(json.dumps(reports))
'''


@unittest.skipUnless("BLENDER_BIN" in os.environ, "Set BLENDER_BIN for real Blender CPU export fixtures")
class H100BlenderExport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.binary = Path(os.environ["BLENDER_BIN"])
        if not cls.binary.is_absolute() or not cls.binary.is_file():
            raise AssertionError("BLENDER_BIN was set but is not an absolute existing executable")
        # A configured image-build verification cannot silently skip missing deps.
        import numpy  # noqa: F401
        import trimesh  # noqa: F401
        from PIL import Image  # noqa: F401

    def export_fixture(self, directory, *, open_large=False):
        source = directory / "native.glb"
        write_textured_fixture(source, open_large=open_large)
        original_hash = sha256(source)
        out = directory / "exports"
        durable = directory / "preserved"
        durable.mkdir()
        calls = []

        def preserve(path):
            self.assertFalse((out / ".checkpoints" / (path.name + ".ack")).exists())
            shutil.copyfile(path, durable / path.name)
            self.assertEqual(sha256(path), sha256(durable / path.name))
            calls.append(path.name)

        blender(source, out, seconds=180, preserve=preserve,
                profile="h100_print", print_profile=pilot_profile())
        self.assertEqual(sha256(source), original_hash, "Native input GLB was modified")
        for name in calls:
            self.assertEqual(sha256(out / name), sha256(durable / name),
                             f"Checkpoint {name} changed after its persistence callback")
        qa = json.loads((out / "qa.json").read_text())
        print_qa = json.loads((out / "print-qa.json").read_text())
        self.assertEqual(qa["sourceSha256"], original_hash)
        self.assertEqual(print_qa["sourceSha256"], original_hash)
        self.assertEqual(qa["renderStatus"], "COMPLETE")
        for report in (qa, print_qa):
            for key in ("printReady", "supplierAccepted", "visualAccepted",
                        "slicerVerified", "physicalPrintVerified"):
                self.assertIs(report[key], False)
        make_names = H100_MAKE_CHECKPOINTS if print_qa["makeArtifactsExported"] else set()
        self.assertEqual(set(calls), EXPORT_CHECKPOINTS | {"print-qa.json"} | make_names)
        self.assertEqual(len(calls), len(set(calls)))
        self.assertLess(calls.index("game.glb"), calls.index("source.blend"))
        self.assertLess(calls.index("source.blend"), calls.index("print-qa.json"))
        self.assertLess(calls.index("source.blend"), calls.index("pbr_front.png"))
        self.assert_renders(out, qa)
        return source, out, print_qa

    def assert_renders(self, out, qa):
        import numpy as np
        from PIL import Image
        self.assertEqual(len(qa["views"]), 8)
        hashes = set()
        for name, evidence in qa["views"].items():
            path = out / (name + ".png")
            with Image.open(path) as image:
                self.assertEqual(image.format, "PNG")
                self.assertEqual(image.size, (768, 960))
                pixels = np.asarray(image.convert("RGB"))
                self.assertGreater(float(np.ptp(pixels.reshape(-1, 3), axis=0).max()), 20)
            actual = sha256(path)
            self.assertEqual(evidence["sha256"], actual)
            self.assertEqual(evidence["bytes"], path.stat().st_size)
            self.assertEqual(evidence["geometry"], "GAME")
            hashes.add(actual)
        self.assertEqual(len(hashes), 8, "Eight views must not be duplicated image files")

    def test_closed_asymmetric_textured_model_exports_consistent_make_group(self):
        import numpy as np
        from PIL import Image
        with tempfile.TemporaryDirectory(prefix="worldifact-blender-closed-") as temporary:
            directory = Path(temporary)
            source, out, report = self.export_fixture(directory)
            self.assertEqual(report["status"], "REVIEW_REQUIRED")
            self.assertIs(report["makeArtifactsExported"], True)
            self.assertIs(report["makeGeometry"]["topologyPassed"], True)
            self.assertIsNone(report["wallThickness"]["globalMinimumMm"])
            self.assertIs(report["wallThickness"]["exhaustive"], False)
            game = glb_world_vertices(out / "game.glb")
            self.assertAlmostEqual(float(np.ptp(game[:, 1])) * 1000, 200, delta=.0001)
            make = glb_world_vertices(out / "make.glb")
            # glTF Y-up meters -> Blender Z-up millimeter manufacturing axes.
            make_mm = make[:, [0, 2, 1]] * [1000, -1000, 1000]
            expected_bounds = np.asarray([make_mm.min(axis=0), make_mm.max(axis=0)])
            np.testing.assert_allclose([game.min(axis=0), game.max(axis=0)],
                                       [make.min(axis=0), make.max(axis=0)], atol=1e-7)
            mf_vertices, mf_faces = three_mf_mesh(out / "make.3mf")
            for manufactured in (stl_vertices(out / "make.stl"), mf_vertices):
                np.testing.assert_allclose([manufactured.min(axis=0), manufactured.max(axis=0)],
                                           expected_bounds, atol=.0001)
            indexed_edges = np.sort(np.concatenate((mf_faces[:, [0, 1]], mf_faces[:, [1, 2]],
                                                   mf_faces[:, [2, 0]])), axis=1)
            _, incidences = np.unique(indexed_edges, axis=0, return_counts=True)
            np.testing.assert_array_equal(incidences, np.full(len(incidences), 2))
            self.assertLess(len(mf_vertices), len(game), "MAKE must weld actual split seam indices")

            before_uv = glb_uvs(source)
            expected_uv = before_uv.copy()
            expected_uv[:, 1] = 1 - expected_uv[:, 1]
            expected_uv = np.unique(np.round(expected_uv, 6), axis=0)
            np.testing.assert_allclose(glb_uvs(out / "game.glb"), expected_uv, atol=2e-6)
            self.assertFalse(np.allclose(before_uv, expected_uv), "UV fixture must detect a missed flip")
            document, binary = glb_chunks(out / "game.glb")
            self.assertTrue(document.get("images"))
            for image in document["images"]:
                view = document["bufferViews"][image["bufferView"]]
                offset = view.get("byteOffset", 0)
                with Image.open(io.BytesIO(binary[offset:offset + view["byteLength"]])) as pixels:
                    self.assertEqual(pixels.size, (8, 8), "This fixture intentionally provides no 8K evidence")

            script = directory / "inspect_blend.py"
            script.write_text(BLEND_INSPECTOR)
            inspection = directory / "blend-inspection.json"
            command = [str(self.binary), "--background", "--factory-startup", "--disable-autoexec",
                       "--python-exit-code", "3", "--threads", "2", "--python", str(script), "--",
                       str(out / "make.blend"), str(out / "source.blend"), str(inspection)]
            completed = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                       timeout=30, text=True)
            self.assertEqual(completed.returncode, 0, completed.stdout[-5000:])
            blend = json.loads(inspection.read_text())
            make_scene = blend["make.blend"]
            self.assertEqual(make_scene["storedScenes"], ["WORLDIFACT MAKE experimental candidate"])
            self.assertEqual(len(make_scene["storedObjects"]), 1)
            self.assertEqual(len(make_scene["scenes"][0]["objects"]), 1)
            self.assertEqual(make_scene["scenes"][0]["objects"][0]["type"], "MESH")
            self.assertEqual(make_scene["scenes"][0]["display"], "MILLIMETERS")
            self.assertEqual(make_scene["scenes"][0]["scale"], 1)
            np.testing.assert_allclose(np.asarray(make_scene["scenes"][0]["bounds"]) * 1000,
                                       expected_bounds, atol=.0001)
            self.assertFalse(any("MAKE" in name for name in blend["source.blend"]["storedObjects"]))

    def test_open_mesh_resource_refusal_keeps_game_source_and_all_render_evidence(self):
        with tempfile.TemporaryDirectory(prefix="worldifact-blender-open-") as temporary:
            _, out, report = self.export_fixture(Path(temporary), open_large=True)
            self.assertIs(report["gameGeometry"]["topologyPassed"], False)
            self.assertEqual(report["status"], "REFUSED")
            self.assertIs(report["makeArtifactsExported"], False)
            self.assertEqual(report["refusalReason"], "VOXEL_RESOURCE_LIMIT")
            self.assertFalse(H100_MAKE_CHECKPOINTS.intersection(path.name for path in out.iterdir()))


if __name__ == "__main__":
    unittest.main()
