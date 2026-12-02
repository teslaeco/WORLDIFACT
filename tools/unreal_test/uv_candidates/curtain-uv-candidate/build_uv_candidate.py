"""UV-only Solidify rim repair: no mesh, normal, material or texture edits."""
import bpy,json,hashlib,struct,numpy as np
from pathlib import Path
ROOT=Path(__file__).resolve().parent
SOURCE=ROOT.parent/'textile-products/linen-curtain/linen-curtain.blend'
GLB=ROOT.parent/'textile-products/linen-curtain/linen-curtain.glb'
NAMES=['Continuous pleated curtain with open eyelet holes','Bottom doubled hem','Header backing tape','Left folded selvedge','Right folded selvedge']
bpy.ops.wm.open_mainfile(filepath=str(SOURCE))
def sha(b):return hashlib.sha256(b).hexdigest()
def arr(collection,field,c,dtype):
 a=np.empty(len(collection)*c,dtype=dtype);collection.foreach_get(field,a);return a.reshape(-1,c)
def state():
 deps=bpy.context.evaluated_depsgraph_get();result={}
 for o in bpy.context.scene.objects:
  if o.type!='MESH':continue
  m=o.data;e=o.evaluated_get(deps);em=e.to_mesh();em.calc_loop_triangles()
  result[o.name]={'raw_positions':sha(arr(m.vertices,'co',3,np.float32).tobytes()),'raw_loops':sha(arr(m.loops,'vertex_index',1,np.int32).tobytes()),'raw_polygons':sha(arr(m.polygons,'loop_total',1,np.int32).tobytes()),'raw_material_indices':sha(arr(m.polygons,'material_index',1,np.int32).tobytes()),'raw_uv':sha(arr(m.uv_layers.active.data,'uv',2,np.float32).tobytes()) if m.uv_layers.active else None,'raw_vertices':len(m.vertices),'matrix':[[float(x) for x in row] for row in o.matrix_world],'material_slots':[s.name if s else None for s in m.materials],'evaluated_positions':sha(arr(em.vertices,'co',3,np.float32).tobytes()),'evaluated_loops':sha(arr(em.loops,'vertex_index',1,np.int32).tobytes()),'evaluated_material_indices':sha(arr(em.polygons,'material_index',1,np.int32).tobytes()),'evaluated_triangles':sha(arr(em.loop_triangles,'vertices',3,np.int32).tobytes()),'evaluated_corner_normals':sha(arr(em.corner_normals,'vector',3,np.float32).tobytes()),'triangles':len(em.loop_triangles)}
  e.to_mesh_clear()
 return result
def images():return {i.name:{'size':list(i.size),'packed_sha256':sha(bytes(i.packed_file.data)) if i.packed_file else None} for i in bpy.data.images if i.type=='IMAGE'}
before=state();image_before=images();details=[];healthy_uv={};deps=bpy.context.evaluated_depsgraph_get()
for name in NAMES:
 o=bpy.data.objects[name];e=o.evaluated_get(deps);m=e.to_mesh();healthy_uv[name]=arr(m.uv_layers.active.data,'uv',2,np.float32)[:2*len(o.data.loops)].copy();e.to_mesh_clear()
def node(g,typ,name):n=g.nodes.new(typ);n.name=name;n.label=name;return n
def math_node(g,op,name,left=None,right=None):
 n=node(g,'ShaderNodeMath',name);n.operation=op
 for i,value in enumerate([left,right]):
  if value is not None:
   if isinstance(value,(int,float)):n.inputs[i].default_value=value
   else:g.links.new(value,n.inputs[i])
 return n.outputs[0]
