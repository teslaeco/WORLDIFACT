"""Derive web panoramas and the game light from the same unclipped photographed sky."""
from pathlib import Path
import bpy, numpy as np, json, hashlib
D=Path(__file__).resolve().parents[1]/'sky'
im=bpy.data.images.load(str(D/'kloppenheim-01-dawn-4k.hdr'))
w,h=im.size[:];rgba=np.empty(w*h*4,dtype='f');im.pixels.foreach_get(rgba)
rgb=rgba.reshape(h,w,4)[:,:,:3];lum=rgb@np.array([.2126,.7152,.0722])
yy,xx=np.indices((h,w));above=yy>h*.513
threshold=np.quantile(lum[above],.9995);weight=np.where(above,np.maximum(lum-threshold,0),0)
latitude=((yy+.5)/h-.5)*np.pi;longitude=((xx+.5)/w-.5)*2*np.pi
direction=[np.sum(weight*component)/weight.sum() for component in (np.cos(longitude)*np.cos(latitude),np.sin(latitude),np.sin(longitude)*np.cos(latitude))]
direction=(direction/np.linalg.norm(direction)).tolist()
sc=bpy.context.scene;sc.view_settings.view_transform='AgX';sc.view_settings.exposure=.0
sc.render.image_settings.file_format='JPEG';sc.render.image_settings.quality=93
for size in [4096,2048]:
 if size!=w:im.scale(size,size//2)
 im.save_render(filepath=str(D/f'dawn-sky-{size}.jpg'),scene=sc)
provenance=json.loads((D/'provenance.json').read_text());provenance['artist']='Greg Zaal (original), Jarod Guest (sky edits)';provenance['web_variants']='4096x2048 and 2048x1024 AgX-tonemapped JPEG, generated from the verified HDR master';provenance['three_light_direction']=direction
(D/'provenance.json').write_text(json.dumps(provenance,indent=2))
print('Peak sky direction',direction)
