from pathlib import Path
import json,hashlib
BASE=Path(__file__).resolve().parents[1]
PREFIX='canopy-flight/'
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
g=json.loads((BASE/'evidence/geometry.json').read_text())
viewset=json.loads((BASE/'evidence/views.json').read_text());assert viewset['glb_sha256']==g['glb_sha256']
glb=BASE/'models/ram-air-canopy/ram-air-canopy.glb';blend=glb.with_suffix('.blend')
views=[]
labels=['Front','Back','Left','Right','Top','Bottom','Front left','Front right','Back left','Back right']
for row,label in zip(viewset['views'],labels,strict=True):
 f=BASE/'renders/ram-air-canopy'/row['file'];assert sha(f)==row['sha256']
 views.append({'label':label,'path':PREFIX+str(f.relative_to(BASE)),'source_png_sha256':row['sha256'],'source_dimensions':row['pixels'],'source_sha256':sha(glb),'camera_direction':row['camera_direction_blender']})
asset={'id':'ram-air-canopy','name':'Skrzydło paralotni · 42 komory','description':'Czasza ripstop z 43 żebrami, 123 otworami w żebrach, kaskadami linek i pętlami dopasowanymi do dłoni siedzącego pilota.','triangles':g['triangle_count'],'mesh_objects':g['mesh_count'],'glb':PREFIX+str(glb.relative_to(BASE)),'blend':PREFIX+str(blend.relative_to(BASE)),'coordinate_frame':'z_up_front_positive_y','glb_sha256':sha(glb),'glb_bytes':glb.stat().st_size,'blend_sha256':sha(blend),'blend_bytes':blend.stat().st_size,'views':views,'material_status':'15 materiałów, w tym nylon z fizyczną skalą mapowania, mapą normalnych i chropowatości.','unreal_verified':False}
(BASE/'assets.json').write_text(json.dumps({'assets':[asset]},indent=2,ensure_ascii=False))
