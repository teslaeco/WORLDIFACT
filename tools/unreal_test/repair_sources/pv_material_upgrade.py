import bpy,math,os,json,hashlib
import numpy as np
from mathutils import Vector

def upgrade_pv_material(objs,folder):
 size=4096;tile=.064;cell=.008
 os.makedirs(folder+'/textures',exist_ok=True)
 x=((np.arange(size,dtype=np.float32)+.5)/size*tile)[None,:]
 y=((np.arange(size,dtype=np.float32)+.5)/size*tile)[:,None]
 cx=np.mod(x,cell);cy=np.mod(y,cell)
 gap=(np.minimum(cx,cell-cx)<.00006)|(np.minimum(cy,cell-cy)<.00006)
 # 8 mm cells, 120 um busbars and 30 um fingers, sampled afresh in physical units.
 bar=(np.minimum(abs(cx-.002),abs(cx-.006))<.00006)&(~gap)
 finger=(np.minimum(np.mod(y,.0005),.0005-np.mod(y,.0005))<.000015)&(~gap)
 metal=bar|finger
 variation=(.95+.05*np.sin(np.floor(x/cell)*1.71+np.floor(y/cell)*2.41)).astype(np.float32)
 micro=(np.sin(x*147311+y*39101)*np.sin(x*27137-y*197113)).astype(np.float32)
 rgba=np.ones((size,size,4),dtype=np.float32)
 def image(name,colorspace):
  im=bpy.data.images.new(name,width=size,height=size,alpha=True,float_buffer=False)
  im.colorspace_settings.name=colorspace;im.pixels.foreach_set(rgba.ravel());im.filepath_raw=folder+'/textures/'+name+'.png';im.file_format='PNG';im.save();return im
 for k,col in enumerate((.007,.016,.030)):
  rgba[:,:,k]=col*variation*(1+.035*micro);rgba[:,:,k]=np.where(metal,(.18,.21,.25)[k],rgba[:,:,k]);rgba[:,:,k]=np.where(gap,(.001,.0015,.002)[k],rgba[:,:,k])
 base=image('PV_cells_4K_64mm_BaseColor','sRGB')
 rgba[:,:,0]=1;rgba[:,:,1]=np.where(gap,.55,np.where(metal,.24,.28+.012*micro));rgba[:,:,2]=np.where(metal,.65,.06)
 orm=image('PV_cells_4K_64mm_ORM','Non-Color')
 height=(metal.astype(np.float32)*.000004+np.sin(x*15708)*np.sin(y*15708)*.0000012).astype(np.float32)
 dy,dx=np.gradient(height,tile/size);length=np.sqrt(dx*dx+dy*dy+1)
 rgba[:,:,0]=(-dx/length+1)/2;rgba[:,:,1]=(-dy/length+1)/2;rgba[:,:,2]=(1/length+1)/2
 normal=image('PV_cells_4K_64mm_Normal','Non-Color')
 del rgba,height,dy,dx,length,variation,micro,gap,bar,finger,metal
 original=bpy.data.materials.get('Photovoltaic_Cell_Laminate');assert original
 cache={};changed_faces=0;mesh_count=0;max_uv_axis_cosine=0.0;degenerate_source_uv_faces=0;uvhash=hashlib.sha256();poshash=hashlib.sha256();original_uv_names={o.name:[u.name for u in o.data.uv_layers]for o in objs}
 for o in objs:
  me=o.data
  for v in me.vertices:poshash.update(np.array(v.co,dtype='<f4').tobytes())
  for uv in me.uv_layers:
   for item in uv.data:uvhash.update(np.array(item.uv,dtype='<f4').tobytes())
  if original not in list(me.materials):continue
  mesh_count+=1;slot=list(me.materials).index(original);uv=me.uv_layers.active;assert uv
  original_active=me.uv_layers.active_index;metric_uv=me.uv_layers.new(name='PV_Physical_64mm');me.uv_layers.active_index=original_active
  for p in me.polygons:
   if p.material_index!=slot:continue
   li=list(p.loop_indices);assert len(li)==3
   uv0,uv1,uv2=[uv.data[i].uv for i in li];a=uv1-uv0;b=uv2-uv0;det=a.x*b.y-a.y*b.x
   q0,q1,q2=[o.matrix_world@me.vertices[me.loops[i].vertex_index].co for i in li];q1-=q0;q2-=q0
   if abs(det)<=1e-9:
    degenerate_source_uv_faces+=1;tangent=max((q1,q2,q2-q1),key=lambda q:q.length);bitangent=q1.cross(q2).normalized().cross(tangent)
   else:
    tangent=(q1*b.y-q2*a.y)/det;bitangent=(q2*a.x-q1*b.x)/det
   dims=(round(tangent.length,6),round(bitangent.length,6));assert min(dims)>0
   axis_cosine=abs(tangent.normalized().dot(bitangent.normalized()));max_uv_axis_cosine=max(max_uv_axis_cosine,axis_cosine)
   # Preserve original UV; add a separate orthonormal metric channel to handle skew.
   t=tangent.normalized();normal_world=(q1.cross(q2)).normalized();baxis=normal_world.cross(t).normalized()
   if baxis.dot(bitangent)<0:baxis=-baxis
   for loop_index in li:
    q=o.matrix_world@me.vertices[me.loops[loop_index].vertex_index].co
    metric_uv.data[loop_index].uv=(q.dot(t)/tile,q.dot(baxis)/tile)
   dims=(tile,tile)
   if dims not in cache:
    m=bpy.data.materials.new('PV_Laminate_4K_'+str(dims[0])+'x'+str(dims[1])+'m');m.use_nodes=True;nt=m.node_tree;nt.nodes.clear();out=nt.nodes.new('ShaderNodeOutputMaterial');pbr=nt.nodes.new('ShaderNodeBsdfPrincipled');nt.links.new(pbr.outputs['BSDF'],out.inputs['Surface'])
    pbr.inputs['Coat Weight'].default_value=.22;pbr.inputs['Coat Roughness'].default_value=.16
    uvn=nt.nodes.new('ShaderNodeUVMap');uvn.uv_map='PV_Physical_64mm'
    nodes=[]
    for im in (base,orm,normal):
     n=nt.nodes.new('ShaderNodeTexImage');n.image=im;n.extension='REPEAT';n.interpolation='Linear';nt.links.new(uvn.outputs['UV'],n.inputs['Vector']);nodes.append(n)
    nt.links.new(nodes[0].outputs['Color'],pbr.inputs['Base Color']);sep=nt.nodes.new('ShaderNodeSeparateColor');nt.links.new(nodes[1].outputs['Color'],sep.inputs['Color']);nt.links.new(sep.outputs['Green'],pbr.inputs['Roughness']);nt.links.new(sep.outputs['Blue'],pbr.inputs['Metallic']);nm=nt.nodes.new('ShaderNodeNormalMap');nm.uv_map='PV_Physical_64mm';nm.inputs['Strength'].default_value=.45;nt.links.new(nodes[2].outputs['Color'],nm.inputs['Color']);nt.links.new(nm.outputs['Normal'],pbr.inputs['Normal']);cache[dims]=m
   mat=cache[dims]
   if mat.name not in me.materials:me.materials.append(mat)
   p.material_index=list(me.materials).index(mat);changed_faces+=1
 # Every vertex and UV is compared after all material changes.
 uvcheck=hashlib.sha256();poscheck=hashlib.sha256()
 for o in objs:
  for v in o.data.vertices:poscheck.update(np.array(v.co,dtype='<f4').tobytes())
  for uv in o.data.uv_layers:
   if uv.name not in original_uv_names[o.name]:continue
   for item in uv.data:uvcheck.update(np.array(item.uv,dtype='<f4').tobytes())
 assert poshash.digest()==poscheck.digest()and uvhash.digest()==uvcheck.digest()
 receipt={'change':'New procedural PV basecolor, ORM and tangent normal maps, not an upscale of original texture','resolution':[4096,4096],'analytic_uv_bake':True,'tile_m':tile,'cell_pitch_m':cell,'busbar_width_m':.00012,'finger_width_m':.00003,'finger_pitch_m':.0005,'inferred_design_not_engineering_validated':True,'maps':[{'file':'textures/'+im.name+'.png','sha256':hashlib.sha256(open(im.filepath_raw,'rb').read()).hexdigest()}for im in (base,orm,normal)],'material_scale_variants':len(cache),'changed_faces':changed_faces,'changed_meshes':mesh_count,'vertex_position_sha256':poshash.hexdigest(),'original_uv_sha256':uvhash.hexdigest(),'geometry_and_original_uv_unchanged':True,'added_metric_uv_channel':'PV_Physical_64mm','source_max_uv_axis_cosine':max_uv_axis_cosine,'degenerate_source_uv_faces':degenerate_source_uv_faces,'retained_metal_textures_resolution':[512,512]}
 json.dump(receipt,open(folder+'/material-upgrade-receipt.json','w'),indent=2);return receipt
