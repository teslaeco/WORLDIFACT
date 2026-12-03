"""Sample real 2025 hourly Copernicus GLOBCURRENT surface velocities.

Requires Python >= 3.10, requests, numpy and libblosc. Native raster chunks
are decoded losslessly. Output preserves UTC hours and original 0.001 m/s steps.
"""
import argparse
import ctypes
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import struct
import threading
import time

import numpy as np
import requests

ROOT = Path(__file__).resolve().parent
STAC = ('https://stac.marine.copernicus.eu/metadata/MULTIOBS_GLO_PHY_MYNRT_015_003/'
        'cmems_obs-mob_glo_phy-cur_nrt_0.25deg_PT1H-i_202411/dataset.stac.json')
PRODUCT = 'https://data.marine.copernicus.eu/product/MULTIOBS_GLO_PHY_MYNRT_015_003/description'
HOURS = 365 * 24
YEAR = 2025
MISSING = -32768
_tls = threading.local()
lib = ctypes.CDLL('libblosc.so.1')

def get_bytes(url, allow_absent=False):
    if not hasattr(_tls, 'session'):
        _tls.session = requests.Session()
        _tls.session.headers['User-Agent'] = 'WORLDIFACT Earth science GLOBCURRENT sampler'
    for attempt in range(5):
        try:
            r = _tls.session.get(url, timeout=(18, 65))
            if r.status_code == 404 and allow_absent:
                return None
            r.raise_for_status()
            return r.content
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as e:
            if isinstance(e, requests.HTTPError) and 400 <= e.response.status_code < 500 and e.response.status_code not in (408, 429):
                raise
            if attempt == 4:
                raise
            time.sleep(2**attempt)

