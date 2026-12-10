import csv, io, json, hashlib, math, sys, urllib.request as req
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
import numpy as np
REV='b139209dea2aa07414891597ac8aa59a450e1d2d'
BASE='https://raw.githubusercontent.com/Terraforming-Planet/Polar-Sun-Moon-Analysis/'+REV+'/experiments/experiment_001_pond_forest_kuchnia/'
def fetch(url):
    for attempt in range(3):
        try:
            with req.urlopen(url,timeout=40) as response: return response.read()
        except OSError:
            if attempt==2: raise
def measure(row):
    season,r=row
    out=dict(season=season,year=r['year'],date=r['date'],id=r['item_id'],status=r['status'])
    if r['status']!='ok':return out
    name=r['year']+'_'+r['date']+'_'+r['platform']+'_'+r['native_resolution_m']+'m_2km_native.png'
    url=BASE+'seasonal_evidence/'+season+'/images/'+name
    try:
        raw=fetch(url)
        a=np.asarray(Image.open(io.BytesIO(raw)).convert('RGB')).mean(axis=2)
        h,w=a.shape
        y,x=np.ogrid[:h,:w]
        dx=(x+.5)*2000/w-1000-(19.000140-19.010717)*111320*math.cos(math.radians(53.594595))
        dy=1000-(y+.5)*2000/h-(53.594595-53.591400)*111320
        d=dx*dx+dy*dy
        inner=a[d<=70**2]; ring=a[(d>=120**2)&(d<=200**2)]
        out.update(url=url,sha256=hashlib.sha256(raw).hexdigest(),inner_n=int(inner.size),ring_n=int(ring.size),delta_DN=round(float(np.median(inner)-np.median(ring)),2),water_ha=None)
    except Exception as e:out.update(error=str(e))
    return out
rows=[]
for season in ['spring','autumn']:
    index=fetch(BASE+'seasonal_evidence/'+season+'/scene_index.csv').decode()
    rows.extend((season,r) for r in csv.DictReader(io.StringIO(index)))
with ThreadPoolExecutor(8) as pool: print(json.dumps(list(pool.map(measure,rows))))
