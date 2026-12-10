import urllib.request as u, urllib.parse as p, json,time,csv,sys
from concurrent.futures import ThreadPoolExecutor
from osgeo import gdal,osr
import numpy as np
gdal.UseExceptions()
gdal.SetConfigOption('GDAL_DISABLE_READDIR_ON_OPEN','EMPTY_DIR')
gdal.SetConfigOption('GDAL_HTTP_TIMEOUT','15')
gdal.SetConfigOption('CPL_VSIL_CURL_USE_HEAD','NO')
gdal.SetConfigOption('GDAL_HTTP_MULTIRANGE','SERIAL')
gdal.PushErrorHandler('CPLQuietErrorHandler')
def get(url):
    for n in range(3):
        try:return json.load(u.urlopen(url,timeout=45))
        except OSError:
            if n==2:raise
url='https://planetarycomputer.microsoft.com/api/stac/v1/search?'+p.urlencode(dict(collections='landsat-c2-l2',bbox='18.9963,53.5923,19.0040,53.5969',datetime='1982-01-01T00:00:00Z/2026-12-10T23:59:59Z',limit=250,fields='id,properties.datetime,assets.qa_pixel.href,links'))
items={}
while url:
    doc=get(url)
    for s in doc['features']:items[s['id']]=(s['properties']['datetime'],s['assets']['qa_pixel']['href'])
    url=next((l['href'] for l in doc['links'] if l['rel']=='next'),None)
if len(sys.argv)==3 and sys.argv[1]=='--retry-jsonl':
    with open(sys.argv[2]) as previous:
        failed={r[0] for line in previous if line.strip() for r in [json.loads(line)] if r[2] is None}
    items={key:value for key,value in items.items() if key in failed}
token=get('https://planetarycomputer.microsoft.com/api/sas/v1/token/landsat-c2-l2?x='+str(int(time.time())))['token']
w=osr.SpatialReference();w.ImportFromEPSG(4326);w.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
t=osr.SpatialReference();t.ImportFromEPSG(2180)
t.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
X,Y,_=osr.CoordinateTransformation(w,t).TransformPoint(19.000140,53.594595)
def sample(pair):
    id,(date,url)=pair
    try:
        ds=gdal.Open('/vsicurl/'+url+'?'+token)
        out=gdal.Warp('',ds,format='MEM',dstSRS='EPSG:2180',outputBounds=(X-250,Y-250,X+250,Y+250),width=50,height=50,resampleAlg='near',dstNodata=1)
        a=out.ReadAsArray().astype('uint16')
        valid=(a&63)==0
        return [id,date[:10],int(valid.sum()),int((valid&((a&128)!=0)).sum())]
    except Exception as e:return [id,date[:10],None,None]
with ThreadPoolExecutor(12) as ex:
    for row in ex.map(sample,sorted(items.items())):print(json.dumps(row),flush=True)