def decode(blob, spec):
    dtype = np.dtype(spec['dtype'])
    nbytes, = struct.unpack_from('<I', blob, 4)
    compressed, = struct.unpack_from('<I', blob, 12)
    if compressed != len(blob) or nbytes != math.prod(spec['chunks']) * dtype.itemsize:
        raise ValueError('Input chunk length differs from Zarr header')
    values = np.empty(nbytes // dtype.itemsize, dtype=dtype)
    n = lib.blosc_decompress_ctx(blob, ctypes.c_void_p(values.ctypes.data), ctypes.c_size_t(nbytes), 1)
    if n != nbytes:
        raise ValueError('Blosc decoding failed')
    return values.reshape(spec['chunks'], order=spec['order'])

def read_chunk(base, meta, variable, key, allow_absent=False):
    b = get_bytes(base + '/' + variable + '/' + key, allow_absent)
    if b is None:
        return None, None, 0
    return decode(b, meta[variable+'/.zarray']), hashlib.sha256(b).hexdigest(), len(b)

def save_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(',',':'))+'\n')

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--workers',type=int,default=24)
    parser.add_argument('--archive',choices=['my','nrt'],default='my',help='Delayed-time reprocessed archive or near-real-time archive.')
    parser.add_argument('--spacing',type=float,default=8.5)
    parser.add_argument('--out',type=Path,default=ROOT/'out')
    parser.add_argument('--omit-unavailable',action='store_true',help='Drop complete sample locations where an official public chunk cannot be retrieved (HTTP 403); never equate transport failures with physical fill values.')
    args=parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    cache = out.parent / (('_parts_' if args.archive=='nrt' else '_parts_my_')+str(args.spacing))
    cache.mkdir(exist_ok=True)
    stac=STAC if args.archive=='nrt' else STAC.replace('_nrt_', '_my_')
    cat=json.loads(get_bytes(stac))
    bases={name:cat['assets'][name]['href'] for name in ('geoChunked','timeChunked')}
    metas={name:json.loads(get_bytes(base+'/.zmetadata'))['metadata'] for name,base in bases.items()}
    g=metas['geoChunked']
    geo=bases['geoChunked']
    native=bases['timeChunked']
    ng=metas['timeChunked']
    gs=g['uo/.zarray']
    nt,nd,ny,nx=gs['shape']
    ct,cz,cy,cx=gs['chunks']
    assert cz==1 and gs['chunks']==g['vo/.zarray']['chunks']
    assert g['uo/.zattrs']['scale_factor']==g['vo/.zattrs']['scale_factor']==.001
    assert g['uo/.zattrs']['units']==g['vo/.zattrs']['units']=='m/s'
    assert g['uo/.zattrs']['_ARRAY_DIMENSIONS']==['time','elevation','latitude','longitude']
    assert g['uo/.zattrs']['standard_name']=='eastward_sea_water_velocity' and g['vo/.zattrs']['standard_name']=='northward_sea_water_velocity'
    native_fill=gs['fill_value']
    def fetch_axis(name):
        spec=g[name+'/.zarray']
        pieces=[read_chunk(geo,g,name,str(i))[0] for i in range(math.ceil(spec['shape'][0]/spec['chunks'][0]))]
        return np.concatenate(pieces)[:spec['shape'][0]]
    with ThreadPoolExecutor(4) as pool:
        raw_t,lats,lons,depths=pool.map(fetch_axis,['time','latitude','longitude','elevation'])
    iz=int(np.where(depths==0)[0].item())
    epoch=datetime(1950,1,1,tzinfo=timezone.utc)
    t0=datetime(YEAR,1,1,tzinfo=timezone.utc)
    expected=np.arange(HOURS)+(t0-epoch).total_seconds()/3600
    i0=int(np.where(raw_t==expected[0])[0].item())
    assert np.array_equal(raw_t[i0:i0+HOURS],expected)
    assert np.all(np.diff(lons)>0) and np.all(np.diff(lats)>0)
    check_hours=[0,24*90+12,24*181+12,24*273+12,HOURS-1]
    def frame(var,h):
        return read_chunk(native,ng,var,f'{i0+h}.{iz}.0.0')[0][0,0]
    jobs=[(var,h) for h in check_hours for var in ('uo','vo')]
    with ThreadPoolExecutor(10) as pool:
        frames=dict(zip(jobs,pool.map(lambda job: frame(*job), jobs)))
    eligible=np.logical_or.reduce([(frames['uo',h]!=native_fill)&(frames['vo',h]!=native_fill) for h in check_hours])
    # Equal-area ring samples. Native cells are picked directly, without ocean/land interpolation.
    points=[]
    nlat=round(180/args.spacing)
    for iy in range(nlat):
        y=(iy+0.5)*180/nlat-90
        nlon=max(1,round(360*math.cos(math.radians(y))/args.spacing))
        yi=int(np.argmin(abs(lats-y)))
        for ix in range(nlon):
            x=-180+(ix+(0.25 if iy % 2 == 0 else 0.75))*360/nlon
            xi=int(np.argmin(abs(lons-x)))
            if eligible[yi,xi]:
                points.append({'lat':float(lats[yi]),'lon':float(lons[xi]),'iy':yi,'ix':xi})
    save_json(out/'points.json',points)
    arr=np.full((HOURS,len(points),2),MISSING,dtype='<i2')
    tile_points={}
    for p,point in enumerate(points):
        yy,xx=point['iy'],point['ix']
        tile_points.setdefault((yy//cy,xx//cx),[]).append((p,yy%cy,xx%cx))
    records=[]
    # Cache extracted station vectors, never substitute data for a failed network call.
    def subset(tile,which,var,ti):
        yi,xi=tile
        key=f'{ti}.{iz}.{yi}.{xi}'
        cached=cache/(f'{var}_{key}.npz')
        pts=tile_points[tile]
        indexes=[p[0] for p in pts]
        t_start=max(i0,ct*ti);t_stop=min(i0+HOURS,ct*(ti+1))
        ckey=f'{i0}-{t_start}-{t_stop}-{iz}-'+','.join(f'{y}/{x}' for _,y,x in pts)
        if cached.exists():
            with np.load(cached,allow_pickle=False) as c:
                if str(c['key'])==ckey:
                    arr[t_start-i0:t_stop-i0,indexes,which]=c['values']
                    return {'var':var,'chunk':key,'sha256':str(c['sha256']) or None,'bytes':int(c['bytes'])}
        try:
            ar,dig,length=read_chunk(geo,g,var,key,True)
        except requests.HTTPError as e:
            if not args.omit_unavailable or e.response.status_code != 403:
                raise
            return {'var':var,'chunk':key,'status':403,'exclude_point_indices':indexes}
        if ar is None:
            result=np.full((t_stop-t_start,len(pts)),MISSING,dtype='<i2')
        else:
            yi_local=[p[1] for p in pts];xi_local=[p[2] for p in pts]
            result=ar[t_start-ti*ct:t_stop-ti*ct,0,:,:][:,yi_local,xi_local].copy()
            result[result==native_fill]=MISSING
        np.savez_compressed(cached,key=ckey,values=result,sha256=dig or '',bytes=length)
        arr[t_start-i0:t_stop-i0,indexes,which]=result
        return {'var':var,'chunk':key,'sha256':dig,'bytes':length}
    all_jobs=[(tile,vi,var,ti) for ti in range(i0//ct,(i0+HOURS-1)//ct+1) for tile in tile_points for vi,var in enumerate(('uo','vo'))]
    print('Fetching',len(points),'locations,',len(all_jobs),'chunks, source elevation',depths[iz], 'axis',i0,i0+HOURS-1,flush=True)
    with ThreadPoolExecutor(args.workers) as pool:
        futures=[pool.submit(subset,*job) for job in all_jobs]
        for done,f in enumerate(as_completed(futures),1):
            records.append(f.result())
            if done%75==0: print(f'{done}/{len(all_jobs)}',flush=True)
    excluded_records=[r for r in records if 'exclude_point_indices' in r]
    dropped=set(i for r in excluded_records for i in r['exclude_point_indices'])
    retrieval={'eligible_candidates':len(points),'excluded_sample_points':len(dropped),'http_403_chunk_count':len(excluded_records),'policy':'Point omitted entirely if a required storage request returned 403; retrieval errors are never interpreted as missing sea water.'}
    save_json(out/'excluded-unavailable.json',{'locations':[points[i] for i in sorted(dropped)],'requests':excluded_records})
    records=[r for r in records if 'exclude_point_indices' not in r]
    keep=[i for i in range(len(points)) if i not in dropped]
    arr=np.ascontiguousarray(arr[:,keep,:])
    points=[points[i] for i in keep]
    save_json(out/'points.json',points)
    for h in check_hours:
        for vi,var in enumerate(('uo','vo')):
            cross=np.array([frames[var,h][p['iy'],p['ix']] for p in points],dtype='<i2')
            cross[cross==native_fill]=MISSING
            np.testing.assert_array_equal(arr[h,:,vi],cross,err_msg=f'{var} at hour {h}')
    both=(arr[:,:,0]!=MISSING)&(arr[:,:,1]!=MISSING)
    paired=(arr[:,:,0]==MISSING)==(arr[:,:,1]==MISSING)
    empty_hours=np.flatnonzero(both.sum(axis=1)==0).astype(int).tolist()
    if len(empty_hours)==HOURS: raise RuntimeError('All values absent')
    binary=out/'ocean-2025.bin';arr.tofile(binary)
    sha=hashlib.sha256(binary.read_bytes()).hexdigest()
    meta={'format':'worldifact.ocean.v1','t0':'2025-01-01T00:00:00Z','last':'2025-12-31T23:00:00Z','step_seconds':3600,'hours':HOURS,'shape':list(arr.shape),'dtype':'<i2','scale':0.001,'missing':MISSING,'units':'m/s','components':['east','north'],'layout':'[hour,point,component] C order','binary':binary.name,'sha256':sha,'points':points,'observation_type':'Satellite-constrained estimate of surface geostrophic, Ekman and tidal currents. Not direct satellite imagery; no river coverage.','source_product':'MULTIOBS_GLO_PHY_MYNRT_015_003','source_dataset':cat['id'],'product_url':PRODUCT,'stac_url':stac,'archive':args.archive,'source_time_base':native,'source_surface_elevation_index':iz,'source_base':geo,'source_resolution_degrees':0.25,'display_nominal_spacing_degrees':args.spacing,'surface_m':float(depths[iz]),'source_time_index_first':i0,'source_chunks_tzyx':gs['chunks'],'selection':'Approximately equal-area rings sampled at nearest 0.25-degree native cell; points must have both components on at least one of five actual check frames. No interpolation.','retrieval':retrieval,'credit':'Contains modified European Union Copernicus Marine Service Information (2025).','doi':'10.48670/mds-00327','verification':{'cross_layout_frames_utc':[str(np.datetime64('2025-01-01T00','h')+np.timedelta64(int(h),'h'))+'Z' for h in check_hours],'valid_pair_count':int(both.sum()),'missing_pair_count':int(both.size-both.sum()),'hours_with_any_valid_vectors':int((both.sum(axis=1)>0).sum()),'all_points_missing_hour_indices':empty_hours,'minimum_points_present_in_any_hour':int(both.sum(axis=1).min()),'maximum_points_present_in_any_hour':int(both.sum(axis=1).max()),'paired_component_masks_consistent':bool(paired.all()),'source_bytes_of_timeseries_chunks':sum(x['bytes'] for x in records),'min_east_mps':float(arr[:,:,0][both].min())*.001,'max_east_mps':float(arr[:,:,0][both].max())*.001,'min_north_mps':float(arr[:,:,1][both].min())*.001,'max_north_mps':float(arr[:,:,1][both].max())*.001}}
    save_json(out/'ocean.json',meta)
    save_json(out/'source-chunks.json',sorted(records,key=lambda r:(r['var'],r['chunk'])))
    print(json.dumps({k:meta[k] for k in ('shape','sha256','verification')},indent=2),flush=True)
if __name__=='__main__':main()
