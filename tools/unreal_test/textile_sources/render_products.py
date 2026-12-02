"""Render actual saved geometry. Preview first; final mode emits 10 distinct views."""
import bpy,json,hashlib,sys,math
from pathlib import Path
from mathutils import Vector
OUT=Path(__file__).resolve().parent
preview='--preview' in sys.argv
resume='--resume' in sys.argv
threads=int(sys.argv[sys.argv.index('--threads')+1]) if '--threads' in sys.argv else 2
selected=None
if '--asset' in sys.argv:selected=sys.argv[sys.argv.index('--asset')+1]
directions={'front':[0,-1,0],'back':[0,1,0],'left':[-1,0,0],'right':[1,0,0],'top':[0,0,1],'bottom':[0,0,-1],'diagonal-front-left':[-1,-1,.75],'diagonal-front-right':[1,-1,.75],'diagonal-back-left':[-1,1,.75],'diagonal-back-right':[1,1,.75]}
all_meta=json.loads((OUT/'products-manifest.json').read_text())
for meta in all_meta:
    if selected and meta['id']!=selected:continue
    folder=OUT/meta['id'];meta=json.loads((folder/'asset-manifest.json').read_text());bpy.ops.wm.open_mainfile(filepath=str(folder/meta['blend']));s=bpy.context.scene;s.render.threads_mode='FIXED';s.render.threads=threads;s.cycles.use_denoising=False;s.render.resolution_percentage=100;s.camera.data.type='ORTHO'
    mn,mx=Vector(meta['bounds_blender_m'][0]),Vector(meta['bounds_blender_m'][1]);center=(mn+mx)/2;corners=[Vector((x,y,z)) for x in [mn.x,mx.x] for y in [mn.y,mx.y] for z in [mn.z,mx.z]];extent=(mx-mn).length
    def frame(direction):
        cam=s.camera;cam.location=center+Vector(direction).normalized()*extent*3;cam.rotation_euler=(center-cam.location).to_track_quat('-Z','Y').to_euler();right=cam.rotation_euler.to_matrix()@Vector((1,0,0));up=cam.rotation_euler.to_matrix()@Vector((0,1,0));width=max((p-center).dot(right) for p in corners)-min((p-center).dot(right) for p in corners);height=max((p-center).dot(up) for p in corners)-min((p-center).dot(up) for p in corners);aspect=s.render.resolution_x/s.render.resolution_y;cam.data.ortho_scale=max(height,width/aspect)*1.17
    s.render.resolution_x=720 if preview else 1200;s.render.resolution_y=720 if preview else 1100;s.cycles.samples=16 if preview else 96;frame(meta['hero_direction']);s.render.filepath=str(folder/('preview.png' if preview else 'hero.png'))
    hero_receipt=folder/'hero-receipt.json';skip_hero=False
    if resume and not preview and hero_receipt.exists() and (folder/'hero.png').exists():
        h=json.loads(hero_receipt.read_text());skip_hero=h.get('source_sha256')==meta['glb_sha256'] and h.get('image_sha256')==hashlib.sha256((folder/'hero.png').read_bytes()).hexdigest()
    if not skip_hero:bpy.ops.render.render(write_still=True)
    if not preview:hero_receipt.write_text(json.dumps({'source_sha256':meta['glb_sha256'],'image_sha256':hashlib.sha256((folder/'hero.png').read_bytes()).hexdigest(),'samples':96,'resolution':[1200,1100]},indent=2))
    if preview:continue
    bpy.data.objects['Studio floor not exported'].hide_render=True;s.render.resolution_x=900;s.render.resolution_y=900;s.cycles.samples=32;views=[];existing={v['view']:v for v in meta['views']}
    for name,direction in directions.items():
        frame(direction);relative='views/'+name+'.png';s.render.filepath=str(folder/relative);old=existing.get(name);skip=resume and old and old.get('source_sha256')==meta['glb_sha256'] and (folder/relative).exists() and old.get('image_sha256')==hashlib.sha256((folder/relative).read_bytes()).hexdigest()
        if not skip:bpy.ops.render.render(write_still=True)
        views.append({'view':name,'image':relative,'source_sha256':meta['glb_sha256'],'camera_direction':direction,'image_sha256':hashlib.sha256((folder/relative).read_bytes()).hexdigest()});meta['views']=views;(folder/'asset-manifest.json').write_text(json.dumps(meta,indent=2));print('VIEW_DONE',meta['id'],name,flush=True)
    meta['status']='authored candidate; geometry and images generated; visual review pending';meta['rendering']={'hero':{'resolution':[1200,1100],'samples':96},'views':{'count':10,'resolution':[900,900],'samples':32},'engine':'Blender Cycles CPU','denoising':False};(folder/'asset-manifest.json').write_text(json.dumps(meta,indent=2))
if not preview:
    gallery={'coordinate_frame':'z_up_front_negative_y','materials_note':'Authored textile geometry and existing generated 1024px normal/roughness maps; colors are material parameters. Actual Blender Cycles renders; Unreal import/test pending.','assets':[]}
    for m in all_meta:
        folder=OUT/m['id'];saved=json.loads((folder/'asset-manifest.json').read_text())
        if len(saved['views'])!=10:continue
        gallery['assets'].append({'id':m['id'],'name':m['name'],'description':m['description'],'objects':m['geometry']['mesh_objects'],'glb':m['id']+'/'+m['glb'],'blend':m['id']+'/'+m['blend'],'views':[dict(v,image=m['id']+'/'+v['image']) for v in saved['views']]})
    (OUT/'gallery-input.json').write_text(json.dumps(gallery,indent=2))
print('TEXTILE_PRODUCT_RENDERS_COMPLETE',flush=True)
