"""Retrieve the original March 14 2025 GOES image and a separately retrieved infrared cloud-height product."""
from pathlib import Path
import subprocess,json,hashlib
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parent
for name in ('raw','out','tmp'):
 (ROOT/name).mkdir(exist_ok=True)
prefix='2025/073/19/'
FILES={
 'east':('noaa-goes16','ABI-L2-CMIPC','OR_ABI-L2-CMIPC-M6C02_G16_s20250731901155_e20250731903528_c20250731904023.nc'),
 'west':('noaa-goes18','ABI-L2-CMIPC','OR_ABI-L2-CMIPC-M6C02_G18_s20250731901188_e20250731903561_c20250731904054.nc'),
 'height':('noaa-goes16','ABI-L2-ACHAC','OR_ABI-L2-ACHAC-M6_G16_s20250731901155_e20250731903528_c20250731906225.nc')}
def fetch(item):
 k,(bucket,product,name)=item
 u=f'https://{bucket}.s3.amazonaws.com/{product}/{prefix}{name}'
 p=ROOT/'raw'/f'{k}.nc'
 if not p.exists():
  tmp=p.with_suffix('.part')
  subprocess.run(['curl','-fsSL','--retry','2','--max-time','180',u,'-o',str(tmp)],check=True)
  tmp.replace(p)
 d={'file':name,'url':u,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'bytes':p.stat().st_size}
 print(k,d,flush=True);return k,d
if __name__=='__main__':
 (ROOT/'raw').mkdir(exist_ok=True);(ROOT/'out').mkdir(exist_ok=True)
 with ThreadPoolExecutor(3) as pool: data=dict(pool.map(fetch,FILES.items()))
 (ROOT/'out'/'goes-sources.json').write_text(json.dumps(data,indent=2))
