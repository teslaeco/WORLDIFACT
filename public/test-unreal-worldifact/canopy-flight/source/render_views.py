"""Re-import the exported GLB, photograph six axes/four diagonals, then detail crops."""
from pathlib import Path
from math import radians
import json,hashlib,bpy
from mathutils import Vector
HOME=Path(__file__).resolve().parents[1]
GLB=HOME/'models'/'ram-air-canopy'/'ram-air-canopy.glb';dest=HOME/'renders'/'ram-air-canopy'
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(GLB))
sc=bpy.context.scene;sc.render.engine='CYCLES';sc.cycles.samples=12;sc.cycles.use_denoising=False
sc.render.resolution_x=1152;sc.render.resolution_y=864;sc.render.resolution_percentage=100
sc.view_settings.view_transform='AgX';sc.view_settings.look='AgX - Medium High Contrast'
sc.world=bpy.data.worlds.new('Dawn photography with neutral studio backing');sc.world.use_nodes=True
world=sc.world.node_tree;n=world.nodes;L=world.links
env=n.new('ShaderNodeTexEnvironment');env.image=bpy.data.images.load(str(HOME/'sky'/'kloppenheim-01-dawn-4k.hdr'))
envbg=n.get('Background');L.new(env.outputs['Color'],envbg.inputs['Color']);envbg.inputs['Strength'].default_value=.44
back=n.new('ShaderNodeBackground');back.inputs['Color'].default_value=(.12,.144,.154,1)
path=n.new('ShaderNodeLightPath');mix=n.new('ShaderNodeMixShader');L.new(path.outputs['Is Camera Ray'],mix.inputs[0]);L.new(envbg.outputs[0],mix.inputs[1]);L.new(back.outputs[0],mix.inputs[2]);L.new(mix.outputs[0],n.get('World Output').inputs[0])
for loc,power,size in [((-4,5,14),1300,8),((5,-4,11),950,6),((0,3,2),480,5)]:
 bpy.ops.object.light_add(type='AREA',location=loc);o=bpy.context.object;o.data.energy=power;o.data.shape='DISK';o.data.size=size;o.rotation_euler=(Vector((0,0,5))-o.location).to_track_quat('-Z','Y').to_euler()
bpy.ops.object.camera_add();cam=bpy.context.object;cam.data.type='ORTHO';sc.camera=cam
# Eight bounding-box corners per mesh, transformed from its GLB instance.
points=[o.matrix_world@Vector(p) for o in sc.objects if o.type=='MESH' for p in o.bound_box]
center=sum((Vector((min(p[i] for p in points) if j==i else 0 for j in range(3)))+Vector((max(p[i] for p in points) if j==i else 0 for j in range(3))) for i in range(3)),Vector((0,0,0)))*.5
views={'front':(0,1,0),'back':(0,-1,0),'left':(-1,0,0),'right':(1,0,0),'top':(0,0,1),'bottom':(0,0,-1),
       'front-left':(-1,1,.60),'front-right':(1,1,.60),'back-left':(-1,-1,.60),'back-right':(1,-1,.60)}
records=[]
def render(name,vec,center,scale=None):
 vec=Vector(vec).normalized();cam.location=center+vec*20
 cam.rotation_euler=(-vec).to_track_quat('-Z','Y').to_euler()
 if abs(vec.z)>.999:
  cam.rotation_euler=(0,0,0) if vec.z>0 else (radians(180),0,0)
 q=cam.rotation_euler.to_quaternion().inverted()
 bounds=[q@(p-center) for p in points]
 if scale is None:
  w=max(v.x for v in bounds)-min(v.x for v in bounds);h=max(v.y for v in bounds)-min(v.y for v in bounds)
  cam.data.ortho_scale=1.12*max(w,h*sc.render.resolution_x/sc.render.resolution_y)
 else:cam.data.ortho_scale=scale
 sc.render.filepath=str(dest/(name+'.png'));bpy.ops.render.render(write_still=True)
 f=dest/(name+'.png');return {'view':name,'camera_direction_blender':list(vec),'file':f.name,'sha256':hashlib.sha256(f.read_bytes()).hexdigest(),'pixels':[1152,864]}
for name,vec in views.items():records.append(render(name,vec,center))
for name,vec,focus,scale in [('detail-ram-air-inlets',(.45,1,.20),(-.34,.34,7.13),2.5),('detail-riser-and-brake',(.7,1.1,.25),(.27,.17,1.45),.86)]:
 render(name,vec,Vector(focus),scale)
(HOME/'evidence'/'views.json').write_text(json.dumps({'glb_sha256':hashlib.sha256(GLB.read_bytes()).hexdigest(),'renderer':'Blender 4.3.2 Cycles. All images taken from re-imported master GLB.','views':records},indent=2))
