"""Render the exact candidate in Blender CPU; no denoising or model generation."""
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.print_cpu.neutral_glb import read_neutral

root = Path(sys.argv[sys.argv.index('--') + 1])
report = json.loads((root / 'repair-qa.json').read_text())
identity = next(item for item in report['files'] if item['name'] == 'make.glb')
vertices, indices = read_neutral(root / 'make.glb', identity['sha256'], report['triangles'])
low, high = vertices.min(axis=0), vertices.max(axis=0)
height = float(high[2] - low[2])
assert .15 <= height <= .25
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
mesh = bpy.data.meshes.new('Exact source-bound MAKE candidate')
mesh.vertices.add(len(vertices))
mesh.vertices.foreach_set('co', vertices.ravel())
mesh.loops.add(len(indices))
mesh.loops.foreach_set('vertex_index', indices)
mesh.polygons.add(len(indices) // 3)
mesh.polygons.foreach_set('loop_start', np.arange(0, len(indices), 3, dtype=np.int32))
mesh.polygons.foreach_set('loop_total', np.full(len(indices) // 3, 3, dtype=np.int32))
mesh.update()
obj = bpy.data.objects.new('MAKE / assessment only', mesh)
bpy.context.collection.objects.link(obj)
del vertices, indices
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.length_unit = 'MILLIMETERS'
material = bpy.data.materials.new('Neutral structural inspection')
material.use_nodes = True
bsdf = material.node_tree.nodes.get('Principled BSDF')
bsdf.inputs['Base Color'].default_value = (.48, .52, .56, 1)
bsdf.inputs['Roughness'].default_value = .65
mesh.materials.append(material)
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 64
scene.cycles.use_denoising = False
scene.render.resolution_x = 768
scene.render.resolution_y = 960
scene.render.resolution_percentage = 100
scene.world.color = (.17, .17, .17)
center = Vector(((float(low[0]) + float(high[0])) / 2, (float(low[1]) + float(high[1])) / 2, (float(low[2]) + float(high[2])) / 2))
scale = height / .2037
for position, power, size in [((.3, -.4, .5), 60, .4), ((-.3, -.1, .3), 40, .35), ((.1, .3, .45), 55, .3)]:
    data = bpy.data.lights.new('Inspection area', 'AREA')
    data.energy = power / 32 * scale**2
    data.shape = 'DISK'
    data.size = size * scale
    light = bpy.data.objects.new(data.name, data)
    scene.collection.objects.link(light)
    light.location = Vector(position) * scale
    light.rotation_euler = (center - light.location).to_track_quat('-Z', 'Y').to_euler()
data = bpy.data.cameras.new('Inspection camera')
camera = bpy.data.objects.new(data.name, data)
scene.collection.objects.link(camera)
scene.camera = camera
data.type = 'ORTHO'
data.ortho_scale = height * 1.3
camera.location = center + Vector((.38, -.5, .10)) * scale
camera.rotation_euler = (center - camera.location).to_track_quat('-Z', 'Y').to_euler()
bpy.ops.wm.save_as_mainfile(filepath=str(root / 'make.blend'), compress=True)
views = [('front', (0, -.6, .028)), ('three_quarter', (.38, -.5, .10)), ('back', (0, .6, .028))]
for name, direction in views:
    camera.location = center + Vector(direction) * scale
    camera.rotation_euler = (center - camera.location).to_track_quat('-Z', 'Y').to_euler()
    scene.render.filepath = str(root / ('make_' + name + '.png'))
    bpy.ops.render.render(write_still=True)
assert hashlib.sha256((root / 'make.glb').read_bytes()).hexdigest() == identity['sha256']
(root / 'render-qa.json').write_text(json.dumps({
    'blenderVersion': bpy.app.version_string, 'engine': 'CYCLES', 'device': 'CPU', 'samples': 64,
    'denoising': False, 'sourceGlbSha256': identity['sha256'], 'triangles': report['triangles'],
    'geometryRegenerated': False, 'geometryModified': False, 'renderCompleted': True,
    'renders': ['make_' + view + '.png' for view, _ in views], 'printReady': False,
}, indent=2) + '\n')
