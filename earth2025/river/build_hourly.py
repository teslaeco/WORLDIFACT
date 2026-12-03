"""Download real hourly discharge for the selected NETWORK REACHES; no account required."""
import argparse
import concurrent.futures
import csv
from datetime import datetime, timezone, timedelta
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import subprocess
import time

ROOT=Path(__file__).resolve().parent
START=datetime(2025,1,1,tzinfo=timezone.utc)
END=datetime(2026,1,1,tzinfo=timezone.utc)
BASE="https://geoglows.ecmwf.int/api/v2/retrospectivehourly/"
def fetch(reach, cache):
 path=cache/f"{reach['id']}.csv"
 url=f"{BASE}{reach['id']}?start_date=20250101&end_date=20260101&format=csv"
 if not path.exists():
  tmp=path.with_suffix('.part')
  subprocess.run(["curl","-fsSL","--max-time","130","--retry","2","--retry-delay","2",url,"-o",str(tmp)],check=True)
  tmp.replace(path)
 with path.open() as f:
  rows=csv.reader(f);header=next(rows)
  if header!=['time',str(reach['id'])]:raise ValueError((path,header))
  values=[None]*8760
  for t,qstr in rows:
   t=datetime.fromisoformat(t)
   if not START<=t<END:continue
   dt=(t-START).total_seconds()
   assert dt%3600==0 and t.utcoffset()==timedelta(0)
   idx=int(dt/3600)
   assert values[idx] is None
   q=float(qstr)
   assert math.isfinite(q) and q>=0,(path,t,q)
   values[idx]=q
  assert all(v is not None for v in values),(path,sum(v is None for v in values))
 reach=dict(reach,series=values,csv_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
 print(reach['name'],reach['id'],min(values),max(values),flush=True)
 return reach
def main(directory,workers):
 cache=ROOT/'cache/series';cache.mkdir(parents=True,exist_ok=True)
 reaches=json.loads((directory/'sites.json').read_text())
 with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
  records=list(pool.map(lambda r:fetch(r,cache),reaches))
 payload={'version':1,'start':'2025-01-01T00:00:00Z','step_hours':1,'nt':8760,'units':'m3/s','source':'GEOGLOWS v2 ERA5-forced retrospective hourly mean discharge over the hour beginning at the UTC timestamp.','method':'Annual selected reaches only, discharge at catchment outlet; native downstream routing link direction, no measured local velocity.','license':'CC BY 4.0','source_url':'https://registry.opendata.aws/geoglows-v2/','attribution':'Contains information from the GEOGLOWS ECMWF Streamflow Service which is made available under the Creative Commons CC BY 4.0 License.','reaches':records}
 raw=json.dumps(payload,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
 (directory/'rivers-2025.json').write_bytes(raw)
 print(len(raw),len(records),'first',records[0]['name'],flush=True)
if __name__=='__main__':
 a=argparse.ArgumentParser()
 a.add_argument('--data-dir',type=Path,default=ROOT/'data')
 a.add_argument('--workers',type=int,default=4)
 s=a.parse_args();main(s.data_dir,s.workers)
