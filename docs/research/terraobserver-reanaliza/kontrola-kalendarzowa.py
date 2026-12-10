import csv, io, json, hashlib, urllib.request as u
from datetime import date, datetime, timedelta
from collections import Counter, defaultdict
url='https://data.nasa.gov/docs/legacy/Global_Landslide_Catalog_Export/Global_Landslide_Catalog_Export_rows.csv'
import subprocess
raw=subprocess.check_output(['curl','-fsSL','--retry','2','--max-time','45',url])
events=defaultdict(list)
for r in csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))):
    if r['country_code']!='BT' or not r['event_date']: continue
    day=datetime.strptime(r['event_date'].split()[0],'%m/%d/%Y').date()
    if date(2007,1,1)<=day<date(2016,1,1): events[day].append(r['event_id'])
start=date(2007,1,1)
days=[start+timedelta(days=n) for n in range((date(2016,1,1)-start).days)]
train=[d for d in days if d.year<=2012]
test=[d for d in days if d.year>2012]
# Monthly rate learned from training days only; flag the highest-rate month.
def rate(m):
    ds=[d for d in train if d.month==m]
    return sum(d in events for d in ds)/len(ds)
month=max(range(1,13),key=rate)
metrics=Counter((('TP' if d in events else 'FP') if d.month==month else ('FN' if d in events else 'TN')) for d in test)
print(json.dumps(dict(source_sha256=hashlib.sha256(raw).hexdigest(),train_days=len(train),train_positive=sum(d in events for d in train),test_days=len(test),month=month,metrics=metrics,events={d.isoformat():v for d,v in sorted(events.items())})))