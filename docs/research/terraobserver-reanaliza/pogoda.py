import urllib.request as u,json
from datetime import date,timedelta
from statistics import median
url='https://power.larc.nasa.gov/api/temporal/daily/point?parameters=T2M,PRECTOTCORR&community=AG&longitude=85.515&latitude=28.271&start=19960801&end=20260825&format=JSON'
obj=json.load(u.urlopen(url,timeout=90))
a=obj['properties']['parameter'];fill=obj['header']['fill_value']
def summarize(year,month,day,n):
    end=date(year,month,day)
    keys=[(end-timedelta(days=i)).strftime('%Y%m%d') for i in range(n)]
    vals={}
    for field in ['T2M','PRECTOTCORR']:
        obs=[a[field].get(k,fill) for k in keys]
        vals[field]=None if fill in obs else round(sum(obs)/n if field=='T2M' else sum(obs),2)
    return vals
out=[]
for m,d,n in [(8,18,7),(8,23,2),(8,24,1)]:
    obs=summarize(2026,m,d,n);controls=[summarize(y,m,d,n) for y in range(1996,2026)]
    out.append(dict(ending_day=d,days=n,current=obs,control_median={f:median(x[f] for x in controls if x[f] is not None) for f in obs}))
print(json.dumps(dict(api=url,parameters=obj.get('parameters'),header=obj['header'],results=out)))
