import sys
import urllib.request as u, datetime as dt, json, hashlib, concurrent.futures
from osgeo import gdal
def read(day):
    base='https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.'+day+'/00/atmos/gfs.t00z.pgrb2.0p25.f000'
    result={'day':day,'url':base}
    try:
        lines=u.urlopen(base+'.idx',timeout=30).read().decode().splitlines()
        i=next(i for i,s in enumerate(lines) if ':WEASD:surface:' in s)
        a=int(lines[i].split(':')[1]); b=int(lines[i+1].split(':')[1])-1
        req=u.Request(base,headers={'Range':f'bytes={a}-{b}'})
        with u.urlopen(req,timeout=40) as r:
            if r.status!=206:raise ValueError('missing HTTP range')
            data=r.read(); result.update(last_modified=r.headers.get('Last-Modified'),sha256=hashlib.sha256(data).hexdigest(),index=lines[i])
        p='/vsimem/'+day+'.grb'; gdal.FileFromMemBuffer(p,data); ds=gdal.Open(p)
        tr=ds.GetGeoTransform(); lon=85.515; lat=28.271
        x=int((lon-tr[0])/tr[1]); y=int((lat-tr[3])/tr[5]); band=ds.GetRasterBand(1)
        result.update(cell=[tr[0]+(x+.5)*tr[1],tr[3]+(y+.5)*tr[5]],unit=band.GetMetadataItem('GRIB_UNIT'),value=float(band.ReadAsArray(x,y,1,1)[0,0]))
        ds=None;gdal.Unlink(p)
    except Exception as e:result['error']=str(e)
    return result
with concurrent.futures.ThreadPoolExecutor(5) as pool:
    print(json.dumps(list(pool.map(read,sys.argv[1:] or ['20260812','20260818','20260823','20260824','20260825']))))
