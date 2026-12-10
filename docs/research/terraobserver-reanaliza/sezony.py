import csv,sys,json
from collections import defaultdict
from statistics import median
def season(d):
    y,m=map(int,d[:7].split('-'))
    if m in (12,1,2):return y+(m==12),'DJF'
    return y, ('MAM' if m<=5 else 'JJA' if m<=8 else 'SON')
def summarize(rows):
    groups=defaultdict(list)
    for r in rows:groups[season(r[1])].append(r)
    header=['year','season','scenes','readable','days','days_clear90','days_waterflag','med_flag_ha','max_flag_ha','med_qa_unknown_ha','days_clear75','med_flag75_ha']
    yield header
    first=min(y for y,_ in groups);last=max(y for y,_ in groups)
    for year,period in [(y,s) for y in range(first,last+1) for s in ("DJF","MAM","JJA","SON") if y<last or (y,s) in groups]:
        allrows=groups.get((year,period),[])
        by_day={}
        usable=[r for r in allrows if r[2] is not None]
        for r in sorted(usable,key=lambda r:(-r[2],r[0])):
            by_day.setdefault(r[1],r)
        selected=[r for r in by_day.values() if r[2]>=2250]
        loose=[r[3]/100 for r in by_day.values() if r[2]>=1875]
        flags=[r[3]/100 for r in selected]
        yield [year,period,len(allrows),len(usable),len(by_day),len(selected),sum(v>0 for v in flags),round(median(flags),3) if flags else '',max(flags) if flags else '',round(median((2500-r[2])/100 for r in selected),3) if flags else '',len(loose),round(median(loose),3) if loose else '']
if __name__=='__main__':
    rows=[json.loads(s) for s in sys.stdin if s.strip()]
    csv.writer(sys.stdout).writerows(summarize(rows))
