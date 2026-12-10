import urllib.request as u,urllib.parse as p,json,csv,io,hashlib,datetime as dt,math
def load(url):
    for n in range(3):
        try:return u.urlopen(url,timeout=45).read()
        except OSError:
            if n==2:raise
def distance(lat,lon,la,lo):
    a,b,c,d=map(math.radians,[lat,lon,la,lo])
    return 2*6371*math.asin(math.sqrt(math.sin((c-a)/2)**2+math.cos(a)*math.cos(c)*math.sin((d-b)/2)**2))
url="https://earthquake.usgs.gov/fdsnws/event/1/query?format=csv&minlatitude=27&maxlatitude=31&minlongitude=82&maxlongitude=87&minmagnitude=4&starttime=1996-08-26T02:52:10&endtime=2026-08-26T02:52:09"
raw=load(url);a=list(csv.DictReader(io.StringIO(raw.decode())))
areas={'TEST015':(30.234961,83.056124),'Langtang':(28.271,85.515)}
end=dt.datetime(2026,8,26,2,52,10,tzinfo=dt.timezone.utc)
out=[]
for name,(lat,lon) in areas.items():
    for radius in [50,100,200]:
        subset=[r for r in a if distance(float(r['latitude']),float(r['longitude']),lat,lon)<=radius]
        for tag,cut in [('30y',end.replace(year=1996)),('2026',end.replace(month=1,day=1,hour=0,minute=0,second=0)),('7d',end-dt.timedelta(days=7)),('48h',end-dt.timedelta(hours=48)),('24h',end-dt.timedelta(hours=24))]:
            q=[r for r in subset if dt.datetime.fromisoformat(r['time'].replace('Z','+00:00'))>=cut]
            out.append(dict(area=name,radius=radius,window=tag,n=len(q),ids=[r['id'] for r in q] if tag!='30y' else None))
print(json.dumps(out))