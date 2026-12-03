"""Memory-bounded inspection renders; does not modify the native 8K master."""
import bpy,json
from pathlib import Path
from mathutils import Vector
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'renders';OUT.mkdir(exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(ROOT/'coastal-world-8k-material-study.blend'))
sc=bpy.context.scene
sc.render.use_simplify=True
sc.render.simplify_subdivision_render=6
sc.cycles.texture_limit_render='4096'
sc.render.threads_mode='FIXED';sc.render.threads=2
sc.cycles.samples=96;sc.cycles.use_denoising=False
settings={'master_texture_resolution':8192,'inspection_render_texture_cache_limit':4096,'geometry_decimated':False,'reason':'Full 8K render process exited137 twice during texture allocation; retain native8K master and render inspection with a4K texture cache.','engine':'Blender Cycles CPU','samples':96,'denoise':False,'status':'rendering','images':[]}
(ROOT/'preview-settings.json').write_text(json.dumps(settings,indent=2))
sc.render.filepath=str(OUT/'coastal-world-8k-master-preview.png')
bpy.ops.render.render(write_still=True)
settings['images'].append('renders/coastal-world-8k-master-preview.png')
(ROOT/'preview-settings.json').write_text(json.dumps(settings,indent=2))
cam=sc.camera;cam.location=(7.1,-13,9.0);target=Vector((3.5,-8,7.3))
cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler();cam.data.lens=60
sc.render.resolution_x=1200;sc.render.resolution_y=1400
sc.render.filepath=str(OUT/'coastal-viewpoint-8k-master-preview.png')
bpy.ops.render.render(write_still=True)
settings['images'].append('renders/coastal-viewpoint-8k-master-preview.png');settings['status']='complete'
(ROOT/'preview-settings.json').write_text(json.dumps(settings,indent=2))
print('INSPECTION_PREVIEWS_COMPLETE',flush=True)
