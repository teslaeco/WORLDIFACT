"""blender -b --python capture_blender.py -- MODEL.glb OUTPUT_DIR [RESOLUTION]

Imports the actual GLB without changing its geometry; renders ten review views.
Writes measurements and capture receipts, not an accepted model/Unreal receipt.
Run only in a dedicated Blender process. Output directory must not exist.
"""
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).parent))
from evidence import VIEWS, sha256

args = sys.argv[sys.argv.index("--") + 1:]
source = Path(args[0]).resolve()
out = Path(args[1]).resolve()
resolution = int(args[2]) if len(args) > 2 else 1024
if not source.is_file() or source.suffix.lower() != ".glb":
    raise ValueError("A real GLB is required")
if not 64 <= resolution <= 8192:
    raise ValueError("Capture resolution must be 64..8192; model geometry has no triangle ceiling")
out.mkdir(parents=True, exist_ok=False)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(source))
objects = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
if not objects:
    raise ValueError("GLB contains no mesh")
vertices = triangles = 0
corners = []
depsgraph = bpy.context.evaluated_depsgraph_get()
for obj in objects:
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    mesh.calc_loop_triangles()
    vertices += len(mesh.vertices)
    triangles += len(mesh.loop_triangles)
    corners.extend(evaluated.matrix_world @ Vector(corner) for corner in evaluated.bound_box)
    evaluated.to_mesh_clear()
low = Vector(tuple(min(c[i] for c in corners) for i in range(3)))
high = Vector(tuple(max(c[i] for c in corners) for i in range(3)))
center = (low + high) / 2
radius = max((high - low).length / 2, .001)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 32
scene.cycles.use_denoising = True
scene.render.resolution_x = scene.render.resolution_y = resolution
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.film_transparent = False
world = bpy.data.worlds.new("Review neutral world")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (.12, .12, .12, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = .7
scene.world = world
for i, direction in enumerate([(2, -3, 4), (-3, -1, 2), (1, 3, 1), (0, 0, -3)]):
    lamp_data = bpy.data.lights.new(f"Review softbox {i}", "AREA")
    lamp_data.energy = 600 * radius * radius
    lamp_data.shape = "DISK"
    lamp_data.size = 3 * radius
    lamp = bpy.data.objects.new(lamp_data.name, lamp_data)
    scene.collection.objects.link(lamp)
    lamp.location = center + Vector(direction).normalized() * radius * 4
    lamp.rotation_euler = (center - lamp.location).to_track_quat("-Z", "Y").to_euler()
camera_data = bpy.data.cameras.new("Ten-view review")
camera_data.type = "ORTHO"
camera_data.ortho_scale = radius * 2.3
camera_data.clip_start = max(radius * .001, .00001)
camera_data.clip_end = radius * 20
camera = bpy.data.objects.new(camera_data.name, camera_data)
scene.collection.objects.link(camera)
scene.camera = camera
digest = sha256(source)
captures = []
for name, direction in VIEWS.items():
    camera.location = center + Vector(direction).normalized() * radius * 4
    camera.rotation_euler = (center - camera.location).to_track_quat("-Z", "Y").to_euler()
    destination = out / (name + ".png")
    scene.render.filepath = str(destination)
    bpy.ops.render.render(write_still=True)
    captures.append({"view": name, "camera_direction": direction, "path": destination.name,
                     "bytes": destination.stat().st_size, "sha256": sha256(destination),
                     "source_sha256": digest, "dimensions": [resolution, resolution]})
report = {"schema": "worldifact-capture-receipt-v1", "blender_version": bpy.app.version_string, "coordinate_frame": "z_up_front_negative_y",
          "geometry": {"measurement_tool": "Blender", "source_sha256": digest, "vertices": vertices,
                       "triangles": triangles, "mesh_objects": len(objects), "decimated": False,
                       "bounds_min": list(low), "bounds_max": list(high)},
          "captures": captures, "visual_review": {"accepted": False}, "unreal_verified": False}
(out / "capture-receipt.json").write_text(json.dumps(report, indent=2))
print("WORLDIFACT_CAPTURE_COMPLETE " + str(out / "capture-receipt.json"))
