import bpy,bmesh,sys,os,json,hashlib,math,struct
from mathutils import Vector
ROOT='/work'
EXPECTED={'mcc':'f2bf8202e20096cb1b23ac4e76bd34c8e5848df19015d7f21a41e5c57a29e79a','pv-wheel':'1e72dac6716db9781972cd48e3278c0628ecbfbfef8a0706ed70b144f860dd4a'}
VIEWS=[('front',(0,-1,0)),('back',(0,1,0)),('left',(-1,0,0)),('right',(1,0,0)),('top',(0,0,1)),('bottom',(0,0,-1)),('diagonal-front-left',(-1,-1,.55)),('diagonal-front-right',(1,-1,.55)),('diagonal-back-left',(-1,1,.55)),('diagonal-back-right',(1,1,.55))]
def sha(path):return hashlib.sha256(open(path,'rb').read()).hexdigest()
def bounds(objs):
 p=[o.matrix_world@Vector(v) for o in objs for v in o.bound_box];return [[min(v[k]for v in p)for k in range(3)],[max(v[k]for v in p)for k in range(3)]]
def stats(objs):
 tris=zero=0
 for o in objs:o.data.calc_loop_triangles();tris+=len(o.data.loop_triangles);zero+=sum(p.area<1e-14 for p in o.data.polygons)
 return dict(objects=len(objs),triangles=tris,zero_area_faces=zero,bounds=bounds(objs))
def surface_digest(me,polys):
 h=hashlib.sha256()
 for p in polys:
  h.update(struct.pack('<II?',len(p.vertices),p.material_index,p.use_smooth))
  for li in p.loop_indices:
   v=me.vertices[me.loops[li].vertex_index];h.update(struct.pack('<3f',*v.co))
   for uv in me.uv_layers:h.update(struct.pack('<2f',*uv.data[li].uv))
 return h.hexdigest()
def clean(o):
 old=o.data;keep=[p for p in old.polygons if p.area>=1e-14];n=len(old.polygons)-len(keep)
 if not n:return None
 assert not old.shape_keys,'Unexpected animated mesh'
 # Preserve every vertex, every surviving face, material slot, smooth flag, UV and split normal.
 loops=[li for p in keep for li in p.loop_indices]
 normals=[tuple(old.corner_normals[li].vector)for li in loops]
 digest=surface_digest(old,keep)
 new=bpy.data.meshes.new(old.name+'_degenerate_repaired')
 new.from_pydata([tuple(v.co)for v in old.vertices],[],[list(p.vertices)for p in keep]);new.update()
 for m in old.materials:new.materials.append(m)
 for i,p in enumerate(keep):new.polygons[i].material_index=p.material_index;new.polygons[i].use_smooth=p.use_smooth
 for layer in old.uv_layers:
  out=new.uv_layers.new(name=layer.name)
  for i,li in enumerate(loops):out.data[i].uv=layer.data[li].uv
 for layer in old.color_attributes:
  if layer.domain not in ('POINT','CORNER'):raise ValueError('Unexpected color domain')
  out=new.color_attributes.new(name=layer.name,type=layer.data_type,domain=layer.domain)
  for i,li in enumerate(loops if layer.domain=='CORNER'else range(len(old.vertices))):out.data[i].color=layer.data[li].color
 new.normals_split_custom_set(normals);new.update()
 assert digest==surface_digest(new,new.polygons),'Surviving geometry/UV/material mutation'
 o.data=new
 return {'object':o.name,'removed_zero_area_faces':n,'surviving_geometry_uv_material_sha256':digest,'vertex_coordinates_preserved':True,'split_normals_preserved':True}
def setup(objs):
 sc=bpy.context.scene;b=bounds(objs);c=(Vector(b[0])+Vector(b[1]))/2;s=max(Vector(b[1])-Vector(b[0]));sc.render.engine='CYCLES';sc.cycles.samples=48;sc.cycles.use_denoising=False;sc.cycles.seed=23;sc.render.threads_mode='FIXED';sc.render.threads=2;sc.render.resolution_x=720;sc.render.resolution_y=720;sc.render.resolution_percentage=100
 sc.world.use_nodes=True;nt=sc.world.node_tree;nt.nodes.clear();out=nt.nodes.new('ShaderNodeOutputWorld');bg=nt.nodes.new('ShaderNodeBackground');bg.inputs[0].default_value=(.24,.27,.3,1);bg.inputs[1].default_value=.65;nt.links.new(bg.outputs[0],out.inputs[0]);sc.view_settings.view_transform='AgX';sc.view_settings.look='AgX - Medium High Contrast'
 for name,pos,power in [('Key',(0,-2,3),220),('Fill',(-2,-1,1),90),('Rim',(1,2,2),160),('Underside inspection',(0,0,-2),130)]:
  bpy.ops.object.light_add(type='AREA',location=c+Vector(pos)*s);a=bpy.context.object;a.name=name;a.data.energy=power*s*s;a.data.size=s*2;a.rotation_euler=(c-a.location).to_track_quat('-Z','Y').to_euler()
 bpy.ops.object.camera_add();cam=bpy.context.object;cam.data.type='ORTHO';sc.camera=cam
 return sc,cam,c,s

