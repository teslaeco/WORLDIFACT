"""Rebuild the four-model comparison from the downloadable GLBs.

blender -b -t 2 --python-exit-code 1 -P scripts/experiments/render_hull_views.py
"""

from math import cos, radians, sin
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy
from mathutils import Matrix, Vector
from PIL import Image, ImageDraw, ImageFont


SITE = Path(__file__).resolve().parents[2] / 'public/experiments/lighthouse'
MODELS = [
    ('Reference', 'Authored GLB', 'inputs/reference.glb'),
    ('Render pair', 'Visual hull', 'exports/lighthouse-render-hull.glb'),
    ('Sketch pair', 'Visual hull', 'exports/lighthouse-sketch-hull.glb'),
    ('Video frames', 'Visual hull', 'exports/lighthouse-video-hull.glb'),
]
VIEWS = [('Front', 0, 0), ('Right side', 90, 0), ('Rear three-quarter', 145, 15)]
TILE = 264
LABEL = 174
HEADER = 60
GAP = 3


def load_and_fit(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path))
    scene = bpy.context.scene
    points = [obj.matrix_world @ vertex.co for obj in scene.objects if obj.type == 'MESH'
              for vertex in obj.data.vertices]
    low = Vector([min(p[axis] for p in points) for axis in range(3)])
    high = Vector([max(p[axis] for p in points) for axis in range(3)])
    # Equal upright height, shared scale on all three axes and one center per file.
    transform = Matrix.Scale(1 / (high.z - low.z), 4) @ Matrix.Translation(-(high + low) / 2)
    for obj in scene.objects:
        if obj.parent is None:
            obj.matrix_world = transform @ obj.matrix_world

    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 12
    scene.cycles.seed = 23
    scene.cycles.use_denoising = False
    scene.render.resolution_x = scene.render.resolution_y = TILE
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    scene.world = bpy.data.worlds.new('Studio sky')
    scene.world.use_nodes = True
    scene.world.node_tree.nodes['Background'].inputs['Color'].default_value = (.86, .91, 1, 1)
    scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = .85
    bpy.ops.object.light_add(type='AREA', location=(-1.8, -2.2, 3))
    light = bpy.context.object
    light.data.energy = 160
    light.data.size = 2.4
    light.rotation_euler = (-light.location).to_track_quat('-Z', 'Y').to_euler()
    bpy.ops.object.camera_add()
    scene.camera = bpy.context.object
    scene.camera.data.type = 'ORTHO'
    scene.camera.data.ortho_scale = 1.24
    return scene


def render_view(scene, azimuth, elevation, path):
    a, e = radians(azimuth), radians(elevation)
    camera = scene.camera
    camera.location = (3 * sin(a) * cos(e), -3 * cos(a) * cos(e), 3 * sin(e))
    camera.rotation_euler = (-camera.location).to_track_quat('-Z', 'Y').to_euler()
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def main():
    sheet = Image.new('RGB', (LABEL + len(VIEWS) * (TILE + GAP), HEADER + len(MODELS) * (TILE + GAP)), '#ffffff')
    draw = ImageDraw.Draw(sheet)
    heading = ImageFont.truetype('DejaVuSans-Bold.ttf', 20)
    caption = ImageFont.truetype('DejaVuSans.ttf', 15)
    for column, (view, azimuth, elevation) in enumerate(VIEWS):
        x = LABEL + column * (TILE + GAP) + TILE / 2
        draw.text((x, 6), view, font=heading, fill='#1a302f', anchor='mt')
        draw.text((x, 33), f'{azimuth}° azimuth  ·  {elevation}° elevation', font=caption,
                  fill='#405955', anchor='mt')

    with TemporaryDirectory() as temporary:
        for row, (name, kind, path) in enumerate(MODELS):
            scene = load_and_fit(SITE / path)
            y = HEADER + row * (TILE + GAP)
            draw.text((9, y + TILE // 2 - 16), name, font=heading, fill='#1a302f')
            draw.text((10, y + TILE // 2 + 11), kind, font=caption, fill='#405955')
            for column, (_, azimuth, elevation) in enumerate(VIEWS):
                image_path = Path(temporary) / f'{row}-{column}.png'
                render_view(scene, azimuth, elevation, image_path)
                tile = Image.new('RGB', (TILE, TILE), '#e4e9e7')
                with Image.open(image_path) as render:
                    tile.paste(render, mask=render.getchannel('A'))
                sheet.paste(tile, (LABEL + column * (TILE + GAP), y))
    sheet.save(SITE / 'qa/blender-hull-views.webp', quality=91, method=6)


if __name__ == '__main__':
    main()
