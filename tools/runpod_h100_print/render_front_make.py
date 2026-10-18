"""Blender CPU rendering of the actual neutral MAKE; no geometry regeneration."""
import bpy,json,sys,math
from pathlib import Path
from mathutils import Vector
args=sys.argv[sys.argv.index('--')+1:];root=Path(args[0])
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
bpy.ops.import_scene.gltf(filepath=str(root/'make.glb'))
scene=bpy.context.scene;scene.unit_settings.system='METRIC';scene.unit_settings.length_unit='MILLIMETERS'
meshes=[o for o in scene.objects if o.type=='MESH']
assert meshes
material=bpy.data.materials.new('Neutral MAKE inspection');material.diffuse_color=(.48,.52,.56,1);material.use_nodes=True
bsdf=material.node_tree.nodes.get('Principled BSDF');bsdf.inputs['Base Color'].default_value=(.48,.52,.56,1);bsdf.inputs['Roughness'].default_value=.65
for o in meshes:o.data.materials.clear();o.data.materials.append(material)
scene.render.engine='CYCLES';scene.cycles.device='CPU';scene.cycles.samples=16;scene.cycles.use_denoising=True
scene.render.resolution_x=768;scene.render.resolution_y=960;scene.render.resolution_percentage=100
scene.world.color=(.17,.17,.17)
for position,power,size in [((.3,-.4,.5),60,.4),((-.3,-.1,.3),40,.35),((.1,.3,.45),55,.3)]:
 d=bpy.data.lights.new('Inspection area','AREA');d.energy=power;d.shape='DISK';d.size=size
 o=bpy.data.objects.new(d.name,d);scene.collection.objects.link(o);o.location=position;o.rotation_euler=(Vector((0,0,.1))-o.location).to_track_quat('-Z','Y').to_euler()
d=bpy.data.cameras.new('MAKE inspection camera');cam=bpy.data.objects.new(d.name,d);scene.collection.objects.link(cam);scene.camera=cam;d.type='ORTHO';d.ortho_scale=.265
bpy.ops.wm.save_as_mainfile(filepath=str(root/'make.blend'),compress=True)
for name,position in [('front',(0,-.6,.13)),('three_quarter',(.38,-.5,.20)),('back',(0,.6,.13))]:
 cam.location=position;cam.rotation_euler=(Vector((0,0,.102))-cam.location).to_track_quat('-Z','Y').to_euler()
 scene.render.filepath=str(root/('make_'+name+'.png'));bpy.ops.render.render(write_still=True)
(root/'render-qa.json').write_text(json.dumps({'blenderVersion':bpy.app.version_string,'geometryModified':False,'renders':['make_front.png','make_three_quarter.png','make_back.png'],'printReady':False},indent=2)+'\n')
