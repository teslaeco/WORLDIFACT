"""Classify the native 20 m Sentinel-2 snow/ice labels with openEO, keeping unknowns."""
from pathlib import Path
import json
import os
import numpy as np
import rasterio
from openeo.local import LocalConnection
d=Path(__file__).resolve().parents[1]/'out'
os.chdir(d)
g={'scl':{'process_id':'load_collection','arguments':{'id':'Sentinel2B-SCL.tif'}},'snow':{'process_id':'apply','arguments':{'data':{'from_node':'scl'},'process':{'process_graph':{'class11':{'process_id':'eq','arguments':{'x':{'from_parameter':'x'},'y':11},'result':True}}}},'result':True}}
(d/'snow.openeo.json').write_text(json.dumps({'id':'aletsch_snow_ice','process_graph':g},indent=2))
a=np.asarray(LocalConnection('.').execute(g).compute()).squeeze().astype('uint8')
with rasterio.open(d/'Sentinel2B-SCL.tif') as src:
 b=src.read(1)
 assert np.array_equal(a,(b==11).astype('uint8'))
 unknown=np.isin(b,[0,1,2,3,7,8,9,10])
 a[unknown]=255
 cfg=src.profile.copy();cfg.update(dtype='uint8',nodata=255,compress='deflate')
 with rasterio.open(d/'SnowIce-openEO.tif','w',**cfg) as dst: dst.write(a,1)
 h={str(int(k)):int(v) for k,v in zip(*np.unique(b,return_counts=True))}
 stats={'SCL_histogram':h,'pixel_area_m2':400,'snow_ice_area_km2':float((a==1).sum()*0.0004),'unknown_area_km2':float(unknown.sum()*0.0004),'wet_snow_or_snow_depth_derived':False,'method':'openEO LocalConnection on product Scene Classification Layer with eq(class,11), independent pixelwise verification; conservative masking of shadows, clouds and unclassified pixels after openEO.'}
 (d/'snow-stats.json').write_text(json.dumps(stats,indent=2));print(stats)
