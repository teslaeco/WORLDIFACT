import json, urllib.request as u, urllib.parse as p, hashlib
from collections import Counter
url='https://planetarycomputer.microsoft.com/api/stac/v1/search?'+p.urlencode(dict(collections='landsat-c2-l2',bbox='18.9963,53.5923,19.0040,53.5969',datetime='1982-01-01T00:00:00Z/2026-12-10T23:59:59Z',limit=1000,fields='id,properties.datetime,links'))
seen=set(); items={}
while url and url not in seen:
    seen.add(url)
    doc=json.load(u.urlopen(url,timeout=55))
    for s in doc['features']:items[s['id']]=s['properties']['datetime']
    url=next((l['href'] for l in doc['links'] if l['rel']=='next'),None)
print(json.dumps(dict(count=len(items),years=sorted(Counter(v[:4] for v in items.values()).items()),pages=len(seen),example=sorted(items)[:2],ids_sha256=hashlib.sha256('\n'.join(sorted(items)).encode()).hexdigest())))