"""Archive original daily global NOAA-20 VIIRS reflectance mosaics without filling gaps."""
import concurrent.futures as cf
import datetime as dt
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from PIL import Image
ROOT=Path(__file__).resolve().parent
RAW=ROOT/'raw'
OUT=ROOT/'out'
RAW.mkdir(exist_ok=True); OUT.mkdir(exist_ok=True)
SOURCE='https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi?SERVICE=WMS&VERSION=1.1.1&REQUEST=GetMap&LAYERS=VIIRS_NOAA20_CorrectedReflectance_TrueColor&STYLES=&SRS=EPSG%3A4326&BBOX=-180,-90,180,90&WIDTH=1024&HEIGHT=512&FORMAT=image%2Fjpeg&TIME='
def get(day):
    key=day.isoformat()
    path=RAW/(key+'.jpg')
    if not path.exists():
        tmp=path.with_suffix('.part')
        p=subprocess.run(['curl','-fsSL','--retry','2','--retry-delay','1','--max-time','60',SOURCE+key,'-o',str(tmp)],capture_output=True)
        if p.returncode:return key,None
        try:
            with Image.open(tmp) as im:
                assert im.format=='JPEG' and im.size==(1024,512)
                im.load()
                assert im.convert('L').getextrema()[1]>40
            tmp.replace(path)
        except Exception:return key,None
    return key,path
def main():
    base=dt.date(2025,1,1)
    days=[base+dt.timedelta(days=i) for i in range(365)]
    if "--pack" not in sys.argv:
        with cf.ThreadPoolExecutor(max_workers=2) as pool:
            for i,(_key,_path) in enumerate(pool.map(get,days),1):
                if i%25==0: print("checked",i,flush=True)
    info={'year':2025,'source':'NOAA-20 VIIRS Corrected Reflectance (True Color), NASA GIBS','size':[1024,512],'crs':'EPSG:4326','bbox':[-180,-90,180,90],'cadence':'daily multi-swath UTC mosaic','source_url_template':SOURCE+'{date}','attribution':'Imagery provided by NASA Worldview, part of NASA EOSDIS. JPSS/NOAA-20 VIIRS.','missing_note':'Dark gaps can represent absence of daylight or observation. No interpolation.','days':{}}
    hashes=set()
    for month in range(1,13):
        name=f'viirs-2025-{month:02d}.dat'
        with (OUT/name).open('wb') as dest:
            for d in (d for d in days if d.month==month):
                key=d.isoformat();p=RAW/(key+'.jpg')
                if not p.exists():continue
                with Image.open(p) as im:
                    im.load()
                    if im.size!=(1024,512) or im.format!='JPEG' or im.convert('L').getextrema()[1]<=40:
                        raise ValueError(f'Niewłaściwe zdjęcie {key}')
                data=p.read_bytes();digest=hashlib.sha256(data).hexdigest()
                info['days'][key]={'file':name,'offset':dest.tell(),'bytes':len(data),'sha256':digest}
                hashes.add(digest);dest.write(data)
    info['unique_images']=len(hashes);(OUT/'imagery.json').write_text(json.dumps(info,separators=(',',':')))
    print('retrieved/unique',len(info['days']),len(hashes),flush=True)
if __name__=='__main__':main()
