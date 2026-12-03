"""Two real, identical-framing Cycles detail renders; original maps unchanged."""
import bpy,json,math,hashlib
from pathlib import Path
from mathutils import Vector
ROOT=Path(__file__).resolve().parent
sources={'before':ROOT.parent/'textile-products/linen-curtain/linen-curtain.blend','after':ROOT/'linen-curtain-uv-candidate.blend'}
v=.55
target=Vector((-1.15,.115*(.86+.14*v)+.026*v*v*math.sin(v*5)+.0014,2.58-v*2.48))
direction=Vector((-1,-.35,.08)).normalized()
settings={'feature':'Left selvedge cut thickness and folded hem; original linen normal/roughness maps','target_m':list(target),'camera_direction':list(direction),'ortho_scale_m':.055,'resolution':[1100,1100],'samples':96,'seed':18206,'threads':2,'denoising':False,'adaptive_sampling':False,'status':'candidate_pending_visual_and_engine_review'}
receipts=[]
for label,path in sources.items():
 bpy.ops.wm.open_mainfile(filepath=str(path));scene=bpy.context.scene;scene.render.engine='CYCLES';scene.cycles.device='CPU';scene.render.threads_mode='FIXED';scene.render.threads=2;scene.cycles.samples=settings['samples'];scene.cycles.seed=settings['seed'];scene.cycles.use_animated_seed=False;scene.cycles.use_denoising=False;scene.cycles.use_adaptive_sampling=False;scene.render.resolution_x=1100;scene.render.resolution_y=1100;scene.render.resolution_percentage=100
 scene.camera.data.type='ORTHO';scene.camera.data.ortho_scale=settings['ortho_scale_m'];scene.camera.location=target+direction*.30;scene.camera.rotation_euler=(target-scene.camera.location).to_track_quat('-Z','Y').to_euler();scene.camera.data.clip_start=.0001;scene.camera.data.clip_end=100
 floor=bpy.data.objects.get('Studio floor not exported')
 if floor:floor.hide_render=True
 for name,offset,power,size in [('Detail side softbox',(-.12,-.09,.05),1.5,.10),('Detail rear fill',(-.07,.10,-.01),.75,.08)]:
  d=bpy.data.lights.new(name,'AREA');d.energy=power;d.shape='DISK';d.size=size;o=bpy.data.objects.new(name,d);scene.collection.objects.link(o);o.location=target+Vector(offset);o.rotation_euler=(target-o.location).to_track_quat('-Z','Y').to_euler()
 output=ROOT/('detail_'+label+'.png');scene.render.filepath=str(output);bpy.ops.render.render(write_still=True);receipts.append({'label':label,'source_blend':str(path),'source_blend_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'image':output.name,'image_sha256':hashlib.sha256(output.read_bytes()).hexdigest()});(ROOT/'render-comparison.json').write_text(json.dumps(dict(settings,renders=receipts),indent=2));print('COMPARISON_RENDER_COMPLETE',label,flush=True)
print('BOTH_COMPARISON_RENDERS_COMPLETE',flush=True)
