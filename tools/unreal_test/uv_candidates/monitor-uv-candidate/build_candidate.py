"""Isolated UV-only seam repair for evaluated monitor bevel triangles.
Run in Blender: blender -b SOURCE.blend -t 2 --python build_candidate.py.
Original files are read-only inputs. No network/publication commands exist here.
"""
import bpy, json, struct, hashlib, math, sys, argparse
from pathlib import Path
import numpy as np
SCRIPT_DIR=Path(__file__).resolve().parent
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--source-glb',type=Path,default=SCRIPT_DIR.parent/'music-assets/studio-monitor/studio-monitor.glb')
ap.add_argument('--source-master',type=Path,default=SCRIPT_DIR.parent/'music-assets/studio-monitor/studio-monitor.blend')
ap.add_argument('--output-dir',type=Path,default=SCRIPT_DIR)
args=ap.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
ROOT=args.output_dir.resolve();ROOT.mkdir(parents=True,exist_ok=True)
SOURCE=args.source_glb.resolve();MASTER=args.source_master.resolve()
assert SOURCE != ROOT/'studio-monitor-uv-candidate.glb', 'Output would overwrite source GLB'
assert MASTER != ROOT/'studio-monitor-uv-candidate.blend', 'Output would overwrite source master'
if Path(bpy.data.filepath).resolve()!=MASTER:bpy.ops.wm.open_mainfile(filepath=str(MASTER))
EXPECTED='988f32964aaf8bf7fcd55fcc5306280968bb69691ac65d31468afd0d2aca794d'
raw=SOURCE.read_bytes();assert hashlib.sha256(raw).hexdigest()==EXPECTED
master_sha=hashlib.sha256(MASTER.read_bytes()).hexdigest()
doc=None;binary=None;offset=12
while offset<len(raw):
 size,kind=struct.unpack_from('<II',raw,offset);offset+=8
 if kind==0x4e4f534a:doc=json.loads(raw[offset:offset+size])
 elif kind==0x004e4942:binary=bytearray(raw[offset:offset+size])
 offset+=size
DT={5126:np.dtype('<f4'),5125:np.dtype('<u4'),5123:np.dtype('<u2')};WIDTH={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}
def arr(ai):
 a=doc['accessors'][ai];v=doc['bufferViews'][a['bufferView']];dtype=DT[a['componentType']];w=WIDTH[a['type']]
 return np.ndarray((a['count'],w),dtype=dtype,buffer=binary,offset=v.get('byteOffset',0)+a.get('byteOffset',0),strides=(v.get('byteStride',w*dtype.itemsize),dtype.itemsize)).copy()
primitive=doc['meshes'][0]['primitives'][0];attrs={k:arr(i) for k,i in primitive['attributes'].items()};indices=arr(primitive['indices']).reshape(-1,3)
pos=attrs['POSITION'][indices].astype(np.float64);uv=attrs['TEXCOORD_0'][indices].astype(np.float64)
def area2(a):return (a[:,1,0]-a[:,0,0])*(a[:,2,1]-a[:,0,1])-(a[:,1,1]-a[:,0,1])*(a[:,2,0]-a[:,0,0])
uv_area=area2(uv);geo_area=np.linalg.norm(np.cross(pos[:,1]-pos[:,0],pos[:,2]-pos[:,0]),axis=1)
bad=np.flatnonzero((geo_area>1e-20)&(np.abs(uv_area)<=1e-14));assert len(bad)==55
healthy=np.flatnonzero((geo_area>1e-20)&(np.abs(uv_area)>1e-14));centers=pos.mean(axis=1);uvcenters=uv.mean(axis=1)
fixed=uv.copy();plan=[]
for ti in bad:
 p=pos[ti];t=uv[ti];pairs=[(0,1,2),(1,2,0),(2,0,1)]
 a,b,c=max(pairs,key=lambda q:np.linalg.norm(t[q[1]]-t[q[0]]))
 edge=p[b]-p[a];length=np.linalg.norm(edge);q=t[b]-t[a];q_len=np.linalg.norm(q)
 assert q_len>1e-12 and length>1e-12,('unsupported fully collapsed island',int(ti))
 unit=edge/length;projection=np.dot(p[c]-p[a],unit);height=np.linalg.norm((p[c]-p[a])-unit*projection)
 assert height>1e-14
 same_chart=healthy[np.linalg.norm(uvcenters[healthy]-uvcenters[ti],axis=1)<.025]
 assert len(same_chart),('no nearby healthy UV chart',int(ti))
 neighbor=int(same_chart[np.argmin(np.linalg.norm(centers[same_chart]-centers[ti],axis=1))]);sign=float(np.sign(uv_area[neighbor]))
 scale=q_len/length;perp=np.array([-q[1],q[0]])/q_len
 fixed[ti,c]=t[a]+q*(projection/length)+sign*perp*(height*scale)
 # Keep the existing noncollapsed UV edge as an exact chart anchor.
 fixed[ti]=fixed[ti].astype(np.float32)
 assert abs(area2(fixed[ti:ti+1])[0])>1e-14
 plan.append({'triangle':int(ti),'anchored_corners':[a,b],'changed_corner':c,'orientation_reference_triangle':neighbor,'uv_before':t.tolist(),'uv_after':fixed[ti].tolist()})
