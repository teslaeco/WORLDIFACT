"""Fetch public source inputs, including small HTTP byte windows for native Atlantic depth."""
from pathlib import Path
from urllib.parse import urlencode
import os, subprocess
from concurrent.futures import ThreadPoolExecutor
root=Path(__file__).resolve().parents[1];raw=root/'raw';out=root/'out'
raw.mkdir(exist_ok=True);out.mkdir(exist_ok=True)
dem='https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N46_00_E008_00_DEM/Copernicus_DSM_COG_10_N46_00_E008_00_DEM.tif'
gmt='https://oceania.generic-mapping-tools.org/server/earth/earth_gebco/earth_gebco_10m_p.grd'
ceda='https://dap.ceda.ac.uk/bodc/gebco/global/gebco_2025/'
tid=ceda+'type_identifier_grid/geotiff/gebco_2025_tid_geotiff.zip'
atl=ceda+'ice_surface_elevation/geotiff/gebco_2025_n90.0_s0.0_w-90.0_e0.0.tif'
gibs='https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi?'
params=dict(SERVICE='WMS',VERSION='1.1.1',REQUEST='GetMap',LAYERS='VIIRS_NOAA20_CorrectedReflectance_TrueColor',STYLES='',SRS='EPSG:4326',WIDTH=4096,HEIGHT=4096,FORMAT='image/png',TIME='2025-09-20')
s2='https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2B_32TMS_20250920_0_L2A'
s1='https://planetarycomputer.microsoft.com/api/stac/v1/collections/sentinel-1-rtc/items/S1C_IW_GRDH_1SDV_20250920T171429_20250920T171454_004211_0085B5_rtc'
def get(item):
    name,url=item
    if (raw/name).exists():return
    temp=raw/(name+'.partial')
    subprocess.run(['curl','-fLsS','--retry','3',url,'-o',str(temp)],check=True)
    temp.replace(raw/name)
def fetch():
    items=[('dem.tif',dem),('gebco10.grd',gmt),('gebco_tid.zip',tid),('s2-item.json',s2),('s1-item.json',s1)]
    items += [(side+'.png',gibs+urlencode({**params,'BBOX':bbox})) for side,bbox in [('west','-180,-90,0,90'),('east','0,-90,180,90')]]
    with ThreadPoolExecutor(max_workers=4) as executor:list(executor.map(get,items))
    if not (out/'Atlantic-depth-native.tif').exists():
        subprocess.run(['gdal_translate','-q','-projwin','-74','42','-69','38','-co','TILED=YES','-co','COMPRESS=DEFLATE','/vsicurl/'+atl,str(out/'Atlantic-depth-native.tif')],check=True,env={**os.environ,'GDAL_DISABLE_READDIR_ON_OPEN':'EMPTY_DIR'})
if __name__=='__main__':fetch()
