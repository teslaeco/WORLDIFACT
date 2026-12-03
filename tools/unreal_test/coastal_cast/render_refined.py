# SPDX-License-Identifier: GPL-3.0-or-later
import bpy,sys,json,struct,hashlib
from pathlib import Path
from mathutils import Vector
ROOT=Path(__file__).resolve().parent
role=sys.argv[sys.argv.index('--')+1]
profile={'label':{'harbour-mechanic':'Harbour mechanic','coastal-sound-engineer':'Coastal sound engineer'}[role]}
stage=ROOT/'candidate';models_dir=stage/'models'/role;renders=stage/'renders'/role
glb=models_dir/(role+'.glb');blend=models_dir/(role+'.blend')
raw=glb.read_bytes();g=json.loads(raw[20:20+struct.unpack_from('<I',raw,12)[0]])
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
record=dict(id=role,name=profile["label"],description="Individually fitted coastal character built from CC0 anatomical morphs, skinned clothing, footwear and hair geometry. Original WORLDIFACT character casting and resting pose.",
    triangles=sum(g['accessors'][p['indices']]['count']//3 for m in g['meshes'] for p in m['primitives']),
    mesh_objects=len(g['meshes']),joints=len(g['skins'][0]['joints']),embedded_images=len(g.get('images',[])),glb=str(glb.relative_to(stage)),
    blend=str(blend.relative_to(stage)),glb_bytes=glb.stat().st_size,glb_sha256=sha(glb),blend_bytes=blend.stat().st_size,blend_sha256=sha(blend),
    coordinate_frame="z_up_front_negative_y",material_status="CC0 MakeHuman anatomical assets and garments, fitted opaque hair roots, tapered geometric fibres, original approximate skin roughness and pore normals; portrait lighting in Blender.",
    views=[],details=[],asset_license="CC0 MakeHuman system resources, see included sources.json.")
# Render the actual independently reimported game rig; the same pose and materials are used in every photo.
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(glb))
scene=bpy.context.scene;mesh_objects=[o for o in scene.objects if o.type=="MESH"];dg=bpy.context.evaluated_depsgraph_get()
coords=[]
for src in mesh_objects:
    o=src.evaluated_get(dg);coords.extend(o.matrix_world@Vector(v) for v in o.bound_box)
lo=Vector([min(p[k] for p in coords) for k in range(3)]);hi=Vector([max(p[k] for p in coords) for k in range(3)]);center=(lo+hi)/2
record['dimensions_m']=list(hi-lo)
renders.mkdir(parents=True,exist_ok=True)
scene.world=bpy.data.worlds.new("Slate studio");scene.world.use_nodes=True
bg=scene.world.node_tree.nodes["Background"];bg.inputs[0].default_value=(.095,.117,.13,1);bg.inputs[1].default_value=.52
scene.view_settings.view_transform='AgX';scene.view_settings.look='AgX - Medium High Contrast';scene.view_settings.exposure=-.38
for name,pos,power,size in [('Window',(-1.5,-1.9,2.8),125,1.50),('Soft reflector',(1.8,-1.2,1.65),38,1.7),('Hair edge',(.8,1.6,2.4),90,1.2),('Lower bounce',(-.5,-.5,.2),15,1.4)]:
    bpy.ops.object.light_add(type="AREA",location=pos);o=bpy.context.object;o.name=name;o.data.energy=power;o.data.shape='DISK';o.data.size=size;o.rotation_euler=(Vector((center.x,center.y,hi.z-.30))-o.location).to_track_quat('-Z','Y').to_euler()
bpy.ops.object.camera_add();cam=bpy.context.object;scene.camera=cam
cam.data.type='ORTHO';cam.data.ortho_scale=(hi.z-lo.z)*1.13;scene.render.engine='CYCLES';scene.cycles.samples=18;scene.cycles.use_denoising=False
scene.render.threads_mode='FIXED';scene.render.threads=2;scene.render.resolution_percentage=100
scene.render.resolution_x=720;scene.render.resolution_y=720;scene.render.image_settings.file_format="JPEG";scene.render.image_settings.quality=94
def photograph(label,axis,target,scale):
    scene.cycles.samples=55 if label=='Face-and-hair' else 14
    cam.data.ortho_scale=scale;cam.location=target+Vector(axis).normalized()*4;cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler();bpy.context.view_layer.update()
    path=renders/(label+'.jpg');scene.render.filepath=str(path);bpy.ops.render.render(write_still=True)
    return dict(label=label.replace("-"," ").title(),path=str(path.relative_to(stage)),source_dimensions=[720,720],camera_direction=axis,camera_matrix=[list(r) for r in cam.matrix_world],target_m=list(target),source_sha256=record["glb_sha256"],image_sha256=sha(path))
views={"front":(0,-1,0),"back":(0,1,0),"left":(-1,0,0),"right":(1,0,0),"top":(0,0,1),"bottom":(0,0,-1),
       "diagonal-front-left":(-1,-1,1),"diagonal-front-right":(1,-1,1),"diagonal-back-left":(-1,1,1),"diagonal-back-right":(1,1,1)}
for label,xyz in ({} if '--portrait' in sys.argv else views).items():
    record['views'].append(photograph(label,xyz,center,(hi.z-lo.z)*1.13));print('CAST_VIEW',role,label,flush=True)
record['details'].append(photograph("Face-and-hair",(.28,-1,.11),Vector((center.x,center.y,hi.z-.17)),.53))
(ROOT.parent/(role+'.json') if '--promote' in sys.argv else ROOT/(role+'.json')).write_text(json.dumps(record,indent=2))
print('CAST_COMPLETE',role,record['triangles'],flush=True)
