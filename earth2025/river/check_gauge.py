"""Match official IMGW hydrological-year station records by calendar date to GEOGLOWS UTC-day means."""
import csv,io,json,hashlib,sys,zipfile
from datetime import date
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parent
reach_id=240223234
gauge_id='153180100'
model_path=ROOT/'cache/series'/f'{reach_id}.csv'
gauge_file=Path(sys.argv[1])
out=ROOT/'data'
with zipfile.ZipFile(gauge_file) as arc:
 reader=csv.reader(io.TextIOWrapper(arc.open('codz_2025.csv'),encoding='cp1250'))
 obs={}
 for r in reader:
  if r[0]!=gauge_id or r[7] in ('','99999.999'):continue
  hydroy=int(r[3]);m=int(r[9]);d=int(r[5]);day=date(hydroy-int(m>=11),m,d)
  if day.year==2025:obs[day.isoformat()]=float(r[7])
series={}
with model_path.open() as f:
 r=csv.reader(f);next(r)
 for t,q in r:
  if t[:10] in obs:series.setdefault(t[:10],[]).append(float(q))
days=sorted(set(obs)&set(series));assert len(days)==304 and all(len(series[t])==24 for t in days)
modeled=np.array([np.mean(series[t]) for t in days]); observed=np.array([obs[t] for t in days])
with (out/'wisla-gauge-2025.csv').open('w') as f:
 r=csv.writer(f);r.writerow(['calendar_date','IMGW_reported_discharge_m3s','GEOGLOWS_mean_of_24_UTC_hours_m3s']);r.writerows((t,format(a,'.3f'),format(b,'.4f')) for t,a,b in zip(days,observed,modeled))
e=modeled-observed
stats={'site':'Wisła – Grudziądz','reach_id':reach_id,'IMGW_gauge_id':gauge_id,'dates':[days[0],days[-1]],'daily_pairs':len(days),'mean_IMGw_m3s':float(observed.mean()),'mean_model_m3s':float(modeled.mean()),'bias_model_minus_gauge_m3s':float(e.mean()),'mae_m3s':float(np.abs(e).mean()),'RMSE_m3s':float(np.sqrt(np.mean(e**2))),'pearson_r':float(np.corrcoef(observed,modeled)[0,1]),'Nash_Sutcliffe_efficiency':float(1-np.sum(e**2)/np.sum((observed-observed.mean())**2)),'IMGW_archive_sha256':hashlib.sha256(gauge_file.read_bytes()).hexdigest(),'IMGW_source':'https://danepubliczne.imgw.pl/data/dane_pomiarowo_obserwacyjne/dane_hydrologiczne/dobowe/2025/codz_2025.zip','geoglows_source':f'https://geoglows.ecmwf.int/api/v2/retrospectivehourly/{reach_id}?start_date=20250101&end_date=20260101&format=csv','note':'IMGW-PIB daily station-reported discharge (data format COPRZP) paired on the calendar day with the model 00–24 UTC mean. Subdaily gauge aggregation times and station-to-reach boundaries may differ. This hydrological-year release ends in October. No station value is filled or invented.'}
(out/'wisla-validation.json').write_text(json.dumps(stats,indent=2))
print(json.dumps(stats,ensure_ascii=False,indent=2))
