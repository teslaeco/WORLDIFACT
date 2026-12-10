import urllib.request as u,datetime as dt,json,hashlib
url='https://www.ngdc.noaa.gov/hazard/data/DART/20110311_honshu/dart21418_20110301to20110320_meter.txt'
raw=u.urlopen(url,timeout=50).read();start=dt.datetime(2011,3,11,5,46,23)
out=[]
for offset in [-1,0]:
    begin=start+dt.timedelta(days=offset);series={}
    for line in raw.decode().splitlines():
        row=line.split()
        if len(row)<10:continue
        t=dt.datetime(*map(int,row[1:7]))
        if begin<=t<begin+dt.timedelta(hours=2) and abs(float(row[9]))<999:series[t]=float(row[9])
    ordered=sorted(series);peak=max(ordered,key=lambda t:abs(series[t]))
    first=next((t for t in ordered if all(abs(series.get(t+dt.timedelta(minutes=i),0))>=0.5 for i in [0,1,2])),None)
    out.append(dict(start_utc=begin.isoformat(),n=len(ordered),quarter_hour_exceedances=sum(t.minute%15==0 and t.second==0 and abs(series[t])>=0.5 for t in ordered),max_abs_at=peak.isoformat(),residual_at_max_m=series[peak],first_3_samples_start=first.isoformat() if first else None,third_sample_elapsed_s=(first+dt.timedelta(minutes=2)-begin).total_seconds() if first else None))
print(json.dumps(dict(url=url,station='21418',sha256=hashlib.sha256(raw).hexdigest(),windows=out)))