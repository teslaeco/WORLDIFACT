"""Fetch exact Sentinel observations and co-register the requested field window on a metric grid."""
from pathlib import Path
import datetime as dt
import json, os, subprocess
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode
ROOT = Path(__file__).resolve().parents[1]
RAW, OUT = ROOT/'raw', ROOT/'out'
box=[423800,5144200,431800,5152200]
s2 = json.loads((RAW/'s2-item.json').read_text())
s1 = json.loads((RAW/'s1-item.json').read_text())
env={**os.environ,'GDAL_DISABLE_READDIR_ON_OPEN':'EMPTY_DIR','GDAL_HTTP_MULTIRANGE':'SERIAL','GDAL_HTTP_TIMEOUT':'25','GDAL_HTTP_MAX_RETRY':'2','CPL_VSIL_CURL_CACHE_SIZE':'67108864','CPL_VSIL_CURL_CHUNK_SIZE':'65536','CPL_CURL_VERBOSE':'NO','VSI_CACHE':'TRUE'}
def warp(k):
    name,href,res,method,nodata=k
    path=OUT/name
    if path.exists():return
    source=href
    if href.startswith('https:'):source='/vsicurl/'+href
    cmd=['gdalwarp','-overwrite','-q','-t_srs','EPSG:32632','-te',*map(str,box),'-tr',str(res),str(res),'-r',method,'-co','COMPRESS=DEFLATE','-co','TILED=YES']
    if nodata is not None:cmd+=['-dstnodata',str(nodata)]
    cmd += [source,str(path)+'.tmp.tif']
    p=subprocess.run(cmd,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=270)
    if p.returncode:raise RuntimeError(f'{name}: GDAL exit {p.returncode}. '+p.stderr.decode(errors='replace').split('?')[0][:220])
    Path(str(path)+'.tmp.tif').replace(path)
    print(name,path.stat().st_size,flush=True)
if __name__=='__main__':
    def tasklist():
        keys=[('Sentinel2B-RGB.tif',s2['assets']['visual']['href'],10,'near',None),('Sentinel2B-SCL.tif',s2['assets']['scl']['href'],20,'near',0),('Copernicus-DSM.tif',str(RAW/'dem.tif'),25,'bilinear',-9999)]
        from urllib.request import urlopen
        with urlopen('https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel1euwestrtc/sentinel1-grd-rtc', timeout=30) as response:
            sas=json.load(response)['token']
        for k in ['vv','vh']:keys += [('Sentinel1C-'+k.upper()+'.tif',s1['assets'][k]['href']+'?'+sas,20,'average',-32768)]
        return keys
    with ThreadPoolExecutor(5) as ex:
        for f in [ex.submit(warp,item) for item in tasklist()]:
            f.result()
