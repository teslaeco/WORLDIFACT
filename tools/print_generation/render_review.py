"""Render a staged, exact remesh TEST with Blender CPU, without mesh changes."""
import json
from pathlib import Path
import sys
import tempfile

import bpy
import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.print_generation.review_outputs import read_glb, require, sha256


def render(directory):
    report = json.loads((directory / 'test-qa.json').read_text())
    require(report['kind'] == 'TEST' and report['printReady'] is False and report['sliceCompleted'] is False,
            'TEST_ONLY_RENDER_REQUIRED')
    source = directory / 'make.glb'
    data = read_glb(source, report['sourceGlbSha256'], report['sourceGlbBytes'],
                    include_images=True, verify_png=False)
    vertices, faces = data['vertices'], data['faces']
    # Proper inverse of the worker's native Z-up -> glTF Y-up rotation.
    xyz = np.column_stack((vertices[:, 0], -vertices[:, 2], vertices[:, 1])).astype(np.float32)
    low, high = xyz.min(axis=0), xyz.max(axis=0)
    height = float(high[2] - low[2])
    require(.01 <= height <= 2, 'NORMALIZED_TEST_HEIGHT_REQUIRED')
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    mesh = bpy.data.meshes.new('Exact preserved same-decoder TEST')
    mesh.vertices.add(len(xyz)); mesh.vertices.foreach_set('co', xyz.ravel())
    mesh.loops.add(faces.size); mesh.loops.foreach_set('vertex_index', faces.ravel())
    mesh.polygons.add(len(faces))
    mesh.polygons.foreach_set('loop_start', np.arange(0, faces.size, 3, dtype=np.int32))
    mesh.polygons.foreach_set('loop_total', np.full(len(faces), 3, dtype=np.int32))
    mesh.update()
    if 'NORMAL' in data:
        normal = data['NORMAL']
        normal = np.column_stack((normal[:, 0], -normal[:, 2], normal[:, 1]))
        mesh.polygons.foreach_set('use_smooth', np.ones(len(faces), dtype=bool))
        if hasattr(mesh, 'use_auto_smooth'):
            mesh.use_auto_smooth = True
        mesh.normals_split_custom_set_from_vertices(normal.tolist())
    if 'TEXCOORD_0' in data:
        uv = data['TEXCOORD_0'].copy()
        uv[:, 1] = 1 - uv[:, 1]  # glTF image origin is top-left; Blender UV is bottom-left.
        layer = mesh.uv_layers.new(name='Original glTF UV')
        layer.data.foreach_set('uv', uv[faces.ravel()].ravel())
    obj = bpy.data.objects.new('TEST / not a manufacturing model', mesh)
    bpy.context.collection.objects.link(obj)

    original = data['material']
    require(not original.get('extensions') and not original.get('normalTexture')
            and not original.get('emissiveTexture') and original.get('alphaMode', 'OPAQUE') == 'OPAQUE',
            'UNREVIEWED_MATERIAL_FEATURE')
    settings = original.get('pbrMetallicRoughness', {})
    material = bpy.data.materials.new('Original GLB metallic-roughness material')
    material.use_nodes = True
    material.use_backface_culling = not original.get('doubleSided', False)
    nodes, links = material.node_tree.nodes, material.node_tree.links
    bsdf = nodes.get('Principled BSDF')
    color = settings.get('baseColorFactor', [1, 1, 1, 1])
    bsdf.inputs['Base Color'].default_value = color
    bsdf.inputs['Metallic'].default_value = settings.get('metallicFactor', 1)
    bsdf.inputs['Roughness'].default_value = settings.get('roughnessFactor', 1)
    mesh.materials.append(material)

    with tempfile.TemporaryDirectory(prefix='exact-glb-textures-', dir=directory) as texture_dir:
        images = {}
        for image in data['images']:
            path = Path(texture_dir) / ('image-' + str(image['index']) + '.png')
            path.write_bytes(image['data'])
            decoded = bpy.data.images.load(str(path), check_existing=False)
            require(tuple(decoded.size) == (image['width'], image['height']), 'BLENDER_IMAGE_SIZE_MISMATCH')
            images[image['index']] = decoded

        def texture(field, noncolor=False):
            info = settings.get(field)
            if info is None:
                return None
            require(info.get('texCoord', 0) == 0 and not info.get('extensions') and 'TEXCOORD_0' in data,
                    'ORIGINAL_UV_REQUIRED')
            item = data['document']['textures'][info['index']]
            require(not item.get('extensions') and item['source'] in images, 'ORIGINAL_TEXTURE_REQUIRED')
            node = nodes.new('ShaderNodeTexImage')
            node.image = images[item['source']]
            node.image.colorspace_settings.name = 'Non-Color' if noncolor else 'sRGB'
            node.interpolation = 'Linear'
            node.extension = 'REPEAT'
            return node

        base = texture('baseColorTexture')
        if base:
            require(color == [1, 1, 1, 1], 'NONUNIT_TEXTURE_COLOR_FACTOR_UNSUPPORTED')
            links.new(base.outputs['Color'], bsdf.inputs['Base Color'])
        packed = texture('metallicRoughnessTexture', noncolor=True)
        if packed:
            require(settings.get('metallicFactor', 1) == 1 and settings.get('roughnessFactor', 1) == 1,
                    'NONUNIT_PACKED_MATERIAL_FACTOR_UNSUPPORTED')
            channels = nodes.new('ShaderNodeSeparateRGB')
            links.new(packed.outputs['Color'], channels.inputs[0])
            links.new(channels.outputs['G'], bsdf.inputs['Roughness'])
            links.new(channels.outputs['B'], bsdf.inputs['Metallic'])
        if not original.get('doubleSided', False):
            geometry = nodes.new('ShaderNodeNewGeometry')
            transparent = nodes.new('ShaderNodeBsdfTransparent')
            mix = nodes.new('ShaderNodeMixShader')
            links.new(geometry.outputs['Backfacing'], mix.inputs[0])
            links.new(bsdf.outputs['BSDF'], mix.inputs[1])
            links.new(transparent.outputs['BSDF'], mix.inputs[2])
            links.new(mix.outputs[0], nodes.get('Material Output').inputs['Surface'])

        scene = bpy.context.scene
        scene.render.engine = 'CYCLES'; scene.cycles.device = 'CPU'
        scene.cycles.samples = 48; scene.cycles.use_denoising = False
        scene.render.resolution_x = 768; scene.render.resolution_y = 960
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = 'PNG'
        scene.world.color = (.17, .17, .17)
        center = Vector((low + high) / 2)
        scale = height / .2037
        for position, power, size in [((.3, -.4, .5), 60, .4), ((-.3, -.1, .3), 40, .35), ((.1, .3, .45), 55, .3)]:
            light_data = bpy.data.lights.new('Inspection area', 'AREA')
            light_data.energy = power / 32 * scale**2; light_data.shape = 'DISK'; light_data.size = size * scale
            light = bpy.data.objects.new(light_data.name, light_data); scene.collection.objects.link(light)
            light.location = center + Vector(position) * scale
            light.rotation_euler = (center - light.location).to_track_quat('-Z', 'Y').to_euler()
        camera_data = bpy.data.cameras.new('TEST inspection camera')
        camera = bpy.data.objects.new(camera_data.name, camera_data); scene.collection.objects.link(camera)
        scene.camera = camera; camera_data.type = 'ORTHO'; camera_data.ortho_scale = height * 1.3
        files = []
        for name, direction in [('front', (0, -.6, .028)), ('three_quarter', (.38, -.5, .10)), ('back', (0, .6, .028))]:
            camera.location = center + Vector(direction) * scale
            camera.rotation_euler = (center - camera.location).to_track_quat('-Z', 'Y').to_euler()
            destination = directory / ('make_' + name + '.png')
            require(not destination.exists(), 'RENDER_OUTPUT_ALREADY_EXISTS')
            scene.render.filepath = str(destination)
            bpy.ops.render.render(write_still=True)
            files.append({'key': destination.name, 'bytes': destination.stat().st_size,
                          'sha256': sha256(destination), 'mime': 'image/png'})
    require(sha256(source) == report['sourceGlbSha256'], 'SOURCE_CHANGED_DURING_RENDER')
    receipt = {'schema': 'WORLDIFACT_EXACT_TEST_RENDER_V1', 'sourceGlbSha256': report['sourceGlbSha256'],
        'appearance': report['appearance'], 'variant': report['variant'], 'blenderVersion': bpy.app.version_string,
        'engine': 'CYCLES', 'device': 'CPU', 'samples': 48, 'denoising': False,
        'geometryRegenerated': False, 'geometryModified': False, 'sourceBytesUnchanged': True,
        'renderCompleted': True, 'printReady': False, 'physicalPrintVerified': False,
        'textureStatus': report['textureStatus'], 'matchesNeutralGeometry': report['matchesNeutralGeometry'],
        'files': files}
    (directory / 'visual-result.json').write_text(json.dumps(receipt, indent=2) + '\n')


if __name__ == '__main__':
    render(Path(sys.argv[sys.argv.index('--') + 1]))
