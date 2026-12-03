"""Create an editable georeferenced field scene, interop assets and a native oblique render."""
from pathlib import Path
import bpy, math
from mathutils import Vector
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'out';DCC=OUT/'DCC'
DCC.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(OUT/'Aletsch-2025.glb'))
obj=next(ob for ob in bpy.context.scene.objects if ob.type=='MESH')
obj['horizontal_crs']='EPSG:32632'
obj['vertical_datum']='EGM2008'
obj['centre_easting_m']=427800
obj['centre_northing_m']=5148200
obj['base_elevation_m']=2250
obj['vertical_exaggeration']=1.0
obj['origin_note']='x=east, y=north, z=height minus 2250 m. Satellite acquisition 2025-09-20T10:37:57.950Z; DSM is multi-year.'
obj.name='Aletsch | Sentinel-2B | 20 Sep 2025'
for i in bpy.data.images:
 if i.filepath or i.packed_file:
  if not i.packed_file:i.pack()
bpy.ops.object.select_all(action='DESELECT')
obj.select_set(True);bpy.context.view_layer.objects.active=obj
bpy.ops.export_scene.fbx(filepath=str(DCC/'Aletsch.fbx'),use_selection=True,axis_forward='-Z',axis_up='Y',global_scale=1.0,path_mode='COPY',embed_textures=True,add_leaf_bones=False)
sc=bpy.context.scene
sc.world=bpy.data.worlds.new('World');sc.world.use_nodes=True
bg=sc.world.node_tree.nodes.get('Background')
bg.inputs[0].default_value=(.16,.21,.24,1);bg.inputs[1].default_value=.70
sc.unit_settings.system='METRIC'
bpy.ops.object.light_add(type='SUN',location=(3000,-4500,7000))
sun=bpy.context.object;sun.name='Diffuse relief illumination';sun.rotation_euler=(math.radians(32),math.radians(-28),math.radians(-18));sun.data.energy=2.3;sun.data.angle=.09
bpy.ops.object.camera_add(location=(5600,-9000,9000))
cam=bpy.context.object;cam.name='Field inspection';cam.rotation_euler=(Vector((0,0,450))-cam.location).to_track_quat('-Z','Y').to_euler()
cam.data.type='ORTHO';cam.data.ortho_scale=15400;cam.data.clip_end=80000
sc.camera=cam;sc.view_settings.view_transform='Standard'
sc.render.resolution_x=1450;sc.render.resolution_y=950;sc.render.resolution_percentage=100
sc.render.engine='CYCLES';sc.cycles.samples=12;sc.cycles.use_denoising=False
sc.render.threads_mode='FIXED';sc.render.threads=3
sc.render.image_settings.file_format='PNG';sc.render.filepath=str(OUT/'Aletsch-render.png')
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(DCC/'Aletsch.blend'),compress=True)
bpy.ops.render.render(write_still=True)
