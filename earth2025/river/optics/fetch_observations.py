"""Crop original Sentinel-2 bands on a shared native 10-m UTM grid around Nazaré."""
import json, subprocess, os,sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from pyproj import Transformer
BASE=Path(__file__).resolve().parent
stac = Path(sys.argv[1]) if len(sys.argv)>1 else BASE/'stac.json'
items=json.loads(stac.read_text())['features']
wanted={'S2A_29SMD_20250329_2_L2A','S2B_29SMD_20250329_1_L2A'}
items=[x for x in items if x['id'] in wanted]
tr=Transformer.from_crs(4326,32629,always_xy=True)
x,y=tr.transform(-9.084,39.604);x=round(x/20)*20;y=round(y/20)*20
bb=[x-4000,y+2500,x+4000,y-2500]
print(bb,flush=True)
bands=['blue','red','green','scl']
def acquire(job):
 item,b=job
 url=item['assets'][b]['href'];path=BASE/(item['id']+'-'+b+'.tif')
 cmd=['gdal_translate','-q','--config','GDAL_DISABLE_READDIR_ON_OPEN','EMPTY_DIR','--config','CPL_VSIL_CURL_ALLOWED_EXTENSIONS','.tif','--config','GDAL_HTTP_TIMEOUT','60','--config','GDAL_HTTP_MAX_RETRY','2','-r','nearest','-tr','10','10','-projwin',*[str(a) for a in bb],'-co','COMPRESS=DEFLATE','/vsicurl/'+url,str(path)]
 if not path.exists():
  r=subprocess.run(cmd,capture_output=True)
  if r.returncode:raise RuntimeError(r.stderr.decode()[-600:])
 print(path.name,path.stat().st_size,flush=True)
 return {'name':b,'item':item['id'],'datetime':item['properties']['datetime'],'asset':url,'path':path.name,'scale':'10 m for visible bands; original SCL nearest-neighbour expanded from 20 m','projection':'EPSG:32629','bbox_left_top_right_bottom':bb}
with ThreadPoolExecutor(max_workers=4) as ex:src=list(ex.map(acquire,[(i,b) for i in items for b in bands]))
(BASE/'source.json').write_text(json.dumps(src,indent=2))
