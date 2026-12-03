from pathlib import Path
import bpy, json, hashlib
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
root=Path(__file__).resolve().parent;out=root/'instrument';views=out/'views';views.mkdir(exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(out/'splot-37.blend'));s=bpy.context.scene;c=s.camera
geo=json.loads((out/'geometry.json').read_text());c.data.type='ORTHO';center=Vector((0,0,.044));s.render.image_settings.file_format='PNG'
dirs={'hero':[.38,-1,.74],'interactive-top':[0,0,1],'front':[0,-1,0],'back':[0,1,0],'left':[-1,0,0],'right':[1,0,0],'top':[0,0,1],'bottom':[0,0,-1],'diagonal-front-left':[-1,-1,.72],'diagonal-front-right':[1,-1,.72],'diagonal-back-left':[-1,1,.72],'diagonal-back-right':[1,1,.72]}
receipt=[]
for name,d in dirs.items():
 hero=name in ['hero','interactive-top']
 s.render.resolution_x=1400 if hero else 850;s.render.resolution_y=660 if name=='interactive-top' else (870 if hero else 590)
 c.data.ortho_scale=.79 if name=='interactive-top' else (.88 if name not in ['left','right'] else .48)
 c.location=center+Vector(d).normalized()*2
 if name in ['top','interactive-top']:c.rotation_euler=(0,0,0)
 else:c.rotation_euler=(center-c.location).to_track_quat('-Z','Y').to_euler()
 bpy.context.view_layer.update();s.cycles.samples=64 if hero else 28;s.cycles.adaptive_threshold=.055
 path=out/(name+'.png') if hero else views/(name+'.png')
 if name=='interactive-top':
  def project(x,y):
   p=world_to_camera_view(s,c,Vector((x,y,.073)));return [round(p.x,7),round(1-p.y,7)]
  hits=[]
  for note,pt in geo['note_centres'].items():
   sharp=int(note)%12 in (1,3,6,8,10)
   half=.0062 if sharp else .01150
   top=.026 if sharp else -.057;bottom=-.055 if sharp else -.144
   x,_=pt;a=project(x-half,top);b=project(x+half,bottom)
   hits.append(dict(note=int(note),x=a[0],y=a[1],w=round(b[0]-a[0],7),h=round(b[1]-a[1],7),sharp=sharp))
  (root/'station'/'keys.json').write_text(json.dumps(sorted(hits,key=lambda k:k['note']),indent=2))
 s.render.filepath=str(path);bpy.ops.render.render(write_still=True)
 if not hero:
  receipt.append(dict(view=name,camera_direction=d,image=str(path.relative_to(root)),source_sha256=geo['sha256'],image_sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
  (out/'views.json').write_text(json.dumps(receipt,indent=2))
