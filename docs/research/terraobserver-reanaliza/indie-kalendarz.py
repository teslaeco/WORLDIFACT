import csv,io,json,math,hashlib,subprocess,sys
from datetime import date,timedelta,datetime
from collections import Counter,defaultdict
url='https://data.nasa.gov/docs/legacy/Global_Landslide_Catalog_Export/Global_Landslide_Catalog_Export_rows.csv'
raw=subprocess.check_output(['curl','-fsSL','--retry','2','--max-time','50',url])
events=defaultdict(list)
# Fixed region in India, west of Nepal. One-degree cell x civil day.
cells=[(y,x) for y in range(29,33) for x in range(76,81)]
for r in csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))):
    if r['country_code']!='IN' or not r['latitude'] or not r['longitude'] or not r['event_date']:continue
    cell=(math.floor(float(r['latitude'])),math.floor(float(r['longitude'])))
    day=datetime.strptime(r['event_date'].split()[0],'%m/%d/%Y').date()
    if cell in cells and date(2007,1,1)<=day<date(2016,1,1):events[(cell,day)].append(r['event_id'])
days=[date(2007,1,1)+timedelta(days=n) for n in range((date(2016,1,1)-date(2007,1,1)).days)]
train=[d for d in days if d.year<=2012]; test=[d for d in days if d.year>=2013]
# One prespecified peak month pooled across training cells, no location selected by labels.
def rate(month):
    ds=[d for d in train if d.month==month]
    return sum((cell,d) in events for cell in cells for d in ds)/(len(cells)*len(ds))
peak=max(range(1,13),key=rate)
metrics=Counter()
for cell in cells:
    for d in test:
        pos=(cell,d) in events;flag=d.month==peak
        metrics['TP' if pos and flag else 'FP' if flag else 'FN' if pos else 'TN']+=1
if '--csv' in sys.argv:
    writer=csv.writer(sys.stdout);writer.writerow(['south','west','target_day','split','target_month','reported_event_ids','catalog_label'])
    for cell in cells:
        for d in days:
            ids=events.get((cell,d),[])
            writer.writerow([*cell,d,'train' if d.year<=2012 else 'test',d.month,'|'.join(ids),int(bool(ids))])
else:
    print(json.dumps(dict(source=url,sha256=hashlib.sha256(raw).hexdigest(),n_train=len(train)*len(cells),n_test=len(test)*len(cells),train_pos=sum(d.year<=2012 for _,d in events),peak_month=peak,metrics=metrics,sites=cells,events=[[list(c),d.isoformat(),ids] for (c,d),ids in sorted(events.items())])))
