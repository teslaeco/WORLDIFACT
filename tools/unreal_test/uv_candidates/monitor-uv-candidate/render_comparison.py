"""CPU-only matched-geometry diagnostic: before/after UV, same seed and lighting."""
import bpy,json,hashlib,math
from pathlib import Path
from mathutils import Vector
ROOT=Path(__file__).resolve().parent
plan=json.loads((ROOT/'uv-repair-plan.json').read_text())
bpy.ops.wm.open_mainfile(filepath=str(ROOT.parent/'music-assets/studio-monitor/studio-monitor.blend'))
o=bpy.data.objects['Monitor dense wood enclosure'];ev=o.evaluated_get(bpy.context.evaluated_depsgraph_get());me=ev.to_mesh();me.calc_loop_triangles()
original={r['triangle']:[tuple(me.uv_layers.active.data[l].uv) for l in me.loop_triangles[r['triangle']].loops] for r in plan};ev.to_mesh_clear()
bpy.ops.wm.open_mainfile(filepath=str(ROOT/'studio-monitor-uv-candidate.blend'))
o=bpy.data.objects['Monitor dense wood enclosure'];me=o.data;me.calc_loop_triangles();uv=me.uv_layers.active.data
candidate={r['triangle']:[tuple(uv[l].uv) for l in me.loop_triangles[r['triangle']].loops] for r in plan}
for ob in bpy.context.scene.objects:
 if ob.type in {'MESH','CURVE','FONT'}:ob.hide_render=ob!=o
 for_update=False
for ob in list(bpy.data.objects):
 if ob.type=='LIGHT':bpy.data.objects.remove(ob,do_unlink=True)
# Isolate the enclosure to inspect its normally partly obscured bass-reflex edge.
pts=[o.matrix_world@me.vertices[v].co for r in plan for v in me.loop_triangles[r['triangle']].vertices if me.vertices[v].co.x<0]
center=sum(pts,Vector())/len(pts)
cam=bpy.context.scene.camera;cam.data.type='ORTHO';cam.data.ortho_scale=.031
cam.location=center+Vector((.018,-.095,.035));cam.rotation_euler=(center-cam.location).to_track_quat('-Z','Y').to_euler()
for name,delta,power,size in [('Detail key',(.025,-.18,.15),32,.14),('Detail fill',(-.12,-.12,.025),18,.16)]:
 data=bpy.data.lights.new(name,'AREA');data.energy=power;data.shape='DISK';data.size=size
 light=bpy.data.objects.new(name,data);bpy.context.collection.objects.link(light);light.location=center+Vector(delta);light.rotation_euler=(center-light.location).to_track_quat('-Z','Y').to_euler()
scene=bpy.context.scene;scene.render.engine='CYCLES';scene.cycles.device='CPU';scene.cycles.samples=64;scene.cycles.use_denoising=False;scene.cycles.seed=37;scene.render.threads_mode='FIXED';scene.render.threads=2
scene.render.resolution_x=1024;scene.render.resolution_y=1024;scene.render.resolution_percentage=100;scene.render.image_settings.file_format='PNG';scene.render.image_settings.color_mode='RGB';scene.render.film_transparent=False
scene.world.use_nodes=True;scene.world.node_tree.nodes['Background'].inputs['Color'].default_value=(.06,.06,.06,1);scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value=.3
scene.view_settings.view_transform='AgX';scene.view_settings.look='AgX - Medium High Contrast';scene.view_settings.exposure=0
settings={'status':'candidate_pending_visual_and_engine_review','diagnostic':'Isolated wood enclosure, left bass-reflex bevel; matched baked geometry and normals in both frames','geometry_note':'The master has a documented custom-normal quantization difference; it is identical in both comparison images, so the pair isolates UV changes.','camera_location':list(cam.location),'camera_rotation':list(cam.rotation_euler),'ortho_scale':cam.data.ortho_scale,'center':list(center),'resolution':[1024,1024],'samples':64,'seed':37,'device':'CPU','threads':2,'texture_resolution_unchanged':True,'unreal_verified':False}
for name,values in [('before',original),('after',candidate)]:
 for ti,coords in values.items():
  for l,v in zip(me.loop_triangles[ti].loops,coords):uv[l].uv=v
 me.update();bpy.context.view_layer.update();scene.cycles.seed=37;scene.render.filepath=str(ROOT/f'detail-{name}.png');bpy.ops.render.render(write_still=True)
 settings[name]={'file':f'detail-{name}.png','sha256':hashlib.sha256((ROOT/f'detail-{name}.png').read_bytes()).hexdigest()}
(ROOT/'render-comparison-receipt.json').write_text(json.dumps(settings,indent=2)+'\n')
print('MATCHED_UV_COMPARISON_COMPLETE',flush=True)