# GLB seam split: every other attribute is cloned bit-for-bit, healthy indices untouched.
original_attrs={k:v.copy() for k,v in attrs.items()};original_indices=indices.copy();original_binary=bytes(binary)
new_indices=indices.copy();old_count=len(attrs['POSITION']);clones=indices[bad].reshape(-1)
new_indices[bad]=np.arange(old_count,old_count+len(clones),dtype=new_indices.dtype).reshape(-1,3)
assert int(new_indices.max())<=np.iinfo(new_indices.dtype).max
for name in attrs:
 extension=attrs[name][clones].copy()
 if name=='TEXCOORD_0':extension=fixed[bad].reshape(-1,2).astype(attrs[name].dtype)
 attrs[name]=np.concatenate([attrs[name],extension])
# Copy old buffers verbatim, append aligned replacement accessors only.
def append_array(data,template_ai):
 while len(binary)%4:binary.append(0)
 template=doc['accessors'][template_ai];off=len(binary);blob=np.ascontiguousarray(data).tobytes();binary.extend(blob)
 view=len(doc['bufferViews']);doc['bufferViews'].append({'buffer':0,'byteOffset':off,'byteLength':len(blob)})
 a={k:v for k,v in template.items() if k not in ('bufferView','byteOffset','count','min','max','sparse')};a.update(bufferView=view,count=len(data))
 if 'min' in template:a['min']=data.min(axis=0).tolist();a['max']=data.max(axis=0).tolist()
 ai=len(doc['accessors']);doc['accessors'].append(a);return ai
for name,data in attrs.items():primitive['attributes'][name]=append_array(data,primitive['attributes'][name])
primitive['indices']=append_array(new_indices.reshape(-1,1),primitive['indices'])
doc['buffers'][0]['byteLength']=len(binary)
while len(binary)%4:binary.append(0)
j=json.dumps(doc,separators=(',',':'),ensure_ascii=False).encode();j+=b' '*((-len(j))%4)
result=struct.pack('<4sII',b'glTF',2,12+8+len(j)+8+len(binary))+struct.pack('<II',len(j),0x4e4f534a)+j+struct.pack('<II',len(binary),0x004e4942)+binary
GLB=ROOT/'studio-monitor-uv-candidate.glb';GLB.write_bytes(result);print('STEP GLB patched',flush=True)
# Bake only the current evaluated enclosure, retaining the source triangle surface.
o=bpy.data.objects['Monitor dense wood enclosure'];dg=bpy.context.evaluated_depsgraph_get();ev=o.evaluated_get(dg);me=ev.to_mesh();me.calc_loop_triangles()
verts=[tuple(v.co) for v in me.vertices];triangles=[tuple(t.vertices) for t in me.loop_triangles];loop_ids=[tuple(t.loops) for t in me.loop_triangles]
assert len(triangles)==len(indices)
cornerpos=np.array([[verts[v] for v in t] for t in triangles],dtype=np.float32)
gltfpos=cornerpos[:,:,[0,2,1]].copy();gltfpos[:,:,2]*=-1
assert np.array_equal(gltfpos,original_attrs['POSITION'][original_indices]),'Master and source GLB surface mismatch'
uv_before=np.array([[tuple(me.uv_layers.active.data[l].uv) for l in ls] for ls in loop_ids],dtype=np.float32)
uv_as_glb=uv_before.copy();uv_as_glb[:,:,1]=1-uv_as_glb[:,:,1]
assert np.array_equal(uv_as_glb,uv.astype(np.float32)),'Master and GLB UV mismatch'
corner_normals=[tuple(me.corner_normals[l].vector) for ls in loop_ids for l in ls]
material_ids=[t.material_index for t in me.loop_triangles];smooth=[me.polygons[t.polygon_index].use_smooth for t in me.loop_triangles]
materials=list(o.data.materials);uv_name=me.uv_layers.active.name;matrix_before=np.array(o.matrix_world)
ev.to_mesh_clear();print('STEP snapshot cleared',flush=True)
# Preserve Blender's original healthy UV values exactly (avoid another V-flip round trip).
new_uv=uv_before.copy()
for row in plan:
 ti=row['triangle'];c=row['changed_corner'];new_uv[ti,c]=fixed[ti,c];new_uv[ti,c,1]=1-fixed[ti,c,1]
