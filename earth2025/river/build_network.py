"""Build a range-addressed global river routing index from the official GEOGLOWS tables."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path

import duckdb
import numpy as np

ROOT = Path(__file__).resolve().parent
NODATA = -2147483648
SITES = [
 ("Wisła – Grudziądz",53.48839,18.74183), ("Ren – Kolonia",50.941,6.967),
 ("Dunaj – Budapeszt",47.498,19.049), ("Łaba – Drezno",51.057,13.74),
 ("Loara – Nantes",47.204,-1.551), ("Pad – Pontelagoscuro",44.89,11.606),
 ("Ebro – Tortosa",40.814,0.52), ("Wołga – Wołgograd",48.715,44.544),
 ("Nil – Luksor",25.695,32.637),("Kongo – Kisangani",.511,25.18),
 ("Niger – Niamey",13.506,2.105),("Zambezi – Tete",-16.154,33.582),
 ("Orange – Upington",-28.461,21.246),("Senegal – Bakel",14.901,-12.461),
 ("Amazonka – Óbidos",-1.926,-55.522),("Parana – Corrientes",-27.466,-58.841),
 ("Orinoko – Ciudad Bolívar",8.144,-63.548),("Magdalena – Barrancabermeja",7.066,-73.873),
 ("São Francisco – São Romão",-16.367,-45.068),("Madeira – Porto Velho",-8.756,-63.917),
 ("Missisipi – Vicksburg",32.312,-90.905),("Kolumbia – The Dalles",45.617,-121.139),
 ("Jukon – Pilot Station",61.932,-162.897),("Mackenzie – Norman Wells",65.29,-126.865),
 ("Święty Wawrzyniec – Montreal",45.502,-73.548),("Missouri – Hermann",38.709,-91.438),
 ("Ganges – Patna",25.626,85.143),("Brahmaputra – Guwahati",26.189,91.731),
 ("Indus – Sukkur",27.679,68.854),("Mekong – Kratie",12.483,106.017),
 ("Jangcy – Wuhan",30.579,114.30),("Huang He – Lanzhou",36.071,103.814),
 ("Lena – Jakuck",62.044,129.794),("Amur – Chabarowsk",48.48,135.049),
 ("Murray – Morgan",-34.035,139.674),("Waikato – Hamilton",-37.789,175.287),
 ("Fly – Kiunga",-6.121,141.293),("Ob – Salechard",66.531,66.574)
]
def sha(p):
 h=hashlib.sha256()
 with p.open("rb") as f:
  for b in iter(lambda:f.read(1048576),b""):h.update(b)
 return h.hexdigest()
def build(model, meta, out):
 out.mkdir(exist_ok=True,parents=True)
 db=duckdb.connect()
 db.execute("SET threads=2")
 db.execute("SET memory_limit='850MB'")
 db.execute("create view mdl as select m.LINKNO id,m.DSLINKNO ds,p.lat,p.lon,m.strmOrder ord,m.DSContArea/1e6 area from read_parquet('%s') m inner join read_parquet('%s') p using (LINKNO)"%(model.as_posix(), meta.as_posix()))
 d=db.sql("select * from mdl order by id").fetchnumpy()
 ids=d['id'].astype('i4'); ds=d['ds'].astype('i4'); lon=np.rint(d['lon']*1e5).astype('i4');lat=np.rint(d['lat']*1e5).astype('i4')
 order=d['ord'].astype('u1'); areas=d['area'].astype('f4')
 del d
 assert np.all(np.diff(ids)>0)
 ni=np.minimum(np.searchsorted(ids,ds),len(ids)-1)
 valid=(ds>0)&(ids[ni]==ds)
 ni[~valid]=-1
 assert np.all(np.isfinite(areas))
 # The outlet of one reach can coincide with the following reach's reported outlet.
 # Walk downstream through coincident positions instead of inventing a direction.
 resolved=np.zeros(len(ids),'u1'); enlon=np.full(len(ids),NODATA,'i4'); enlat=enlon.copy()
 current=ni.copy()
 for hop in range(10):
  ix=np.flatnonzero((resolved==0)&(current>=0)); j=current[ix]
  if not len(ix):break
  ok=(lon[j]!=lon[ix])|(lat[j]!=lat[ix])
  enlon[ix[ok]]=lon[j[ok]];enlat[ix[ok]]=lat[j[ok]];resolved[ix[ok]]=1
  current[ix[~ok]]=ni[j[~ok]]
 # For terminal outlets take the actual segment leading into the anchor, directed
 # from the strongest distinct upstream outlet towards the selected outlet.
 candidates=np.flatnonzero(valid)
 good=(resolved[ni[candidates]]==0)&((lon[candidates]!=lon[ni[candidates]])|(lat[candidates]!=lat[ni[candidates]]))
 up=candidates[good]; up=up[np.argsort(-areas[up],kind='stable')]
 _,idx=np.unique(ni[up],return_index=True); up=up[idx];down=ni[up]
 enlon[down]=lon[up];enlat[down]=lat[up];resolved[down]=2
 dtype=np.dtype([('id','<i4'),('ds','<i4'),('x','<i4'),('y','<i4'),('xe','<i4'),('ye','<i4'),('area','<f4'),('order','u1'),('kind','u1'),('padding','<u2')])
 assert dtype.itemsize==32
 tx=np.clip((lon+18000000)//1000000,0,35)
 ty=np.clip((lat+9000000)//1000000,0,17)
 key=ty*36+tx
 perm=np.argsort(key,kind='stable')
 k=key[perm];beg=np.r_[0,np.flatnonzero(k[1:]!=k[:-1])+1,len(k)]
 tiles={}
 pack=out/'river-network.bin'
 with pack.open('wb') as f:
  for start,end in zip(beg[:-1],beg[1:]):
   ix=perm[start:end];rec=np.zeros(len(ix),dtype=dtype)
   for nm,col in zip(dtype.names[:-1],[ids,ds,lon,lat,enlon,enlat,areas,order,resolved]):rec[nm]=col[ix]
   raw=gzip.compress(rec.tobytes(),compresslevel=5,mtime=0)
   x=int(tx[ix[0]]);y=int(ty[ix[0]])
   tiles[f'{x}/{y}']={'offset':f.tell(),'size':len(raw),'count':len(ix)}
   f.write(raw)
 counts=np.bincount(resolved,minlength=3)
 manifest={'version':1,'tile_degrees':10,'entry_bytes':32,'packed':'river-network.bin','byte_order':'little','compression':'gzip per tile','coordinate_scale':100000,'direction_kind':{'0':'unavailable','1':'from anchor to downstream outlet','2':'from preceding outlet to terminal anchor'},'valid_id_count':len(ids),'direction_counts':counts.tolist(),'network_sha256':sha(pack),'source':'https://registry.opendata.aws/geoglows-v2/','attribution':'Contains GEOGLOWS Hydrological Model v2 data, CC BY 4.0. Network topology joined to outlet coordinates and quantised by WORLDIFACT.','tiles':tiles}
 (out/'river-tiles.json').write_text(json.dumps(manifest,separators=(',',':')))
 reaches=[]
 for name,la,lo in SITES:
  cutoff=.12
  dx=(lon/1e5-lo)*math.cos(math.radians(la));dy=lat/1e5-la
  dist=np.hypot(dx,dy)
  within=np.flatnonzero((dist<cutoff)&(resolved==1))
  if not len(within): continue
  main=areas[within].max()
  close=within[areas[within]>main*.97]
  i=close[np.argmin(dist[close])]
  reaches.append({'id':int(ids[i]),'downstream_id':int(ds[i]),'name':name,'lat':lat[i]/1e5,'lon':lon[i]/1e5,'to_lat':enlat[i]/1e5,'to_lon':enlon[i]/1e5,'area_km2':float(areas[i]),'order':int(order[i]),'site_offset_km':round(float(dist[i])*111.2,2)})
 (out/'sites.json').write_text(json.dumps(reaches,ensure_ascii=False,indent=2))
 print(len(ids),counts,len(tiles),pack.stat().st_size,len(reaches),flush=True)
if __name__=='__main__':
 parser=argparse.ArgumentParser()
 parser.add_argument('model',type=Path);parser.add_argument('metadata',type=Path);parser.add_argument('out',nargs='?',type=Path,default=ROOT/'data')
 a=parser.parse_args();build(a.model,a.metadata,a.out)
