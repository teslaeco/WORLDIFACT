"""Count native GEBCO 2025 source identifiers per 10-arcmin cell; never average nominal category codes."""
import json
import re
import tempfile
from pathlib import Path
from zipfile import ZipFile
import numpy as np
import rasterio
from rasterio.windows import Window, from_bounds
from rasterio.transform import from_origin
root=Path(__file__).resolve().parents[1];out=root/'out'
g=np.zeros((3,1080,2160),dtype='uint16');hist=np.zeros(256,dtype='int64')
bbox=(-74,38,-69,42)
def write(path, data,transform,names):
    with rasterio.open(path,'w',driver='GTiff',width=data.shape[-1],height=data.shape[-2],count=len(data),dtype=data.dtype,crs='EPSG:4326',transform=transform,tiled=True,compress='deflate') as f:
        f.write(data)
        for i,n in enumerate(names):f.set_band_description(i+1,n)
with ZipFile(root/'raw/gebco_tid.zip') as src, tempfile.TemporaryDirectory(dir=root/'raw') as temp:
 for name in src.namelist():
    if not name.endswith('.tif'):continue
    tile=Path(src.extract(name,temp))
    with rasterio.open(tile) as rr:
        b=rr.bounds;yoff=round((90-b.top)*6);xoff=round((b.left+180)*6)
        assert rr.width==rr.height==21600
        for y in range(0,21600,800):
            ny=min(800,21600-y)
            a=rr.read(1,window=Window(0,y,21600,ny))
            hist+=np.bincount(a.ravel(),minlength=256)
            m=a.reshape(ny//40,40,540,40)
            rr0=yoff+y//40;rr1=rr0+ny//40
            for k,cond in enumerate((m==10,m==11,(m>=10)&(m<=17))):
                g[k,rr0:rr1,xoff:xoff+540]=cond.sum((1,3))
        if b.left<=bbox[0] and b.right>=bbox[2] and b.bottom<=bbox[1] and b.top>=bbox[3]:
            w=from_bounds(*bbox,rr.transform).round_offsets().round_lengths()
            local=rr.read(1,window=w)
            write(out/'Atlantic-TID-native.tif',local[None],rr.window_transform(w),['GEBCO_2025 source type, original code'])
    tile.unlink(); print(name,flush=True)
write(out/'GEBCO-2025-coverage.tif',g,from_origin(-180,90,1/6,1/6),['Native cells TID 10 single beam per 1600','Native cells TID 11 multibeam per 1600','Native cells TID 10-17 all direct methods per 1600'])
s={'global_15arcsec_cell_counts':{int(i):int(v) for i,v in enumerate(hist) if v},'source_cells_per_output_cell':1600,'reporting_cells':[2160,1080],'tid_counts_are_cell_counts_not_area_weighted':True}
assert hist.sum()==86400*43200
assert int(g[0].sum())==hist[10] and int(g[1].sum())==hist[11]
(out/'GEBCO-coverage-stats.json').write_text(json.dumps(s,indent=2));print(s)
