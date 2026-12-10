import datetime as dt,email.utils,math,json,time,hashlib,urllib.request as u
from concurrent.futures import ThreadPoolExecutor
from osgeo import gdal
gdal.UseExceptions()
sites=[('Marmolada',46.43522,11.857975,'2022-07-03T11:43:00+00:00','train'),('Fluchthorn',46.893,10.227,'2023-06-11T13:05:30+00:00','train'),('Blatten',46.43,7.84,'2025-05-28T13:24:00+00:00','test')]
def sample(job):
    name,lat,lon,d=job;start=time.monotonic()
    url='https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.'+d.strftime('%Y%m%d')+'/00/atmos/gfs.t00z.pgrb2.0p25.f000'
    out=dict(site=name,date=d.isoformat(),url=url)
    try:
        with u.urlopen(url+'.idx',timeout=30) as r:lines=r.read().decode().splitlines()
        i=next(i for i,line in enumerate(lines) if ':WEASD:surface:' in line)
        first=int(lines[i].split(':')[1]);last=int(lines[i+1].split(':')[1])-1
        with u.urlopen(u.Request(url,headers={'Range':f'bytes={first}-{last}'}),timeout=35) as r:
            if r.status!=206:raise ValueError('range')
            raw=r.read();published=email.utils.parsedate_to_datetime(r.headers['Last-Modified'])
        path='/vsimem/'+name+d.isoformat()+'.grb';gdal.FileFromMemBuffer(path,raw);ds=gdal.Open(path);tr=ds.GetGeoTransform();x=int((lon-tr[0])/tr[1]);y=int((lat-tr[3])/tr[5])
        val=float(ds.GetRasterBand(1).ReadAsArray(x,y,1,1)[0,0]);ds=None;gdal.Unlink(path)
        out.update(swe=val,cell=[tr[0]+(x+.5)*tr[1],tr[3]+(y+.5)*tr[5]],published=published.isoformat(),seconds=round(time.monotonic()-start,3),sha256=hashlib.sha256(raw).hexdigest())
    except Exception as e:out['error']=str(e)
    return out
rows=[];jobs=set()
for name,lat,lon,stamp,split in sites:
    end=dt.datetime.fromisoformat(stamp)
    for label,t in [(1,end),(0,end.replace(year=end.year-1))]:
        for hours in [168,48,24]:
            cut=t-dt.timedelta(hours=hours)
            dates=[cut.date()-dt.timedelta(days=7),cut.date()]
            rows.append(dict(site=name,split=split,label=label,horizon=hours,cutoff=cut.isoformat(),dates=[d.isoformat() for d in dates]))
            jobs.update((name,lat,lon,d) for d in dates)
with ThreadPoolExecutor(6) as ex: fetched=list(ex.map(sample,sorted(jobs)))
index={(o['site'],o['date']):o for o in fetched}
for row in rows:
    pair=[index[row['site'],d] for d in row['dates']]
    if any('error' in o for o in pair):row['status']='missing';continue
    ready=max(dt.datetime.fromisoformat(o['published']) for o in pair)+dt.timedelta(seconds=sum(o['seconds'] for o in pair))
    row['replay_ready']=ready.isoformat()
    if ready>dt.datetime.fromisoformat(row['cutoff']):row['status']='late';continue
    row['status']='available';row['delta_swe']=round(pair[1]['swe']-pair[0]['swe'],4);row['flag']=row['delta_swe']>0
print(json.dumps(dict(sites=sites,sources=fetched,rows=rows)))
