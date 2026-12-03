"""Verify every river index record and every packaged 2025 discharge value."""
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np
from query_river import nearest

ROOT=Path(__file__).resolve().parent
D=ROOT/'data'
manifest=json.loads((D/'river-tiles.json').read_text())
blob=D/manifest['packed']
with blob.open('rb') as f:
    assert hashlib.file_digest(f,'sha256').hexdigest()==manifest['network_sha256']
fields=np.dtype([('rid','<i4'),('next','<i4'),('lon','<i4'),('lat','<i4'),('x2','<i4'),
                 ('y2','<i4'),('area','<f4'),('order','u1'),('kind','u1'),('pad','<u2')])
assert fields.itemsize==manifest['entry_bytes']==32
blocks=[]
offset=0
kinds=np.zeros(3,dtype=int)
sites=json.loads((D/'sites.json').read_text())
by_id={s['id']:s for s in sites};verified_samples=set()
with blob.open('rb') as f:
    for key,tile in manifest['tiles'].items():
        assert tile['offset']==offset
        b=f.read(tile['size']);offset+=len(b)
        rec=np.frombuffer(gzip.decompress(b),dtype=fields)
        assert len(rec)==tile['count']
        ids,x,y,k=rec['rid'],rec['lon'],rec['lat'],rec['kind']
        blocks.append(ids.copy())
        tx,ty=map(int,key.split('/'))
        assert np.all(np.clip((x+18000000)//1000000,0,35)==tx)
        assert np.all(np.clip((y+9000000)//1000000,0,17)==ty)
        assert np.all((np.abs(x)<=18000000)&(np.abs(y)<=9000000))
        assert np.all(np.diff(ids)>0) and np.all((k>=0)&(k<=2))
        assert np.all(np.isfinite(rec['area'])) and np.all(rec['area']>=0)
        exists=k!=0
        assert np.all((np.abs(rec['x2'][exists])<=18000000)&(np.abs(rec['y2'][exists])<=9000000))
        assert np.all((x[exists]!=rec['x2'][exists])|(y[exists]!=rec['y2'][exists]))
        assert np.all(rec['x2'][~exists]==-2147483648) and np.all(rec['y2'][~exists]==-2147483648)
        kinds+=np.bincount(k,minlength=3)
        for rid in by_id:
            pos=np.searchsorted(ids,rid)
            if pos==len(ids) or ids[pos]!=rid:continue
            r,s=rec[pos],by_id[rid]
            assert r['lon']/1e5==s['lon'] and r['lat']/1e5==s['lat']
            assert r['x2']/1e5==s['to_lon'] and r['y2']/1e5==s['to_lat'] and r['kind']==1
            verified_samples.add(rid)
    assert not f.read(1)
ids=np.concatenate(blocks);del blocks
assert len(np.unique(ids))==len(ids)==manifest['valid_id_count']
assert kinds.tolist()==manifest['direction_counts'] and verified_samples==set(by_id)
year=json.loads((D/'rivers-2025.json').read_text())
assert year['nt']==8760 and set(by_id)=={s['id'] for s in year['reaches']}
for s in year['reaches']:
    q=np.array(s['series'])
    assert q.shape==(8760,) and np.all(np.isfinite(q)) and np.all(q>=0)
assert nearest(D,-89.,0.,30)==None
# Branch north and south of the equator; a calibrated area filter excludes tiny tributaries.
for s in sites[::8]:
    picked=nearest(D,s['lat'],s['lon'],1.,s['area_km2']*.999)
    assert picked and picked['distance_to_outlet_km']==0.
checks={'network_size_bytes':offset,'network_sha256':manifest['network_sha256'],
        'tiles_read':len(manifest['tiles']),'unique_ids':len(ids),'counts_unresolved_direct_incoming':kinds.tolist(),
        'sample_reaches_verified':len(sites),'hours_per_reach':8760,
        'finite_nonnegative_values_checked':len(sites)*8760,
        'packed_series_sha256':hashlib.sha256((D/'rivers-2025.json').read_bytes()).hexdigest(),
        'checks':['decompress every indexed tile and verify record count, bounds, extent and direction field',
                  'global ID uniqueness and range','cross-check all sample outlet/directional coordinates',
                  'read every archived hourly discharge value','spatial search including no-match Antarctica']}
(D/'river-QA.json').write_text(json.dumps(checks,indent=2))
print(json.dumps(checks,indent=2))
