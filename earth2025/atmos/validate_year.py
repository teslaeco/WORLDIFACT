"""Compare sampled annual fields with Google's separately encoded copy of the C3S ERA5 source."""
from pathlib import Path
import json,hashlib
from datetime import datetime,timedelta,timezone
import numpy as np
from fetch_era_event import BASE,EPOCH,read_blob,decompress
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'out';RAW=ROOT/'raw'/'qa';RAW.mkdir(parents=True,exist_ok=True)
START=datetime(2025,1,1,tzinfo=timezone.utc)
lats=np.arange(-87.5,90,5);lons=np.arange(-177.5,180,5)
lat_ids=np.int32((90-lats)*4);lon_ids=np.int32((lons%360)*4)
results=[]
for day in [START,datetime(2025,3,14,19,tzinfo=timezone.utc),datetime(2025,12,31,23,tzinfo=timezone.utc)]:
    u=day.strftime('%Y%m%dT%H%MZ')
    idx=int((day-EPOCH).total_seconds()//3600)
    source_split=int((day-datetime(1970,1,1,tzinfo=timezone.utc)).total_seconds()//3600)
    for layer,var in [('low','low_cloud_cover'),('mid','medium_cloud_cover'),('high','high_cloud_cover')]:
        url=f'{BASE}{var}/{idx}.0.0'
        blob=read_blob(url,RAW/f'{var}-{u}.bin')
        archive=decompress(blob,'<f4').reshape(721,1440)[lat_ids[:,None],lon_ids[None,:]]
        tmp=ROOT/'tmp'/'annual'/f'{layer}-{source_split//504}.npz'
        if not tmp.exists():continue
        sample=np.load(tmp)['cloud'][source_split%504].astype('f4')
        keep=np.isfinite(archive)&(sample!=255)
        delta=sample[keep]-100*archive[keep]
        results.append({'time':u,'layer':layer,'points':int(keep.sum()),'mae_percent_points':float(np.mean(abs(delta))),
                        'max_abs_percent_points':float(np.max(abs(delta))),
                        'p99_abs_percent_points':float(np.percentile(abs(delta),99)),
                        'mean_bias_percent_points':float(np.mean(delta)),'sha256_raw':hashlib.sha256(blob).hexdigest(),'url':url})
        print(u,layer,results[-1]['mae_percent_points'],flush=True)
(OUT/'clouds-crosscheck.json').write_text(json.dumps(results,indent=2))
