"""Build and photograph two independently modeled vehicles, in Blender or via its CLI."""
import sys, math, json, struct, hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from geometry import *
import rail, estuary
ID=sys.argv[sys.argv.index('--')+1]
STAGE=ROOT/'stage'
model_dir=STAGE/'models'/ID; render_dir=STAGE/'renders'/ID
model_dir.mkdir(parents=True, exist_ok=True); render_dir.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
palette()
(estuary.build if ID=='estuary-gt' else rail.build)()
all_objects=[part.mesh() for part in parts.values()]
scene=bpy.context.scene; scene.unit_settings.system='METRIC'
# Small-scale roughness variation in the material's own metric surface coordinates.
# The packed texture is periodic in both directions and survives GLB export.
from array import array
for name in ("Atlantic enamel","Marine enamel","Ceramic pearl","Elastomer","Brushed alloy","Seat hide","Cell glass"):
    mat=materials[name]
    node=mat.node_tree.nodes.get("Principled BSDF")
    rough=node.inputs["Roughness"].default_value
    n=256; tex=bpy.data.images.new(name+" - surface roughness",width=n,height=n,alpha=False)
    tex.colorspace_settings.name="Non-Color"; pixels=array('f')
    amp=.068 if name in ("Brushed alloy","Elastomer","Seat hide") else .012
    for y in range(n):
        for x in range(n):
            a=TAU*x/n; b=TAU*y/n
            v=rough+amp*(.40*math.sin(9*a+8*b)*math.sin(41*b)+.35*math.sin(67*a+4*b)+.25*math.cos(31*b+8*a))
            pixels.extend((v,v,v,1))
    tex.pixels.foreach_set(pixels); tex.pack()
    t=mat.node_tree.nodes.new("ShaderNodeTexImage");t.image=tex
    mat.node_tree.links.new(t.outputs["Color"],node.inputs["Roughness"])
