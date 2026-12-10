import concurrent.futures,json,sys
from osgeo import gdal,osr
import numpy as np
gdal.PushErrorHandler('CPLQuietErrorHandler')
gdal.SetConfigOption('GDAL_DISABLE_READDIR_ON_OPEN','EMPTY_DIR')
gdal.SetConfigOption('GDAL_HTTP_TIMEOUT','18')
def sample(rec):
    id,date,color,pixel,url=rec
    out={'id':id,'date':date,'color':color,'pixel_m':pixel}
    try:
        ds=gdal.Open('/vsicurl/'+url)
        if ds is None: raise ValueError('raster unavailable')
        pt=osr.SpatialReference();pt.ImportFromEPSG(4326);pt.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        src=ds.GetSpatialRef();src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        X,Y,_=osr.CoordinateTransformation(pt,src).TransformPoint(19.000140,53.594595)
        g=ds.GetGeoTransform()
        if g[2] or g[4] or not src.IsProjected():raise ValueError('unsupported geometry')
        x0=max(0,int((X-250-g[0])/g[1]));x1=min(ds.RasterXSize,int((X+250-g[0])/g[1]))
        y0=max(0,int((Y+250-g[3])/g[5]));y1=min(ds.RasterYSize,int((Y-250-g[3])/g[5]))
        if x0>=x1 or y0>=y1:raise ValueError('outside')
        b=ds.GetRasterBand(1);a=b.ReadAsArray(x0,y0,x1-x0,y1-y0,buf_xsize=max(1,int((x1-x0)*g[1]/2)),buf_ysize=max(1,int((y1-y0)*-g[5]/2)))
        y,x=np.ogrid[:a.shape[0],:a.shape[1]]
        d=(g[0]+(x0+(x+.5)*(x1-x0)/a.shape[1])*g[1]-X)**2+(g[3]+(y0+(y+.5)*(y1-y0)/a.shape[0])*g[5]-Y)**2
        mask=(a!=0)&(a!=b.GetNoDataValue())
        inside=a[(d<=70**2)&mask]; ring=a[(d>=120**2)&(d<=200**2)&mask]
        out.update(inner_n=inside.size,ring_n=ring.size,inner_band1_median=float(np.median(inside)) if inside.size else None,ring_band1_median=float(np.median(ring)) if ring.size else None)
    except Exception as e:out['error']=str(e)
    return out
with concurrent.futures.ThreadPoolExecutor(5) as ex:print(json.dumps(list(ex.map(sample,json.loads(sys.argv[1])))))