for name in NAMES:
 o=bpy.data.objects[name];uv_name=o.data.uv_layers.active.name;raw_vertices=len(o.data.vertices);rim_start=2*len(o.data.loops);thickness=float(o.modifiers[0].thickness)
 g=bpy.data.node_groups.new('WORLDIFACT UV rim repair — '+name,'GeometryNodeTree');g.interface.new_socket(name='Geometry',in_out='INPUT',socket_type='NodeSocketGeometry');g.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry')
 gi=node(g,'NodeGroupInput','Original evaluated geometry');go=node(g,'NodeGroupOutput','Same geometry with repaired UV only');store=node(g,'GeometryNodeStoreNamedAttribute','Repair only Solidify rim UV corners');store.data_type='FLOAT2';store.domain='CORNER';store.inputs['Name'].default_value=uv_name;g.links.new(gi.outputs['Geometry'],store.inputs['Geometry']);g.links.new(store.outputs['Geometry'],go.inputs['Geometry'])
 index=node(g,'GeometryNodeInputIndex','Face corner index');rim=math_node(g,'GREATER_THAN','Generated rim corners',index.outputs['Index'],rim_start-.5);g.links.new(rim,store.inputs['Selection'])
 vertex=node(g,'GeometryNodeVertexOfCorner','Shell vertex index');g.links.new(index.outputs['Index'],vertex.inputs['Corner Index']);second_shell=math_node(g,'GREATER_THAN','Second Solidify shell',vertex.outputs['Vertex Index'],raw_vertices-.5)
 original=node(g,'GeometryNodeInputNamedAttribute','Unchanged incoming cloth UV');original.data_type='FLOAT_VECTOR';original.inputs['Name'].default_value=uv_name;separations=[]
 for step in [1,2]:
  off=node(g,'GeometryNodeOffsetCornerInFace','Neighbor corner '+str(step));g.links.new(index.outputs['Index'],off.inputs['Corner Index']);off.inputs['Offset'].default_value=step
  at=node(g,'GeometryNodeFieldAtIndex','Neighbor UV '+str(step));at.data_type='FLOAT_VECTOR';at.domain='CORNER';g.links.new(off.outputs['Corner Index'],at.inputs['Index']);g.links.new(original.outputs['Attribute'],at.inputs['Value'])
  sub=node(g,'ShaderNodeVectorMath','UV edge delta '+str(step));sub.operation='SUBTRACT';g.links.new(at.outputs['Value'],sub.inputs[0]);g.links.new(original.outputs['Attribute'],sub.inputs[1]);separate=node(g,'ShaderNodeSeparateXYZ','Weft delta '+str(step));g.links.new(sub.outputs['Vector'],separate.inputs[0]);separations.append(math_node(g,'ABSOLUTE','Absolute weft delta '+str(step),separate.outputs['X']))
 any_u=math_node(g,'ADD','U variation across rim face',separations[0],separations[1]);along_u=math_node(g,'GREATER_THAN','Rim follows weft U',any_u,1e-8);along_v=math_node(g,'SUBTRACT','Rim follows warp V',1,along_u)
 # Complement the existing edge direction across the physical 1.4mm cut,
 # retaining native repeat density: 5 U / 2.30m; 8 V / 2.48m.
 du=math_node(g,'MULTIPLY','Thickness across weft',math_node(g,'MULTIPLY','Back V edge',second_shell,along_v),thickness*5/2.30);dv=math_node(g,'MULTIPLY','Thickness across warp',math_node(g,'MULTIPLY','Back U edge',second_shell,along_u),thickness*8/2.48)
 offset=node(g,'ShaderNodeCombineXYZ','Thickness UV strip');g.links.new(du,offset.inputs['X']);g.links.new(dv,offset.inputs['Y']);add=node(g,'ShaderNodeVectorMath','Extend rim UV without moving a point');add.operation='ADD';g.links.new(original.outputs['Attribute'],add.inputs[0]);g.links.new(offset.outputs['Vector'],add.inputs[1]);g.links.new(add.outputs['Vector'],store.inputs['Value'])
 mod=o.modifiers.new('Candidate UV-only repair after Solidify','NODES');mod.node_group=g;details.append({'name':name,'uv_layer':uv_name,'rim_corner_start':rim_start,'original_vertex_count':raw_vertices,'thickness_m':thickness,'uv_thickness_u':thickness*5/2.3,'uv_thickness_v':thickness*8/2.48})
bpy.context.view_layer.update();after=state();image_after=images();assert before==after,'Unexpected geometry, normal, matrix, raw UV, or material change';assert image_before==image_after,'Texture content changed';deps=bpy.context.evaluated_depsgraph_get();uv_reports=[]
for name in NAMES:
 o=bpy.data.objects[name];e=o.evaluated_get(deps);m=e.to_mesh();uv=arr(m.uv_layers.active.data,'uv',2,np.float32);assert np.array_equal(healthy_uv[name],uv[:len(healthy_uv[name])]),'Healthy front/back UV changed';m.calc_loop_triangles();corners=arr(m.loop_triangles,'loops',3,np.int32);vi=arr(m.loop_triangles,'vertices',3,np.int32);positions=arr(m.vertices,'co',3,np.float32).astype(np.float64);a=uv[corners].astype(np.float64);ua=np.abs((a[:,1,0]-a[:,0,0])*(a[:,2,1]-a[:,0,1])-(a[:,1,1]-a[:,0,1])*(a[:,2,0]-a[:,0,0]));ga=np.linalg.norm(np.cross(positions[vi[:,1]]-positions[vi[:,0]],positions[vi[:,2]]-positions[vi[:,0]]),axis=1);bad=int(np.count_nonzero((ua<=1e-14)&(ga>1e-20)));assert bad==0,(name,bad);uv_reports.append({'name':name,'collapsed_uv_triangles_after':bad,'healthy_surface_uv_identical':True,'uv_layer':m.uv_layers.active.name});e.to_mesh_clear()
candidate=ROOT/'linen-curtain-uv-candidate.blend';bpy.ops.wm.save_as_mainfile(filepath=str(candidate),compress=True);raw=GLB.read_bytes();n=struct.unpack_from('<I',raw,12)[0];doc=json.loads(raw[20:20+n]);asset_names={n.get('name') for n in doc['nodes'] if 'mesh' in n};bpy.ops.object.select_all(action='DESELECT')
for name in asset_names:bpy.data.objects[name].select_set(True)
bpy.context.view_layer.objects.active=bpy.data.objects[next(iter(asset_names))];bpy.ops.export_scene.gltf(filepath=str(ROOT/'linen-curtain-uv-candidate.glb'),export_format='GLB',use_selection=True,export_apply=True,export_yup=True)
proof={'status':'candidate_pending_visual_and_engine_review','source_blend':str(SOURCE),'source_blend_sha256':sha(SOURCE.read_bytes()),'source_glb':str(GLB),'source_glb_sha256':sha(raw),'candidate_blend_sha256':sha(candidate.read_bytes()),'raw_mesh_geometry_uv_and_materials_identical':True,'evaluated_geometry_corner_normals_and_materials_identical':True,'all_object_transforms_identical':True,'original_texture_bytes_and_dimensions_identical':True,'healthy_front_back_uv_identical':True,'affected_objects':details,'uv_validation':uv_reports,'source_state':before,'candidate_state':after,'textures':image_before,'method':'Additional non-destructive Geometry Nodes modifiers write FLOAT2 UV only on generated Solidify rim corners; original mesh and modifiers are not applied or altered.'}
(ROOT/'blender-proof.json').write_text(json.dumps(proof,indent=2));print('UV_ONLY_CANDIDATE_CREATED',flush=True)