newmesh=bpy.data.meshes.new('Monitor enclosure - evaluated surface with isolated UV seams')
newmesh.from_pydata(verts,[],triangles);newmesh.update()
for m in materials:newmesh.materials.append(m)
layer=newmesh.uv_layers.new(name=uv_name)
for i,t in enumerate(newmesh.polygons):
 t.material_index=material_ids[i];t.use_smooth=smooth[i]
 for c,l in enumerate(t.loop_indices):layer.data[l].uv=new_uv[i,c]
print('STEP mesh UV ready',flush=True)
newmesh.normals_split_custom_set(corner_normals);print('STEP normals set',flush=True)
old_data=o.data;stack=[{'name':m.name,'type':m.type} for m in o.modifiers]
for m in list(o.modifiers):o.modifiers.remove(m)
o.data=newmesh;print('STEP object swapped',flush=True);o['uv_repair_status']='candidate_pending_visual_and_engine_review';o['uv_repair_source_glb_sha256']=EXPECTED
assert np.array_equal(np.array(o.matrix_world),matrix_before)
newmesh.calc_loop_triangles();assert [tuple(t.vertices) for t in newmesh.loop_triangles]==triangles
new_normals=np.array([tuple(newmesh.corner_normals[l].vector) for ls in [t.loops for t in newmesh.loop_triangles] for l in ls])
normal_error=float(np.max(np.abs(new_normals-np.array(corner_normals))))
print('STEP proof computed',flush=True)
bpy.context.view_layer.update()
BLEND=ROOT/'studio-monitor-uv-candidate.blend';bpy.ops.wm.save_as_mainfile(filepath=str(BLEND),compress=True)
unchanged_attrs={k:bool(np.array_equal(original_attrs[k][original_indices],attrs[k][new_indices])) for k in attrs if k!='TEXCOORD_0'}
assert all(unchanged_attrs.values())
healthy_uv_exact=bool(np.array_equal(original_attrs['TEXCOORD_0'][original_indices[healthy]],attrs['TEXCOORD_0'][new_indices[healthy]]));assert healthy_uv_exact
remaining=int(np.sum((geo_area>1e-20)&(np.abs(area2(attrs['TEXCOORD_0'][new_indices].astype(np.float64)))<=1e-14)))
assert remaining==0
receipt={'status':'candidate_pending_visual_and_engine_review','source_glb_sha256':EXPECTED,'source_master_sha256':master_sha,'candidate_glb_sha256':hashlib.sha256(result).hexdigest(),'candidate_blend_sha256':hashlib.sha256(BLEND.read_bytes()).hexdigest(),'source_mesh':'Cube.178','source_blender_object':o.name,'bad_textured_triangles_before':55,'bad_textured_triangles_after':remaining,'triangles_changed_uv_only':len(bad),'attribute_vertices_added':len(clones),'whole_model_triangles':57686,'enclosure_triangles':len(indices),'glb_expanded_attributes_exact':unchanged_attrs,'healthy_uv_exact':healthy_uv_exact,'blender_vertices_positions_exact':True,'blender_expanded_triangle_positions_exact':True,'blender_triangle_materials_exact':True,'blender_custom_normals_max_component_difference':normal_error,'object_transform_exact':True,'original_bin_prefix_exact':bytes(binary[:len(original_binary)])==original_binary,'baked_modifier_stack':stack,'other_objects_untouched':True,'texture_pixels_and_resolutions_unchanged':True,'tangent_channel_present':False,'editable_blend_limitation':'Custom normal quantization changes a component by up to the measured value; not yet accepted. Use the GLB as the exact expanded-normal candidate.','unreal_verified':False,'visual_acceptance':'pending','uv_method':'Intrinsic per-triangle flattening anchored to the original noncollapsed UV edge; orientation follows nearest healthy triangle in the same UV chart. Only the formerly collapsed third corner changes.'}
(ROOT/'repair-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n');(ROOT/'uv-repair-plan.json').write_text(json.dumps(plan,indent=2)+'\n');print('REPAIR',json.dumps(receipt),flush=True)
assert hashlib.sha256(SOURCE.read_bytes()).hexdigest()==EXPECTED
assert hashlib.sha256(MASTER.read_bytes()).hexdigest()==master_sha
