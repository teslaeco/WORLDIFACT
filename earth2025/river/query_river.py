"""Locate GEOGLOWS outlets and read archived discharge at a requested UTC hour."""
import argparse
import csv
from datetime import date, datetime, timedelta, timezone
import gzip
import io
import json
import math
from pathlib import Path
import struct
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
EARTH_RADIUS_KM = 6371.009
RECORD = struct.Struct('<6ifBB2x')
BASE = 'https://geoglows.ecmwf.int/api/v2/retrospectivehourly/'

def tile_keys(lat, lon, radius):
    arc = math.degrees(radius/EARTH_RADIUS_KM)
    ymin,ymax = max(-90,lat-arc),min(90,lat+arc)
    width = 180 if ymin==-90 or ymax==90 else math.degrees(
        math.asin(min(1, math.sin(math.radians(arc))/math.cos(math.radians(lat)))))
    for y in range(min(17,int((ymin+90)//10)),min(17,int((ymax+90)//10))+1):
        for x in sorted({u%36 for u in range(math.floor((lon-width+180)/10),
                                               math.floor((lon+width+180)/10)+1)}):
            yield f'{x}/{y}'

def haversine(lat, lon, y, x):
    lat,y=math.radians(lat),math.radians(y)
    a=math.sin((y-lat)/2)**2+math.cos(lat)*math.cos(y)*math.sin(math.radians(x-lon)/2)**2
    return EARTH_RADIUS_KM*2*math.asin(min(1.,math.sqrt(a)))

def nearest(directory, lat, lon, radius, min_area=0):
    if not -90<=lat<=90 or not -180<=lon<=180 or not 0<radius<=1000 or min_area<0:
        raise ValueError('lat −90..90, lon −180..180, radius in (0,1000] km and nonnegative area required')
    manifest=json.loads((directory/'river-tiles.json').read_text())
    best,record=radius,None
    with (directory/manifest['packed']).open('rb') as f:
        for key in tile_keys(lat,lon,radius):
            tile=manifest['tiles'].get(key)
            if not tile:continue
            f.seek(tile['offset'])
            stream=gzip.decompress(f.read(tile['size']))
            if len(stream)!=tile['count']*RECORD.size:
                raise ValueError(f'Corrupt tile {key}')
            for rid,down,x,y,x2,y2,area,order,direction in RECORD.iter_unpack(stream):
                if area<min_area:continue
                lat1,lon1=y/1e5,x/1e5
                d=haversine(lat,lon,lat1,lon1)
                if d>=best:continue
                best=d
                start,end=[lon1,lat1],[x2/1e5,y2/1e5]
                vector=[start,end] if direction==1 else [end,start] if direction==2 else None
                record={'reach_id':rid,'downstream_id':down,'outlet_lon_lat':start,
                        'distance_to_outlet_km':round(d,3),'upstream_area_km2':area,
                        'stream_order':order,'downstream_vector_lon_lat':vector}
    return record

def day_url(rid,day):
    return f'{BASE}{rid}?start_date={day:%Y%m%d}&end_date={day+timedelta(days=1):%Y%m%d}&format=csv'

def discharge(directory,rid,hour,online):
    if hour.tzinfo is None or hour.utcoffset()!=timedelta(0) or hour.minute or hour.second or hour.microsecond or hour.year!=2025:
        raise ValueError('A full UTC hour in 2025 is required, e.g. 2025-08-01T14:00:00Z')
    packed=directory/'rivers-2025.json'
    if packed.exists():
        sample=json.loads(packed.read_text())
        for site in sample['reaches']:
            if site['id']==rid:
                start=datetime.fromisoformat(sample['start'])
                return site['series'][int((hour-start).total_seconds()/3600)]
    if not online:return None
    with urlopen(day_url(rid,hour.date()),timeout=90) as response:
        rows=csv.reader(io.TextIOWrapper(response,encoding='utf8'))
        if next(rows)!=['time',str(rid)]:raise ValueError('Unexpected GEOGLOWS header')
        for timestamp,q in rows:
            if datetime.fromisoformat(timestamp)==hour:
                v=float(q)
                return v if math.isfinite(v) and v>=0 else None
    return None

if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('latitude',type=float);a.add_argument('longitude',type=float)
    a.add_argument('--utc',default='2025-01-01T00:00:00Z')
    a.add_argument('--online',action='store_true',help='Download data from GEOGLOWS only if outside local sample')
    a.add_argument('--radius-km',type=float,default=12)
    a.add_argument('--min-area-km2',type=float,default=0)
    a.add_argument('--data-dir',type=Path,default=ROOT/'data')
    opt=a.parse_args()
    hit=nearest(opt.data_dir,opt.latitude,opt.longitude,opt.radius_km,opt.min_area_km2)
    if hit:
        hour=datetime.fromisoformat(opt.utc)
        hit.update(utc=opt.utc,modeled_hourly_mean_discharge_m3_s=discharge(opt.data_dir,hit['reach_id'],hour,opt.online),
            source=day_url(hit['reach_id'],hour.date()),quantity='modeled stream discharge over following hour')
    print(json.dumps(hit,ensure_ascii=False,indent=2))
