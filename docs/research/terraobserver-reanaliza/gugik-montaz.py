import time,sys,json,base64,io,collections,concurrent.futures
from osgeo import gdal,osr
from PIL import Image, ImageDraw
import numpy as np
gdal.UseExceptions();gdal.SetConfigOption('GDAL_DISABLE_READDIR_ON_OPEN','EMPTY_DIR');gdal.SetConfigOption('GDAL_HTTP_TIMEOUT','20');gdal.PushErrorHandler('CPLQuietErrorHandler')
w=osr.SpatialReference();w.ImportFromEPSG(4326);w.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
t=osr.SpatialReference();t.ImportFromEPSG(2180);t.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
X,Y,_=osr.CoordinateTransformation(w,t).TransformPoint(19.000140,53.594595)
groups=collections.defaultdict(list)
for id,date,color,pixel,url in json.loads(sys.argv[1]):
    if color in ['RGB','B/W']:groups[date].append(url)
def mosaic(item):
    date,urls=item
    canvas=np.zeros((160,160,3),np.uint8)
    for url in urls:
        for retry in range(3):
            try:
                ds=gdal.Warp('', '/vsicurl/'+url,format='MEM',dstSRS='EPSG:2180',outputBounds=(X-250,Y-250,X+250,Y+250),width=160,height=160,resampleAlg='near',dstNodata=0)
                break
            except RuntimeError:
                if retry==2: raise
                time.sleep(1)
        a=ds.ReadAsArray()
        if a.ndim==2:a=np.repeat(a[None,:,:],3,axis=0)
        rgb=a[:3].transpose(1,2,0);mask=rgb.any(axis=2);canvas[mask]=rgb[mask]
    return date,Image.fromarray(canvas)
out=Image.new('RGB',(4*160,4*182),'white'); draw=ImageDraw.Draw(out)
with concurrent.futures.ThreadPoolExecutor(4) as ex:
    for n,(d,img) in enumerate(ex.map(mosaic,sorted(groups.items()))):
        x=n%4*160;y=n//4*182;out.paste(img,(x,y));draw.text((x+2,y+162),d[:10] if d[5:10]!='01-01' else d[:4]+' (rok)',fill='black')
b=io.BytesIO();out.save(b,format='JPEG',quality=86);print(base64.b64encode(b.getvalue()).decode())
