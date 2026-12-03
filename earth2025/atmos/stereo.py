"""Cloud-top plane sweep over original geostationary fixed-grid images, US, 2025-03-14."""
from pathlib import Path
import numpy as np
import h5py
from scipy.ndimage import map_coordinates, gaussian_filter
ROOT=Path(__file__).resolve().parent
class Camera:
 def __init__(self,key):
  self.f=h5py.File(ROOT/'raw'/f'{key}.nc')
  self.proj=self.f['goes_imager_projection'].attrs
  self.lon0=float(self.proj['longitude_of_projection_origin'][0])
  self.a=float(self.proj['semi_major_axis'][0]);self.b=float(self.proj['semi_minor_axis'][0]);self.H=float(self.proj['perspective_point_height'][0])+self.a
  self.x=self.axis('x');self.y=self.axis('y');self.col=0;self.row=0
 def axis(self,name):
  a=self.f[name];return a[:].astype('f8')*float(a.attrs['scale_factor'][0])+float(a.attrs['add_offset'][0])
 def project(self,lat,lon,h):
  phi=np.deg2rad(lat);dl=np.deg2rad(lon-self.lon0);e2=1-(self.b/self.a)**2
  n=self.a/np.sqrt(1-e2*np.sin(phi)**2)
  p=(n+h)*np.cos(phi)
  dx=self.H-p*np.cos(dl); dy=p*np.sin(dl); dz=(n*(1-e2)+h)*np.sin(phi)
  x=np.arcsin(dy/np.sqrt(dx**2+dy**2+dz**2));y=np.arctan2(dz,dx)
  return (y-self.y[0])/(self.y[1]-self.y[0]),(x-self.x[0])/(self.x[1]-self.x[0])
 def read(self,name,lat,lon,h=18000):
  r0,c0=self.project(lat,lon,0);rh,ch=self.project(lat,lon,h)
  self.row=max(0,int(min(r0.min(),rh.min()))-4);self.col=max(0,int(min(c0.min(),ch.min()))-4)
  re=min(len(self.y),int(max(r0.max(),rh.max()))+5);ce=min(len(self.x),int(max(c0.max(),ch.max()))+5)
  a=self.f[name]; vals=a[self.row:re,self.col:ce];valid=vals!=a.attrs['_FillValue'][0]
  if 'valid_range' in a.attrs:valid&=(vals>=a.attrs['valid_range'][0])&(vals<=a.attrs['valid_range'][1])
  if name=='HT':valid&=self.f['DQF'][self.row:re,self.col:ce]==0
  if name=='CMI':valid&=self.f['DQF'][self.row:re,self.col:ce]==0
  self.data=vals.astype('f4')*float(a.attrs.get('scale_factor',[1])[0])+float(a.attrs.get('add_offset',[0])[0]);self.data[~valid]=np.nan
 def image(self,lat,lon,h,order=1):
  r,c=self.project(lat,lon,h)
  return map_coordinates(self.data,[r-self.row,c-self.col],order=order,mode='constant',cval=np.nan,prefilter=False)
def overview():
 e=Camera('height');w=Camera('west');east=Camera('east'); lat,lon=np.mgrid[25:49.01:.125,-118:-84:.125];e.read('HT',lat,lon); h=e.image(lat,lon,0,0);rw,cw=w.project(lat,lon,0);valid_w=(rw>0)&(rw<len(w.y)-1)&(cw>0)&(cw<len(w.x)-1)
 print('overlap',lon[valid_w].min(),lon[valid_w].max(),'north',lat[valid_w].min(),lat[valid_w].max())
 for ln in range(-117,-86,3):
  for lt in range(28,46,3):
   mask=(lon>=ln)&(lon<ln+3)&(lat>=lt)&(lat<lt+3)&valid_w; vals=h[mask];cnt=((vals>3000)&(vals<18000)).sum()
   if cnt>200:print(lt,ln,'height points',cnt,'median',np.nanmedian(vals))
if __name__=='__main__':overview()

