import urllib.request as u,json,hashlib
from statistics import median
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,date
def check(site):
    url='https://geodesy.unr.edu/gps_timeseries/IGS20/tenv3/IGS20/'+site+'.tenv3'
    raw=u.urlopen(url,timeout=35).read(); rows=[r.split() for r in raw.decode().splitlines()[1:]]
    def window(start,end):
        selected=[r for r in rows if start<=datetime.strptime(r[1],'%y%b%d').date()<end]
        return len(selected),[median(float(r[i])+float(r[i+1]) for r in selected) for i in [7,9,11]] if selected else None
    n0,v0=window(date(2015,4,18),date(2015,4,25));n1,v1=window(date(2015,4,26),date(2015,5,3))
    return dict(site=site,url=url,sha256=hashlib.sha256(raw).hexdigest(),n_before=n0,n_after=n1,delta_m=[round(b-a,4) for a,b in zip(v0,v1)] if v0 and v1 else None,first=rows[0][1],last=rows[-1][1])
with ThreadPoolExecutor(4) as pool:print(json.dumps(list(pool.map(check,['CHLM','KKN4','LMJG','SYBC']))))