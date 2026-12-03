"""Add tile-free approximate pore normal/roughness maps in the original anatomical UV atlas."""
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter
base=Path(__file__).resolve().parent
assets=base.parents[1]/'pilot-candidate'/'assets'/'skins'
for role,skin in [('harbour-mechanic','middleage_asian_male'),('coastal-sound-engineer','young_african_female')]:
 rgb=np.array(Image.open(next((assets/skin).glob('*diffuse*.png'))).convert('RGB'),dtype='f')/255
 luma=rgb@np.array([.2126,.7152,.0722],dtype='f')
 # Source albedo retains variation within the individual's originally mapped face.
 detail=luma-gaussian_filter(luma,1.45)
 gain=np.array([.84,.80,.78]) if role=='harbour-mechanic' else np.array([.98,.98,.98])
 col=np.clip((rgb+detail[:,:,None]*.33)*gain,0,1)
 Image.fromarray(np.uint8(col*255)).save(base/'textures'/(role+'-albedo.jpg'),quality=97,subsampling=0)
 rng=np.random.default_rng(1823 if role=='harbour-mechanic' else 1831)
 noise=rng.random(luma.shape,dtype='f')
 pores=gaussian_filter((noise>.915).astype('f'),.53)
 height=detail*.32-(pores-pores.mean())*.12
 dy,dx=np.gradient(height)
 v=np.dstack((-dx*3,dy*3,np.ones_like(dx)));v/=np.linalg.norm(v,axis=2)[:,:,None]
 Image.fromarray(np.uint8((v*.5+.5)*255)).save(base/'textures'/(role+'-normal.png'))
 rough=np.clip(.49+pores*.07+.085*(luma-.45)+.23*detail,.42,.67)
 Image.fromarray(np.uint8(rough*255)).save(base/'textures'/(role+'-roughness.png'))
