"""Export an original GLOBCURRENT surface cell or a geographical subset for one UTC hour."""
import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import math
import sys

import numpy as np
from build_ocean import STAC, get_bytes, read_chunk


def parse_time(stamp):
    t = datetime.fromisoformat(stamp.replace('Z','+00:00'))
    if t.tzinfo is None:
        raise ValueError('Include Z or an explicit timezone')
    t = t.astimezone(timezone.utc)
    if t.year != 2025 or (t.minute, t.second, t.microsecond) != (0,0,0):
        raise ValueError('Use one whole UTC hour of 2025')
    return t


def full_frame(dt,archive='my'):
    if archive not in ('nrt','my'): raise ValueError('Use my or nrt')
    cat=json.loads(get_bytes(STAC if archive=='nrt' else STAC.replace('_nrt_','_my_')))
    base=cat['assets']['timeChunked']['href']
    meta=json.loads(get_bytes(base+'/.zmetadata'))['metadata']
    dims=meta['uo/.zattrs']['_ARRAY_DIMENSIONS']
    assert dims==['time','elevation','latitude','longitude']
    def axis(variable):
        spec=meta[variable+'/.zarray']
        n=spec['shape'][0]
        return np.concatenate([read_chunk(base,meta,variable,str(i))[0] for i in range(math.ceil(n/spec['chunks'][0]))])[:n]
    with ThreadPoolExecutor(4) as pool:
        tt,zz,yy,xx=pool.map(axis,dims)
    tindex=int(np.where(tt==(dt-datetime(1950,1,1,tzinfo=timezone.utc)).total_seconds()/3600)[0].item())
    iz=int(np.where(zz==0)[0].item())
    def field(var):
        return read_chunk(base,meta,var,f'{tindex}.{iz}.0.0')[0][0,0]
    with ThreadPoolExecutor(2) as pool:
        u,v=pool.map(field,['uo','vo'])
    attrs=meta['uo/.zattrs']
    scale=attrs['scale_factor']; missing=meta['uo/.zarray']['fill_value']
    assert attrs['units']=='m/s' and meta['vo/.zattrs']['scale_factor']==scale
    return yy,xx,u,v,missing,scale


def subset(stamp, point=None, bbox=None,archive='my'):
    dt=parse_time(stamp)
    if (point is None)==(bbox is None):
        raise ValueError('Specify a point or a bounding box')
    yy,xx,u,v,missing,scale=full_frame(dt,archive)
    if point is not None:
        lat,lon=point
        if not (-90<=lat<=90 and -180<=lon<=180):
            raise ValueError('Point outside valid geographic range')
        # Cell containing coordinate, wrapped at the antimeridian.
        iy=[min(len(yy)-1,int(math.floor((lat+90)*4)))]
        ix=[int(math.floor((lon+180)*4))%len(xx)]
    else:
        west,south,east,north=bbox
        if not (-90<=south<=north<=90 and -180<=west<=180 and -180<=east<=180):
            raise ValueError('Box outside valid geographic range')
        iy=np.flatnonzero((yy>=south)&(yy<=north))
        inside=((xx>=west)&(xx<=east)) if east>=west else ((xx>=west)|(xx<=east))
        ix=np.flatnonzero(inside)
    for iy0 in iy:
        for ix0 in ix:
            a,b=int(u[iy0,ix0]),int(v[iy0,ix0])
            valid=missing not in (a,b)
            bearing=round(math.degrees(math.atan2(a,b))%360,3) if valid and (a or b) else None
            yield [dt.isoformat(),float(xx[ix0]),float(yy[iy0]),float(a*scale) if valid else None,float(b*scale) if valid else None,round(math.hypot(a,b)*scale,6) if valid else None,bearing,int(valid)]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive',choices=['my','nrt'],default='my')
    parser.add_argument('--utc',required=True,help='YYYY-MM-DDThh:00Z')
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--point',metavar=('LAT','LON'),nargs=2,type=float)
    group.add_argument('--bbox',metavar=('WEST','SOUTH','EAST','NORTH'),nargs=4,type=float)
    parser.add_argument('--output',help='CSV path (default standard output)')
    a=parser.parse_args()
    fh=open(a.output,'w',newline='') if a.output else sys.stdout
    try:
        writer=csv.writer(fh)
        writer.writerow(['UTC','longitude_degrees_east','latitude_degrees_north','east_m_per_s','north_m_per_s','speed_m_per_s','toward_bearing_degrees','valid'])
        writer.writerows(subset(a.utc,point=a.point,bbox=a.bbox,archive=a.archive))
    finally:
        if a.output: fh.close()

if __name__=='__main__': main()
