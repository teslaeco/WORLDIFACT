"""Acquire co-registered, independently dated Sentinel-2 and Copernicus DSM mini-scenes."""
import concurrent.futures
import hashlib
import json
import math
from training_paths import ROOT as TRAIN_ROOT
from urllib.parse import urlencode
from urllib.request import urlopen
import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import from_bounds
from rasterio.vrt import WarpedVRT

ROOT = TRAIN_ROOT / "observations"
N = 32
# Nonoverlapping geographic splits with disjoint acquisition months.
PLACES = [
    ("tatra",20.061,49.182,"train","06"), ("pyrenees",0.137,42.784,"train","07"),
    ("colorado",-106.408,39.135,"train","07"), ("atlas",-7.921,31.108,"train","05"),
    ("utah",-110.512,38.354,"validation","09"), ("anatolia",34.755,38.632,"validation","09"),
    ("nevada",-116.924,38.879,"test","10"), ("andes",-69.824,-30.253,"test","11"),
]
def fetch(entry):
    name,lon,lat,split,month=entry
    if (ROOT / f"{name}.json").exists():
        return
    # 32 x 32, approximately 32 m square ground sampling locally.
    dx = N * 16 / (111320 * math.cos(math.radians(lat)))
    dy = N * 16 / 110574
    bounds=[lon-dx,lat-dy,lon+dx,lat+dy]
    params={"collections":"sentinel-2-l2a","bbox":",".join(map(str,bounds)),
            "datetime":f"2025-{month}-01T00:00:00Z/2025-{month}-28T23:59:59Z","limit":100}
    with urlopen("https://earth-search.aws.element84.com/v1/search?"+urlencode(params),timeout=35) as page:
        feats=json.load(page)["features"]
    tile=f"Copernicus_DSM_COG_10_{'N' if lat>=0 else 'S'}{abs(math.floor(lat)):02d}_00_{'E' if lon>=0 else 'W'}{abs(math.floor(lon)):03d}_00_DEM"
    demurl=f"https://copernicus-dem-30m.s3.amazonaws.com/{tile}/{tile}.tif"
    def raster(url,idx,resamp,dtype,nodata):
        with rasterio.open(url) as reader:
            with WarpedVRT(reader,crs="EPSG:4326",width=N,height=N,transform=from_bounds(*bounds,N,N),
                           resampling=resamp,dtype=dtype,nodata=nodata) as warped:
                return warped.read(idx)
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",GDAL_HTTP_MAX_RETRY="1",GDAL_CACHEMAX=32000000,
                      GDAL_HTTP_TIMEOUT="25"):
        dem=raster(demurl,[1],Resampling.bilinear,"float32",-32768)[0]
        if not np.all(np.isfinite(dem)&(dem!=-32768)):
            raise ValueError(name+" missing DSM")
        for item in sorted(feats,key=lambda f:f["properties"].get("eo:cloud_cover",100)):
            sclurl=item["assets"]["scl"]["href"]
            scl=raster(sclurl,[1],Resampling.nearest,"uint8",0)[0]
            if np.mean(np.isin(scl,[4,5,11]))<0.97:
                continue
            imageurl=item["assets"]["visual"]["href"]
            rgb=raster(imageurl,[1,2,3],Resampling.bilinear,"uint8",0)
            if not np.all(np.any(rgb!=0,axis=0)):
                continue
            dst=ROOT/f"{name}.npz"
            np.savez_compressed(dst,rgb=rgb,scl=scl,dsm=dem)
            meta={"name":name,"split":split,"scene":item["id"],"s2_acquisition_utc":item["properties"]["datetime"],
                  "s2_asset":imageurl,"scene_classification":sclurl,"dsm_asset":demurl,"datum":"EGM2008",
                  "dsm_type":"static Copernicus GLO-30 DSM, not a 2025 topographic survey","bbox":bounds,
                  "width":N,"height":N,"crs":"EPSG:4326","window_m_approx":1024,"sha256":hashlib.sha256(dst.read_bytes()).hexdigest()}
            (ROOT/f"{name}.json").write_text(json.dumps(meta,indent=2))
            print(name,item["id"],meta["s2_acquisition_utc"],flush=True)
            return
    raise ValueError(name+" no clear scene within the specified 2025 window")
if __name__=="__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        futures={pool.submit(fetch,p):p[0] for p in PLACES}
        for task in concurrent.futures.as_completed(futures):
            try: task.result()
            except Exception as e: print("excluded",futures[task],repr(e),flush=True)
