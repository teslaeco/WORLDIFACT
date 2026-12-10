"""Blender background QA: import the actual delivered GLBs, inspect and render identical cameras."""
import json
from pathlib import Path
import tempfile

import bpy
from PIL import Image, ImageDraw, ImageFont
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / "public/experiments/lighthouse/terrain"
MODELS = ["andes-native-32b", "andes-adapted-32b", "andes-dsm"]

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.world = bpy.data.worlds.new("Sky")
scene.world.use_nodes = True
background = scene.world.node_tree.nodes.get("Background")
background.inputs["Color"].default_value = (0.32, 0.37, 0.45, 1)
background.inputs["Strength"].default_value = 0.8
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 8
scene.cycles.use_denoising = False
scene.render.film_transparent = True
scene.render.resolution_x = 420
scene.render.resolution_y = 350
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.view_settings.view_transform = "Standard"

bpy.ops.object.camera_add(location=(950, -1500, 1100))
camera = bpy.context.object
camera.data.type = "ORTHO"
camera.data.ortho_scale = 1280
camera.data.clip_end = 10000
camera.rotation_euler = (Vector((0, 0, 0)) - camera.location).to_track_quat("-Z", "Y").to_euler()
scene.camera = camera
bpy.ops.object.light_add(type="SUN", location=(-1200, -900, 2400))
light = bpy.context.object
light.data.energy = 2.2
light.rotation_euler = (-light.location).to_track_quat("-Z", "Y").to_euler()

report = {"importer": "Blender " + bpy.app.version_string, "renderer": "Cycles CPU",
          "view": "Identical orthographic camera with fixed position, scale and lighting for all three models",
          "files": {}}
with tempfile.TemporaryDirectory() as temporary:
    panels = []
    for stem in MODELS:
        existing = set(scene.objects)
        bpy.ops.import_scene.gltf(filepath=str(FOLDER / (stem + ".glb")))
        imported = set(scene.objects) - existing
        objects = [obj for obj in imported if obj.type == "MESH"]
        assert len(objects) == 1
        mesh = objects[0].data
        mesh.calc_loop_triangles()
        assert len(mesh.vertices) == 16 and len(mesh.loop_triangles) == 18
        assert min(poly.normal.z for poly in mesh.polygons) > 0
        assert max(abs(1 - poly.normal.length) for poly in mesh.polygons) < 1e-5
        uvs = mesh.uv_layers.active.data
        assert len(uvs) == 54
        assert all(0 <= coord <= 1 for loop in uvs for coord in loop.uv)
        assert len(mesh.materials) == 1
        textures = [node for node in mesh.materials[0].node_tree.nodes if node.type == "TEX_IMAGE"]
        assert len(textures) == 1 and tuple(textures[0].image.size) == (32, 32)
        assert textures[0].image.packed_file and textures[0].outputs["Color"].is_linked
        panel = Path(temporary) / (stem + ".png")
        scene.render.filepath = str(panel)
        bpy.ops.render.render(write_still=True)
        panels.append(panel)
        report["files"][stem + ".glb"] = {
            "vertices": len(mesh.vertices), "triangles": len(mesh.loop_triangles),
            "upward_faces": sum(p.normal.z > 0 for p in mesh.polygons), "uv_loops": len(uvs),
            "materials": len(mesh.materials), "packed_color_image": list(textures[0].image.size),
            "bounds_xyz_m": list(objects[0].dimensions),
        }
        for obj in imported:
            bpy.data.objects.remove(obj, do_unlink=True)

    canvas = Image.new("RGB", (1260, 410), "#151b24")
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default(size=20)
    labels = ["Native 32B", "Calibrated 32B", "DSM reference"]
    for index, (filename, label) in enumerate(zip(panels, labels, strict=True)):
        with Image.open(filename) as panel:
            alpha = panel.getchannel("A")
            assert alpha.getextrema() == (0, 255)
            canvas.paste(panel, (index * 420, 10), alpha)
        draw.text((index * 420 + 210, 376), label, anchor="mm", fill="#e8ecf1", font=font)
    canvas.save(FOLDER / "comparison.png")

(FOLDER / "blender-check.json").write_text(json.dumps(report, indent=2) + "\n")
