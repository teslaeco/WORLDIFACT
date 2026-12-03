"""Fetch original ERA5 pressure levels for any UTC hour of 2025 from the public ARCO archive.

Each invocation fetches *one* requested hour only. Default global sampling is 2°
(nearest native grid point). --global-step 1 retains native 0.25° geometry. For
global grids at full resolution allow several GB of RAM. Flags require no tokens.
"""
import argparse
import ctypes
import hashlib
import json
import struct
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parent
for name in ('raw','out','tmp'):
 (ROOT/name).mkdir(exist_ok=True)
BASE='https://storage.googleapis.com/gcp-public-data-arco-era5/ar/full_37-1h-0p25deg-chunk-1.zarr-v3/'
PARAMETERS={'fraction_of_cloud_cover':'cloud_fraction','specific_cloud_liquid_water_content':'liquid_kgkg',
            'specific_cloud_ice_water_content':'ice_kgkg','geopotential':'geopotential_m2s2','surface_pressure':'surface_pressure_Pa'}
EPOCH=datetime(1900,1,1,tzinfo=timezone.utc)


def read_blob(url,path):
    if not path.exists():
        tmp=path.with_suffix(path.suffix+'.part')
        subprocess.run(['curl','--fail','-sS','-L','--retry','3','--max-time','180',url,'-o',str(tmp)],check=True)
        tmp.replace(path)
    return path.read_bytes()


def decompress(blob,dtype):
    size=struct.unpack_from('<I',blob,4)[0]
    if struct.unpack_from('<I',blob,12)[0]!=len(blob):raise ValueError('Invalid Blosc length')
    dtype=np.dtype(dtype)
    a=np.empty(size//dtype.itemsize,dtype=dtype)
    used=ctypes.CDLL('libblosc.so.1').blosc_decompress_ctx(blob,ctypes.c_void_p(a.ctypes.data),ctypes.c_size_t(size),ctypes.c_int(2))
    if used!=size:raise ValueError('Blosc decompression failed')
    return a


def fetch(key,short,idx,raw,step):
    surface=key=='surface_pressure'
    url=f'{BASE}{key}/{idx}.0.0'+('' if surface else '.0')
    blob=read_blob(url,raw/(key+'.bin'))
    a=decompress(blob,'<f4').reshape((721,1440) if surface else (37,721,1440))
    regional=a[...,100:281,964:1221].copy()
    globe=a[...,::step,::step].copy()
    print(short,regional.shape,globe.shape,flush=True)
    return short,regional,globe,{'url':url,'sha256':hashlib.sha256(blob).hexdigest(),'bytes':len(blob)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--utc',default='2025-03-14T19:00Z')
    parser.add_argument('--global-step',type=int,default=8,help='native grid stride, 8 = 2°, 1 = 0.25°')
    parser.add_argument('--out',type=Path,default=ROOT/'out')
    parser.add_argument('--raw',type=Path,default=ROOT/'raw')
    args=parser.parse_args()
    t=datetime.fromisoformat(args.utc.replace('Z','+00:00'))
    if t.tzinfo is None:parser.error('UTC offset is required')
    t=t.astimezone(timezone.utc)
    if t.year!=2025 or any([t.minute,t.second,t.microsecond]):parser.error('Specify an exact UTC hour in 2025')
    if args.global_step<1 or 720%args.global_step:parser.error('--global-step must divide 720 (1,2,4,8,...)')
    stamp=t.strftime('%Y%m%dT%H00Z')
    idx=int((t-EPOCH).total_seconds()//3600)
    raw=(args.raw if stamp=='20250314T1900Z' else args.raw/stamp);raw.mkdir(parents=True,exist_ok=True)
    args.out.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(2) as ex:
        results=[f.result() for f in [ex.submit(fetch,k,v,idx,raw,args.global_step) for k,v in PARAMETERS.items()]]
    level=decompress(read_blob(BASE+'level/0',args.raw/'pressure-levels.bin'),'<i8')
    if not (len(level)==37 and np.all(np.diff(level)>0)):raise ValueError('Unexpected level coordinates')
    crops=[('north-america',90-np.arange(100,281)*.25,np.arange(964,1221)*.25-360),
           ('global',90-np.arange(0,721,args.global_step)*.25,np.arange(0,1440,args.global_step)*.25)]
    for i,(name,lat,lon) in enumerate(crops):
        d={r[0]:r[1+i] for r in results}
        path=args.out/f'era5-{name}-{stamp}.npz'
        tmp=path.with_suffix('.part.npz')
        np.savez_compressed(tmp,latitude=lat,longitude=lon,pressure_hPa=level,utc=t.isoformat(),**d)
        tmp.replace(path)
    catalog='era5-event-sources.json' if stamp=='20250314T1900Z' else f'era5-sources-{stamp}.json'
    (args.out/catalog).write_text(json.dumps({r[0]:r[3] for r in results},indent=2))
if __name__=='__main__':main()