def capture(sc,cam,c,s,name,d,path):
 cam.location=c+Vector(d).normalized()*s*3;cam.rotation_euler=(c-cam.location).to_track_quat('-Z','Y').to_euler();cam.data.ortho_scale=s*1.25;sc.render.filepath=path;bpy.ops.render.render(write_still=True)
 return {'view':name,'image':path[len(ROOT)+1:],'camera_direction':list(d),'png_sha256':sha(path),'dimensions':[sc.render.resolution_x,sc.render.resolution_y]}
slug=sys.argv[-1] if sys.argv[-1] in EXPECTED else 'pv-wheel'
source='/input/'+slug+'/model.glb';assert sha(source)==EXPECTED[slug]
out=ROOT+'/'+slug;os.makedirs(out,exist_ok=True)
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False);bpy.ops.import_scene.gltf(filepath=source)
objs=[o for o in bpy.context.scene.objects if o.type=='MESH'];before=stats(objs)
sc,cam,c,s=setup(objs)
sc.render.resolution_x=1400;sc.render.resolution_y=900
if not os.path.exists(out+'/comparison-before.png'):
 capture(sc,cam,c,s,'comparison-before',(1,-3,1),out+'/comparison-before.png')
sys.path.insert(0,ROOT)
from pv_material_upgrade import upgrade_pv_material
material_upgrade=upgrade_pv_material(objs,out)
changes=[r for o in objs if (r:=clean(o))];after=stats(objs)
assert before['bounds']==after['bounds'],'Bounds changed'
assert after['zero_area_faces']==0,'Degenerate faces remain'
assert before['triangles']-after['triangles']==sum(r['removed_zero_area_faces']for r in changes),'Unexpected simplification'
modelname=slug+'-material-upgrade'
glb=out+'/'+modelname+'.glb';blend=out+'/'+modelname+'.blend'
bpy.ops.object.select_all(action='DESELECT')
for o in objs:o.select_set(True)
bpy.context.view_layer.objects.active=objs[0]
bpy.ops.export_scene.gltf(filepath=glb,export_format='GLB',use_selection=True,export_apply=True,export_yup=True,export_texcoords=True,export_normals=True,export_materials='EXPORT',export_cameras=False,export_lights=False)
sourcehash=sha(glb)
# Reimport exported GLB to render the exact deliverable, not an earlier in-memory approximation.
for o in list(objs):bpy.data.objects.remove(o,do_unlink=True)
bpy.ops.import_scene.gltf(filepath=glb);objs=[o for o in sc.objects if o.type=='MESH'];roundtrip=stats(objs)
assert roundtrip['triangles']==after['triangles']
assert roundtrip['zero_area_faces']==0
assert max(abs(before['bounds'][i][j]-roundtrip['bounds'][i][j])for i in range(2)for j in range(3))<1e-6
report={'material_upgrade':material_upgrade,'id':slug,'source_sha256':EXPECTED[slug],'source_unchanged':sha(source)==EXPECTED[slug],'repair':'Remove zero-area faces only; preserve visible geometry, UVs, materials and split normals' if changes else 'Replace original 512px PV color map with newly authored physically scaled 4K basecolor/ORM/normal maps; geometry and original UV unchanged; no topology repair needed','before':before,'after':after,'exported_roundtrip':roundtrip,'changes':changes,'glb':modelname+'.glb','glb_sha256':sourcehash,'glb_bytes':os.path.getsize(glb),'coordinate_frame':'z_up_front_negative_y','render_note':'CPU Cycles48 samples; no floor; added underside inspection light; ten views from exported GLB; no Unreal test'}
json.dump(report,open(out+'/repair-receipt.json','w'),indent=2)
print('REPAIR_RECEIPT '+json.dumps({k:v for k,v in report.items()if k not in ('changes',)}),flush=True)
capture(sc,cam,c,s,'comparison-after',(1,-3,1),out+'/comparison-after.png')
sc.render.resolution_x=720;sc.render.resolution_y=720
views=[]
for name,d in VIEWS:
 v=capture(sc,cam,c,s,name,d,out+'/'+name+'.png');v['source_sha256']=sourcehash;views.append(v)
bpy.ops.outliner.orphans_purge(do_local_ids=True,do_linked_ids=True,do_recursive=True)
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=blend)
asset={'id':slug,'glb':slug+'/'+modelname+'.glb','blend':slug+'/'+modelname+'.blend','objects':after['objects'],'evaluated_triangles':after['triangles'],'coordinate_frame':'z_up_front_negative_y','views':views}
json.dump({'materials_note':'New authored 4096px PV laminate basecolor/ORM/normal; original mesh and UV preserved, original metal maps remain512px. No arbitrary simplification. Blender review; Unreal not tested.','assets':[asset]},open(out+'/gallery-input.json','w'),indent=2)
report['blend_sha256']=sha(blend);report['blend_bytes']=os.path.getsize(blend);report['source_unchanged']=sha(source)==EXPECTED[slug];report['views']=views
json.dump(report,open(out+'/repair-receipt.json','w'),indent=2)
print('REVIEW_COMPLETE '+slug,flush=True)