def smooth(a,sigma=3):
 return gaussian_filter(a,sigma,mode='nearest')
def match():
 import json
 from PIL import Image
 east=Camera('east');west=Camera('west');ref=Camera('height')
 lat=np.linspace(35.5,31,451);lon=np.linspace(-114,-108,601); xx,yy=np.meshgrid(lon,lat)
 for cam,name in [(east,'CMI'),(west,'CMI'),(ref,'HT')]:cam.read(name,yy,xx)
 heights=np.arange(0,18001,500)
 scores=[]; supports=[]; r_e=east.image(yy,xx,0);r_w=west.image(yy,xx,0)
 for h in heights:
  a,b=east.image(yy,xx,h),west.image(yy,xx,h);valid=np.isfinite(a)&np.isfinite(b)
  a=np.nan_to_num(a);b=np.nan_to_num(b)
  ma,mb=smooth(a),smooth(b)
  va=np.maximum(smooth(a*a)-ma*ma,0);vb=np.maximum(smooth(b*b)-mb*mb,0)
  den=np.sqrt(va*vb)
  ncc=(smooth(a*b)-ma*mb)/np.maximum(den,1e-6)
  good=(smooth(valid.astype('f4'))>.995)&(va>.00032)&(vb>.00032)
  scores.append(np.where(good,np.clip(ncc,-1,1),-2))
 scores=np.stack(scores); idx=np.argmax(scores,axis=0);best=np.max(scores,axis=0)
 second=np.max(np.where(abs(np.arange(len(heights))[:,None,None]-idx[None,...])>2,scores,-2),axis=0)
 h=heights[idx].astype('f4');im=east.image(yy,xx,h)
 valid=(best>=.76)&(best-second>=.05)&(h>=3000)&(h<18000)&(im>.19)
 # Reference ACHA pixels are on the east fixed grid; account for the parallax of the
 # estimated cloud top, rather than comparing apparent ground-projected coordinates.
 reference=ref.image(yy,xx,h,order=0)
 gt=valid&np.isfinite(reference)&(reference>0)
 err=(h-reference)[gt]
 keep_cloud=gt # only display as a measured cloud where the operational cloud retrieval accepted the pixel
 h[~keep_cloud]=np.nan
 np.savez_compressed(ROOT/'out'/'goes-stereo-20250314.npz',latitude=lat.astype('f4'),longitude=lon.astype('f4'),stereo_height_m=h,acha_height_m=np.where(keep_cloud,reference,np.nan).astype('f4'),ncc=np.where(keep_cloud,best,np.nan).astype('f2'),east_apparent_reflectance=r_e.astype('f2'),west_apparent_reflectance=r_w.astype('f2'),east_matched_reflectance=np.where(keep_cloud,im,np.nan).astype('f2'),stereo_candidate_height_m=np.where(valid,heights[idx],np.nan).astype('f4'))
 rmse=float(np.sqrt(np.mean(err**2)));diag={'n':int(keep_cloud.sum()),'candidates':int(valid.sum()),'all_pixels':int(xx.size),'median_height_m':float(np.nanmedian(h)),'median_error_m':float(np.median(err)),'median_absolute_difference_m':float(np.median(abs(err))),'rmse_m':rmse,'p90_absolute_difference_m':float(np.percentile(abs(err),90)),'latitude_bounds_deg':[float(lat[-1]),float(lat[0])],'longitude_bounds_deg':[float(lon[0]),float(lon[-1])],'height_step_m':500,'note':'Pixel comparisons are spatially correlated. Comparison uses the separate ABI East infrared ACHA algorithm (DQF=0) on the same satellite. This is not in-situ truth.'}
 (ROOT/'out'/'stereo-validation.json').write_text(json.dumps(diag,indent=2))
 for k,a in [('east',r_e),('west',r_w)]:
  rgb=np.uint8(np.round(255*np.clip(np.nan_to_num(a),0,1)**.45))
  Image.fromarray(rgb).save(ROOT/'out'/f'abi-{k}-20250314.png')
 print(diag,flush=True)
if __name__=='__main__':match()
