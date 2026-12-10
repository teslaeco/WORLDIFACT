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
current=[]
for r in a:
    if r['time'][:4]!='2026':continue
    s={k:r[k] for k in ['id','time','latitude','longitude','mag','updated','type']}
    s['km_test']=round(distance(float(r['latitude']),float(r['longitude']),30.234961,83.056124),1)
    s['km_slope']=round(distance(float(r['latitude']),float(r['longitude']),28.271,85.515),1)
    try:
        d=json.loads(load('https://earthquake.usgs.gov/fdsnws/event/1/query?format=geojson&includesuperseded=true&eventid='+r['id']))
        times=[v['updateTime'] for k in ['origin','phase-data'] for v in d['properties']['products'].get(k,[]) if v.get('status')!='DELETE']
        s['earliest_archived_product']=dt.datetime.fromtimestamp(min(times)/1000,dt.timezone.utc).isoformat() if times else None
    except Exception:s['earliest_archived_product']=None
    current.append(s)
print(json.dumps(dict(source=url,sha256=hashlib.sha256(raw).hexdigest(),count=len(a),events=current)))
