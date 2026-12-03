"""Build a georeferenced stereo cloud-top mesh and condensate volume from the March 2025 pair."""
from pathlib import Path
import json, struct
import numpy as np
from scipy.ndimage import map_coordinates
from pyproj import CRS, Transformer
from stereo import Camera

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'out'
WEST, EAST, SOUTH, NORTH = -114., -108., 31., 35.5
LON0, LAT0 = -111., 33.25
LOCAL = CRS.from_proj4(f"+proj=aeqd +lat_0={LAT0} +lon_0={LON0} +datum=WGS84 +units=m")


def write_mesh(position, color, faces, filename):
    used, flat = np.unique(faces, return_inverse=True)
    positions = np.asarray(position[used], dtype='<f4')
    colors = np.asarray(color[used], dtype='u1')
    indices = np.asarray(flat, dtype='<u4').ravel()
    assert indices.size == 3*faces.shape[0] and indices.max() < len(positions)
    binary = bytearray()
    views = []
    for data, target in [(positions,34962),(colors,34962),(indices,34963)]:
        binary.extend(b'\0' * (-len(binary) % 4))
        views.append({'buffer':0,'byteOffset':len(binary),'byteLength':data.nbytes,'target':target})
        binary.extend(data.tobytes())
    binary.extend(b'\0' * (-len(binary) % 4))
    gltf = {'asset':{'version':'2.0','generator':'WORLDIFACT 2025 GOES stereo'},'scene':0,
            'scenes':[{'nodes':[0]}],'nodes':[{'mesh':0,'name':'Measured visible cloud tops'}],
            'buffers':[{'byteLength':len(binary)}],'bufferViews':views,
            'accessors':[{'bufferView':0,'componentType':5126,'count':len(positions),'type':'VEC3',
                'min':positions.min(axis=0).tolist(),'max':positions.max(axis=0).tolist()},
                {'bufferView':1,'componentType':5121,'normalized':True,'count':len(colors),'type':'VEC4'},
                {'bufferView':2,'componentType':5125,'count':len(indices),'type':'SCALAR'}],
            'materials':[{'name':'Observed reflectance in visible band 2',
                          'doubleSided':True,'pbrMetallicRoughness':{'metallicFactor':0.,'roughnessFactor':1.}}],
            'meshes':[{'primitives':[{'attributes':{'POSITION':0,'COLOR_0':1},'material':0,'indices':2}]}],
            'extras':{'map':'WGS84 local azimuthal equidistant','centreLonLat':[LON0,LAT0],
                      'axis':'glTF x=east metres; y=height above ellipsoid in metres; z=-north metres',
                      'UTC':'2025-03-14T19:01:15Z','heightStepMetres':500}}
    encoded=json.dumps(gltf,separators=(',',':')).encode()
    encoded+=b' '*(-len(encoded)%4)
    filename.write_bytes(struct.pack('<4sII',b'glTF',2,28+len(encoded)+len(binary))+
        struct.pack('<I4s',len(encoded),b'JSON')+encoded+struct.pack('<I4s',len(binary),b'BIN\0')+binary)
    return {'file':filename.name,'vertices':len(positions),'triangles':len(indices)//3}


def main():
    (ROOT/'tmp').mkdir(exist_ok=True)
    obs=np.load(OUT/'goes-stereo-20250314.npz')
    coarse=np.load(OUT/'era5-north-america-20250314T1900Z.npz')
    transform=Transformer.from_crs('EPSG:4326',LOCAL,always_xy=True)
    lon,lat=np.meshgrid(obs['longitude'][::2],obs['latitude'][::2])
    ex,ny=transform.transform(lon,lat)
    h=obs['stereo_height_m'][::2,::2]
    reflect=obs['east_matched_reflectance'][::2,::2].astype('f4')
    grey=np.uint8(255*np.clip(np.nan_to_num(reflect),0,1))
    rgba=np.stack([grey,grey,grey,np.full_like(grey,255)],axis=-1).reshape(-1,4)
    ids=np.arange(h.size).reshape(h.shape)
    u,v,w,q=ids[:-1,:-1],ids[1:,:-1],ids[1:,1:],ids[:-1,1:]
    faces=np.vstack([np.stack([u,q,v],axis=-1).reshape(-1,3),np.stack([v,q,w],axis=-1).reshape(-1,3)])[:,[0,2,1]]
    height=h.ravel()[faces]
    faces=faces[np.isfinite(height).all(axis=1)&(np.ptp(height,axis=1)<=2500)]
    mesh=write_mesh(np.stack([ex,h,-ny],axis=-1).reshape(-1,3),rgba,faces,OUT/'goes-stereo-cloud-tops.glb')

    east=np.arange(-225000,225001,2500,dtype='f4');north=np.arange(-220000,220001,2500,dtype='f4')
    z=np.arange(0,18001,250,dtype='f4')
    x,y=np.meshgrid(east,north)
    inverse=Transformer.from_crs(LOCAL,'EPSG:4326',always_xy=True)
    lon,lat=inverse.transform(x,y)
    uv=[(NORTH-lat)/.01,(lon-WEST)/.01]
    top=map_coordinates(obs['stereo_height_m'],uv,order=0,mode='constant',cval=np.nan)
    ix=np.asarray([(coarse['latitude'][0]-lat)*4,(lon-coarse['longitude'][0])*4])
    def sample(variable):
        yz=coarse[variable]
        if yz.ndim==2:return map_coordinates(yz,ix,order=1)
        return np.stack([map_coordinates(layer,ix,order=1) for layer in yz[::-1]])
    geopotential_height=sample('geopotential_m2s2')/9.80665
    cc=sample('cloud_fraction')
    water=np.maximum(0,sample('liquid_kgkg'))+np.maximum(0,sample('ice_kgkg'))
    ps=sample('surface_pressure_Pa')
    pressure=coarse['pressure_hPa'][::-1]
    # Preserve the reanalysis pressure-level heights. Clip only above local observed top.
    volume=np.zeros((len(north),len(east),len(z)),dtype='f4')
    valid_hist=np.zeros_like(top, dtype='u1')
    for jy,jx in zip(*np.nonzero(np.isfinite(top))):
        valid=pressure*100<=ps[jy,jx]
        altitude=geopotential_height[valid,jy,jx]
        water_column=water[valid,jy,jx].copy()
        water_column[cc[valid,jy,jx]<.01]=0
        q=np.interp(z,altitude,water_column,left=0,right=0)
        # ERA5 heights are geopotential; stereo heights are ellipsoidal. This approx.
        # clipping tolerates datum uncertainties on the order of tens of metres.
        q[(q<2e-6)|(z>top[jy,jx])]=0
        volume[jy,jx]=q
        if (q>0).any():valid_hist[jy,jx]=1
    # Distinct flag arrays preserve the difference between absent stereo and zero accepted model condensate.
    np.savez_compressed(OUT/'arizona-cloud-volume.npz',east_m=east,north_m=north,
            geopotential_height_m=z,latitude=lat.astype('f4'),longitude=lon.astype('f4'),
            total_condensate_kgkg=volume,stereo_top_m=top,above_threshold=valid_hist,valid_stereo=np.isfinite(top))
    np.save(ROOT/'tmp'/'q-xyz.npy',np.ascontiguousarray(volume.transpose(1,0,2)))
    check=ref_validation(obs)
    (OUT/'regional-clouds.json').write_text(json.dumps({'mesh':mesh,'field':'ERA5 water+ice, kg/kg; preserved vertical coordinates; trimmed at GOES stereo top',
        'source_fraction_threshold':.01,'condensate_threshold_kgkg':2e-6,
        'regional_utc':'2025-03-14T19:00Z','centre_lonlat':[LON0,LAT0],
        'volume_shape_north_east_up':list(volume.shape),'local_crs':LOCAL.to_string(),
        'altitude_datum':'Stereo uses ellipsoidal altitude; ERA5 uses geopotential height above mean sea level. Clipping uses these heights without a geoid correction.',
        'dimensions_m':[2500.,2500.,250.],'stereo_covered_columns':int(np.isfinite(top).sum()),
        'positive_condensate_columns':int(valid_hist.sum()),'active_voxels':int(np.count_nonzero(volume)),
        'comparison_at_native_ir_footprints':check},indent=2))
    print(mesh,'active',np.count_nonzero(volume),check)


def ref_validation(obs):
    lon,lat=np.meshgrid(obs['longitude'],obs['latitude'])
    z=obs['stereo_height_m'];truth=obs['acha_height_m'];valid=np.isfinite(z)
    ref=Camera('height')
    rr,cc=ref.project(lat[valid],lon[valid],z[valid])
    ids=np.rint(rr).astype('i8')*len(ref.x)+np.rint(cc).astype('i8');errors=(z-truth)[valid]
    sort=np.argsort(ids); ids=ids[sort];errors=errors[sort]
    _,ind,counts=np.unique(ids,return_index=True,return_counts=True)
    medians=np.array([np.median(errors[i:i+n]) for i,n in zip(ind,counts)])
    return {'unique_acha_footprints':len(medians),'bias_median_m':float(np.median(medians)),
            'median_absolute_error_m':float(np.median(abs(medians))),'rmse_m':float(np.mean(medians**2)**.5),
            'note':'One median signed residual per distinct ABI-East IR ACHA pixel; includes only DQF=0. Shares East instrument; neither radiosonde nor independent-instrument validation.'}

if __name__=='__main__':main()