path=model_dir/(ID+'.glb'); blend=model_dir/(ID+'.blend')
bpy.ops.export_scene.gltf(filepath=str(path),export_format='GLB',export_yup=True,export_cameras=False,export_lights=False,export_extras=True)
data=path.read_bytes(); jlen=struct.unpack_from('<I',data,12)[0];g=json.loads(data[20:20+jlen])
triangles=sum(g['accessors'][p['indices']]['count']//3 for mesh in g['meshes'] for p in mesh['primitives'])
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
asset={'id':ID,'name':('Estuary GT' if ID=='estuary-gt' else 'Solstrand coastal railcar'),
'description':('An original two-seat coastal touring coupe with four independent wheel origins, split spokes, disc brakes, twin optics, a two-seat cabin and flared arches.' if ID=='estuary-gt' else 'An original double-ended coastal railcar with 228 roof cells, collector strips, cab glazing, passenger doors, sprung bogies, disc brakes and couplers. Photovoltaic equipment is a visual design study.'),
'triangles':triangles,'mesh_objects':len(g['meshes']),'glb':str(path.relative_to(STAGE)),'blend':str(blend.relative_to(STAGE)),'glb_bytes':len(data),'glb_sha256':sha(path),'coordinate_frame':'z_up_front_positive_y','views':[]}
bbox=[o.matrix_world@Vector(v) for o in all_objects for v in o.bound_box]
lo=Vector([min(p[k] for p in bbox) for k in range(3)]);hi=Vector([max(p[k] for p in bbox) for k in range(3)]);center=(lo+hi)/2
dims=hi-lo;extent=max(dims)
world=bpy.data.worlds.new('Softbox studio');world.use_nodes=True;scene.world=world
bg=world.node_tree.nodes.get("Background");bg.inputs[0].default_value=(.15,.184,.23,1); bg.inputs[1].default_value=.32
def lamp(name,factor,power,length,width,color):
    pos=center+Vector(factor)*extent; bpy.ops.object.light_add(type='AREA',location=pos)
    l=bpy.context.object;l.name=name;l.rotation_euler=(center-pos).to_track_quat('-Z','Y').to_euler();l.data.shape="RECTANGLE"
    l.data.size=length*extent; l.data.size_y=width*extent;l.data.energy=.24*power*extent**2;l.data.color=color
lamp("Overhead silk",(-.65,.47,1.16),270,1.75,.73,(1,.90,.78))
lamp("Long cool edge",(.84,-.30,.84),210,1.6,.29,(.68,.83,1))
lamp("Front fill",(-.95,-.81,.45),110,1.14,1.18,(.84,.91,1))
lamp("Rear strip",(.15,1.07,.46),95,.83,.28,(1,.83,.62))
bpy.ops.object.camera_add();cam=bpy.context.object;scene.camera=cam;cam.data.type='ORTHO';cam.data.clip_end=500
scene.render.engine='CYCLES';scene.cycles.samples=56;scene.cycles.use_denoising=False
scene.render.threads_mode='FIXED';scene.render.threads=3;scene.render.resolution_x=900;scene.render.resolution_y=900;scene.render.resolution_percentage=100
scene.render.image_settings.file_format='JPEG';scene.render.image_settings.quality=93
scene.view_settings.view_transform="AgX"
views={'front':(0,1,0),'back':(0,-1,0),'left':(-1,0,0),'right':(1,0,0),'top':(0,0,1),'bottom':(0,0,-1),'diagonal-front-left':(-1,1,1),'diagonal-front-right':(1,1,1),'diagonal-back-left':(-1,-1,1),'diagonal-back-right':(1,-1,1)}
def frame(vec):
    eye=Vector(vec).normalized();cam.location=center+eye*(extent*2.35);rot=(-eye).to_track_quat('-Z','Y');cam.rotation_euler=rot.to_euler()
    projections=[[p.dot(rot@ax) for p in bbox] for ax in (Vector((1,0,0)),Vector((0,1,0)))]
    cam.data.ortho_scale=max(max(c)-min(c) for c in projections)*1.105
    bpy.context.view_layer.update()
frame((-1,1,.55))
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(blend),compress=True)
asset.update(blend_bytes=blend.stat().st_size,blend_sha256=sha(blend),dimensions_m=list(dims),materials_note='Fitted metric UVs, seven original periodic roughness maps and material-specific metallic, clearcoat and emission properties. Other finishes use scalar PBR. Blender Cycles review renders.')
# A lower three-quarter product photograph accompanies the orthographic inspections.
cam.data.type='PERSP';cam.data.lens=52
eye=Vector((-.86,.93,.385)).normalized()
cam.location=center+eye*extent*2.10
cam.rotation_euler=(center-cam.location).to_track_quat('-Z','Y').to_euler()
bpy.ops.mesh.primitive_plane_add(size=extent*120,location=(0,0,lo.z-.012))
floor=bpy.context.object;floor.name="Studio floor for hero"
fm=finish("Studio neutral",(.072,.084,.099),.1,.43);floor.data.materials.append(materials[fm])
scene.render.resolution_x=1280;scene.render.resolution_y=860
hero=render_dir/'hero.jpg';scene.render.filepath=str(hero);bpy.ops.render.render(write_still=True)
bpy.data.objects.remove(floor,do_unlink=True)
scene.render.resolution_x=900;scene.render.resolution_y=900;cam.data.type='ORTHO'
asset['details']=[{'label':'Studio three-quarter view','path':str(hero.relative_to(STAGE)),'image_sha256':sha(hero),'source_sha256':asset['glb_sha256']}]
for label,d in views.items():
    frame(d); out=render_dir/(label+'.jpg');scene.render.filepath=str(out);bpy.ops.render.render(write_still=True)
    asset['views'].append({'label':label.replace('-',' ').title(),'path':str(out.relative_to(STAGE)),'image_sha256':sha(out),'source_dimensions':[900,900],'source_sha256':asset['glb_sha256'],'camera_direction':d,'camera_matrix':[list(row) for row in cam.matrix_world],'target_m':list(center)})
    (ROOT/(ID+'.json')).write_text(json.dumps(asset,indent=2))
    print('SAVED',ID,label,triangles,flush=True)
