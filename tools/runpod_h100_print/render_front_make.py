"""Blender CPU rendering of the actual neutral MAKE; no geometry regeneration."""
import bpy,json,sys,math,struct,hashlib
import numpy as np
from pathlib import Path
from mathutils import Vector
args=sys.argv[sys.argv.index('--')+1:];root=Path(args[0])
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
# Exact pinned neutral GLB: direct buffer import avoids optional glTF add-ons.
raw=(root/'make.glb').read_bytes()
assert hashlib.sha256(raw).hexdigest()=='ef64bafccecdb0c148b4cb056784ed68b168d8845e0685bb63d268679046829c'
assert struct.unpack_from('<III',raw)==(0x46546c67,2,len(raw))
n,kind=struct.unpack_from('<II',raw,12);assert kind==0x4e4f534a
doc=json.loads(raw[20:20+n]);bn,bkind=struct.unpack_from('<II',raw,20+n);assert bkind==0x004e4942
binary=memoryview(raw)[28+n:28+n+bn]
primitive=doc['meshes'][0]['primitives'][0]
assert len(doc['meshes'])==1 and primitive['mode']==4
assert all(not any(k in node for k in ('matrix','translation','rotation','scale')) for node in doc['nodes'])
def accessor(index,dtype,components):
 a=doc['accessors'][index];v=doc['bufferViews'][a['bufferView']]
 assert 'sparse' not in a and 'byteStride' not in v and v['buffer']==0
 return np.frombuffer(binary,dtype=dtype,count=a['count']*components,offset=v.get('byteOffset',0)+a.get('byteOffset',0)).reshape((-1,components))
v=accessor(primitive['attributes']['POSITION'],'<f4',3)
f=accessor(primitive['indices'],'<u4',1).ravel()
assert len(v)==894400 and len(f)==1788844*3
coords=np.column_stack((v[:,0],-v[:,2],v[:,1])).astype(np.float32)
mesh=bpy.data.meshes.new('Exact final MAKE');mesh.vertices.add(len(v));mesh.vertices.foreach_set('co',coords.ravel())
mesh.loops.add(len(f));mesh.loops.foreach_set('vertex_index',f.astype(np.int32))
mesh.polygons.add(len(f)//3);mesh.polygons.foreach_set('loop_start',np.arange(0,len(f),3,dtype=np.int32));mesh.polygons.foreach_set('loop_total',np.full(len(f)//3,3,dtype=np.int32));mesh.update()
obj=bpy.data.objects.new('MAKE 203.70 mm',mesh);bpy.context.collection.objects.link(obj)
del coords,v,f,binary,raw
scene=bpy.context.scene;scene.unit_settings.system='METRIC';scene.unit_settings.length_unit='MILLIMETERS'
meshes=[o for o in scene.objects if o.type=='MESH']
assert meshes
material=bpy.data.materials.new('Neutral MAKE inspection');material.diffuse_color=(.48,.52,.56,1);material.use_nodes=True
bsdf=material.node_tree.nodes.get('Principled BSDF');bsdf.inputs['Base Color'].default_value=(.48,.52,.56,1);bsdf.inputs['Roughness'].default_value=.65
for o in meshes:o.data.materials.clear();o.data.materials.append(material)
scene.render.engine='CYCLES';scene.cycles.device='CPU';scene.cycles.samples=64;scene.cycles.use_denoising=False
scene.render.resolution_x=768;scene.render.resolution_y=960;scene.render.resolution_percentage=100
scene.world.color=(.17,.17,.17)
for position,power,size in [((.3,-.4,.5),60,.4),((-.3,-.1,.3),40,.35),((.1,.3,.45),55,.3)]:
 d=bpy.data.lights.new('Inspection area','AREA');d.energy=power/32;d.shape='DISK';d.size=size
 o=bpy.data.objects.new(d.name,d);scene.collection.objects.link(o);o.location=position;o.rotation_euler=(Vector((0,0,.1))-o.location).to_track_quat('-Z','Y').to_euler()
d=bpy.data.cameras.new('MAKE inspection camera');cam=bpy.data.objects.new(d.name,d);scene.collection.objects.link(cam);scene.camera=cam;d.type='ORTHO';d.ortho_scale=.265
cam.location=(.38,-.5,.20);cam.rotation_euler=(Vector((0,0,.102))-cam.location).to_track_quat('-Z','Y').to_euler()
bpy.ops.wm.save_as_mainfile(filepath=str(root/'make.blend'),compress=True)
for name,position in [('front',(0,-.6,.13)),('three_quarter',(.38,-.5,.20)),('back',(0,.6,.13))]:
 cam.location=position;cam.rotation_euler=(Vector((0,0,.102))-cam.location).to_track_quat('-Z','Y').to_euler()
 scene.render.filepath=str(root/('make_'+name+'.png'));bpy.ops.render.render(write_still=True)
(root/'render-qa.json').write_text(json.dumps({'blenderVersion':bpy.app.version_string,'geometryModified':False,'renders':['make_front.png','make_three_quarter.png','make_back.png'],'printReady':False},indent=2)+'\n')
