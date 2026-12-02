"""Illuminate undersides for genuine bottom-view inspection; geometry unchanged."""
import bpy,json,hashlib,sys
from pathlib import Path
from mathutils import Vector
OUT=Path(__file__).resolve().parent
catalog=json.loads((OUT/'gallery-input.json').read_text())
for asset in catalog['assets']:
    if '--asset' in sys.argv and asset['id']!=sys.argv[sys.argv.index('--asset')+1]:continue
    if '--exclude' in sys.argv and asset['id']==sys.argv[sys.argv.index('--exclude')+1]:continue
    folder=OUT/asset['id'];m=json.loads((folder/'asset-manifest.json').read_text());bpy.ops.wm.open_mainfile(filepath=str(folder/m['blend']));s=bpy.context.scene;s.render.threads_mode='FIXED';s.render.threads=4;s.cycles.samples=32;s.cycles.use_denoising=False;s.render.resolution_x=900;s.render.resolution_y=900;s.render.resolution_percentage=100;bpy.data.objects['Studio floor not exported'].hide_render=True
    mn,mx=Vector(m['bounds_blender_m'][0]),Vector(m['bounds_blender_m'][1]);center=(mn+mx)/2;extent=(mx-mn).length;cam=s.camera;cam.data.type='ORTHO';cam.location=center+Vector((0,0,-1))*extent*3;cam.rotation_euler=(center-cam.location).to_track_quat('-Z','Y').to_euler();cam.data.ortho_scale=max(mx.x-mn.x,mx.y-mn.y)*1.17
    d=bpy.data.lights.new('Underside inspection softbox','AREA');d.energy=500*max(.5,extent*.55);d.shape='DISK';d.size=extent*1.25;o=bpy.data.objects.new(d.name,d);s.collection.objects.link(o);o.location=center+Vector((.35,-.3,-1.3))*extent;o.rotation_euler=(center-o.location).to_track_quat('-Z','Y').to_euler()
    s.render.filepath=str(folder/'views'/'bottom.png');bpy.ops.render.render(write_still=True);sha=hashlib.sha256((folder/'views'/'bottom.png').read_bytes()).hexdigest()
    for collection in [m['views'],asset['views']]:
        for view in collection:
            if view['view']=='bottom':view['image_sha256']=sha;view['lighting']='Studio plus lower softbox for underside inspection'
    (folder/'asset-manifest.json').write_text(json.dumps(m,indent=2));print('BOTTOM_INSPECTION_COMPLETE',asset['id'],flush=True)
(OUT/'gallery-input.json').write_text(json.dumps(catalog,indent=2))
