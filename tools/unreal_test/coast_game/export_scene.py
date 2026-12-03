"""Export an intact, grouped web derivative of the WORLDIFACT Blender coast."""
from pathlib import Path
import bpy
from mathutils import Matrix

root = Path(__file__).resolve().parent
stage = root / 'site' / 'coast-game'
source = root.parent / 'coastal-assets' / 'coastal-world.blend'
bpy.ops.wm.open_mainfile(filepath=str(source))
scene = bpy.context.scene
# All physical architecture, fasteners, grass and the original dune survive this export.
# The original still sea is superseded by a continuously animated surface and seabed.
for obj in list(scene.objects):
    if obj.type in {'CAMERA','LIGHT'} or obj.name.startswith(('Modeled low swell sea','Broken shore foam crest','Wet intertidal sand')):
        bpy.data.objects.remove(obj,do_unlink=True)
for obj in list(scene.objects):
    if obj.name.startswith('Sculpted dune'):
        mesh=obj.data
        uv = mesh.uv_layers.new(name='Metric beach')
        for loop in mesh.loops:
            point=obj.matrix_world @ mesh.vertices[loop.vertex_index].co
            uv.data[loop.index].uv=(point.x/30,point.y/30)
        mesh.uv_layers.active=uv
        uv.active_render=True
bpy.ops.object.select_all(action='SELECT')
bpy.context.view_layer.objects.active=next(iter(scene.objects))
bpy.ops.object.convert(target='MESH')
groups={}
for obj in list(scene.objects):
    key=obj.get('asset_group','site')
    if obj.name.startswith('Sculpted dune'): key='dune'
    if obj.name.startswith('Individual curved'):key='grass'
    if obj.name.startswith('Pavilion') or obj.name.startswith('Standing zinc'):key='pavilion'
    groups.setdefault(key,[]).append(obj)
for key,objects in groups.items():
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objects: obj.select_set(True)
    bpy.context.view_layer.objects.active=objects[0]
    if len(objects)>1:bpy.ops.object.join()
    obj=bpy.context.view_layer.objects.active
    obj.name=key
    # Flatten the local transform to metre coordinates, shared with game collision.
    obj.data.transform(obj.matrix_world);obj.matrix_world=Matrix.Identity(4)
    obj.data.update()
# Material surface values survive export. The browser supplies world-scale authored PBR
# texture maps, also for tiny machined parts with no authored local UV coordinates.
for mat in bpy.data.materials:
    if not mat.use_nodes:continue
    bs=next((n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED'),None)
    if not bs:continue
    for field in ('Base Color','Roughness','Normal','Metallic'):
        for link in list(bs.inputs[field].links):mat.node_tree.links.remove(link)
    if 'glass' in mat.name.lower(): bs.inputs['Transmission Weight'].default_value=0;bs.inputs['Roughness'].default_value=.12
bpy.ops.export_scene.gltf(filepath=str(stage/'coastal-site.glb'),export_format='GLB',export_apply=True,export_texcoords=True)
