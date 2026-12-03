"""Sample all 8760 hourly ERA5 low, middle and high cloud fields on a 5° geographic lattice.

Read only source bytes covering selected latitude rows from Open-Meteo's public
S3 copy of ERA5. Every row is decoded by the reference OM reader. Cache valid
partial results and restart safely. Time is UTC, nearest native point, %, no interpolation.
"""
import argparse,hashlib,json,os,subprocess,sys
from datetime import datetime,timezone,timedelta
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
from xml.etree import ElementTree as ET
import numpy as np
from omfiles import OmFileReader
ROOT=Path(__file__).resolve().parent
TMP=ROOT/'tmp'/'annual'; TMP.mkdir(parents=True,exist_ok=True)
OUT=ROOT/'out'; OUT.mkdir(parents=True,exist_ok=True)
B='https://openmeteo.s3.amazonaws.com'
LAYERS=('low','mid','high')
LAT=np.arange(-87.5,90,5,dtype='f8')
LON=np.arange(-177.5,180,5,dtype='f8')
Y=np.int32((LAT+90)*4); X=np.int32((LON+180)*4)
START=datetime(2025,1,1,tzinfo=timezone.utc);EPOCH=datetime(1970,1,1,tzinfo=timezone.utc)
FIRST=int((START-EPOCH).total_seconds()//3600)
class Needed(Exception):pass
def get(url,target,r=None,timeout='65'):
 args=['curl','-fsSL','--connect-timeout','15','--max-time',timeout,'--retry','4','--retry-delay','2']
 if r:
  start,end=r;args+=['--range',f'{start}-{end-1}'];url+=f'?wf2025={start}-{end-1}'
 p=target.with_suffix(target.suffix+'.part')
 subprocess.run(args+[url,'-o',str(p)],check=True,stderr=subprocess.PIPE)
 if r and p.stat().st_size != end-start:raise ValueError(f'Range mismatch {r}')
 p.replace(target)
def sources(layer):
 path=TMP/(layer+'-keys.xml')
 if not path.exists():get(B+f'/?list-type=2&prefix=data/copernicus_era5/cloud_cover_{layer}/chunk_&max-keys=1000',path)
 entries=ET.parse(path).findall('{*}Contents')
 return {int(x.findtext('{*}Key').rsplit('_',1)[1][:-3]):{'size':int(x.findtext('{*}Size')),'etag':x.findtext('{*}ETag').strip('"'),'key':x.findtext('{*}Key')} for x in entries}
class RemoteRanges:
 def __init__(self,folder,meta):
  self.meta=meta;self.n=meta['size'];self.url=B+'/'+meta['key'];self.folder=folder
  self.regions=[]
  for lo,hi in ((0,512),(self.n-1048576,self.n)):
   p=folder/str(lo)
   if not p.exists():get(self.url,p,(lo,hi))
   self.regions.append((lo,hi,p.read_bytes()))
  self.hole=None
 def size(self,path):return self.n
 def cat_file(self,path,start=None,end=None,**kwargs):
  for lo,hi,b in self.regions:
   if start>=lo and end<=hi:return b[start-lo:end-lo]
  self.hole=(start,end)
  raise Needed()
 def block(self,row,reader):
  bounds=[]
  for x in (0,1439):
   self.hole=None
   try:reader[int(row),int(x),:]
   except Exception:
    if self.hole is None:raise
    bounds.append(self.hole)
  if not bounds: return None
  lo=min(x[0] for x in bounds);hi=max(x[1] for x in bounds)
  if len(bounds)==1:
   # The other end of this row was already in header or trailer cache.
   if row<360:lo=0
   else:hi=self.n
  lo=max(lo-4096,0);hi=min(hi+4096,self.n)
  path=self.folder/f'row-{int(row)}'
  if not path.exists():get(self.url,path,(lo,hi))
  return (lo,hi,path.read_bytes())
def ingest(layer,k,meta):
 output=TMP/f'{layer}-{k}.npz'
 if output.exists():return
 folder=TMP/f'{layer}-{k}'; folder.mkdir(exist_ok=True)
 fs=RemoteRanges(folder,meta);reader=OmFileReader.from_fsspec(fs,'era')
 if tuple(reader.shape)!=(721,1440,504) or tuple(reader.chunks)!=(1,6,504):raise ValueError((reader.shape,reader.chunks))
 data=np.full((504,len(Y),len(X)),255,dtype='u1')
 for j,row in enumerate(Y):
  extra=fs.block(row,reader)
  if extra:fs.regions.append(extra)
  full=reader[int(row),:,:]
  a=full.reshape(1440,504)[X].T
  valid=np.isfinite(a)
  if (a[valid].min(initial=0)<0 or a[valid].max(initial=0)>100):raise ValueError('ERA5 coverage outside [0,100]')
  data[:,j,:]=np.where(valid,np.rint(a),255).astype('u1')
  if extra:fs.regions.pop()
  if extra:(folder/f'row-{int(row)}').unlink()
 reader.close()
 tmp=output.with_suffix('.part.npz');np.savez_compressed(tmp,cloud=data);tmp.replace(output)
 print('verified',layer,k,data.shape,int(np.sum(data==255)),flush=True)
def export():
 monthoff=0;months=[]; hashes={}
 for month in range(1,13):
  t=datetime(2025,month,1,tzinfo=timezone.utc); next_t=datetime(2025+(month==12),month%12+1,1,tzinfo=timezone.utc)
  hours=int((next_t-t).total_seconds()/3600)
  a=np.zeros((hours,3,len(Y),len(X)),dtype='u1')
  for h in range(hours):
   index=FIRST+monthoff+h; block=index//504
   if h==0 or block!=prev:chunk=[np.load(TMP/f'{layer}-{block}.npz')['cloud'] for layer in LAYERS]
   for level in range(3):a[h,level]=chunk[level][index%504]
   prev=block
  name=f'clouds-2025-{month:02d}.bin';(OUT/name).write_bytes(a.tobytes())
  dig=hashlib.sha256(a.tobytes()).hexdigest()
  months.append({'file':name,'first_hour':monthoff,'hours':hours,'shape':list(a.shape),'bytes':a.nbytes,'sha256':dig,'missing_samples':int((a==255).sum())})
  monthoff+=hours
 assert monthoff==8760
 sources_by_layer={l:{str(k):v for k,v in sources(l).items() if FIRST//504<=k<=(FIRST+8759)//504} for l in LAYERS}
 (OUT/'clouds-sources.json').write_text(json.dumps(sources_by_layer,indent=2))
 desc={'product':'Copernicus C3S ERA5 via Open-Meteo public AWS (CC BY 4.0)','year':2025,'start':'2025-01-01T00:00:00Z','step_hours':1,'hours':8760,'latitude':LAT.tolist(),'longitude':LON.tolist(),'layers':list(LAYERS),'layer_definitions':'ECMWF low p > 0.8 surface pressure, middle 0.45–0.8, high p < 0.45. Layer-integrated cover, not density or top altitude.','native_resolution':'0.25°','sampling':'One native ERA5 grid point every 5 degrees, no interpolation and no cell averaging','encoding':{'dtype':'uint8','order':['hour','layer','latitude','longitude'],'unit':'percent','missing':255},'files':months,'sources':'clouds-sources.json','citation':'Copernicus Climate Change Service (C3S), ERA5 hourly data on single levels, DOI:10.24381/cds.adbb2d47; Open-Meteo CC BY 4.0 re-encoding.'}
 (OUT/'clouds.json').write_text(json.dumps(desc,indent=2));print('8760 finished',flush=True)
if __name__=='__main__':
 pars=argparse.ArgumentParser();pars.add_argument('--jobs',type=int,default=6);pars.add_argument('--first-only',action='store_true');args=pars.parse_args()
 jobs=[]
 for l in LAYERS:
  catalog=sources(l)
  for k in range(FIRST//504,(FIRST+8759)//504+1):jobs.append((l,k,catalog[k]))
 if args.first_only:jobs=jobs[:1]
 # Complete overlapping periods first so that a reboot retains contiguous coverage.
 jobs.sort(key=lambda x:x[1])
 with ThreadPoolExecutor(args.jobs) as ex:
  for f in as_completed([ex.submit(ingest,*j) for j in jobs]):f.result()
 if not args.first_only:export()
