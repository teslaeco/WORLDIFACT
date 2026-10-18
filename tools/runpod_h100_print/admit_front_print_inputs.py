"""Admit exact existing references into a new independent reconstruction scope."""
import json,hashlib,tempfile,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/runpod_worker'))
from storage import S3Store
from multiview_candidate import VIEWS

def main():
 spec=json.loads((ROOT/'ops/ROBOT_FRONT_PRINT_QUALIFICATION_20261018.json').read_text())
 store=S3Store.from_env();old=f"jobs/{spec['parentScope']}/{spec['parentJobId']}/inputs/";new=f"jobs/{spec['scope']}/{spec['jobId']}/"
 assets=[]
 with tempfile.TemporaryDirectory() as tmp:
  for view in VIEWS:
   for suffix in ('.png','.mask.png'):
    name=view+suffix;expected=spec['maskReview']['assets'][name];raw=store.read(old+name,12*1024**2)
    assert raw is not None and len(raw)==expected['bytes'] and hashlib.sha256(raw).hexdigest()==expected['sha256']
    path=Path(tmp)/name;path.write_bytes(raw);key=new+'inputs/'+name
    prior=store.read(key,12*1024**2)
    if prior is None:store.put_file(key,path,'image/png')
    else:assert prior==raw
    assert store.read(key,12*1024**2)==raw
    assets.append({'key':key,**expected,'mime':'image/png'})
 receipt={'state':'PRIVATE_FOUR_VIEW_INPUTS_HASH_VERIFIED','jobId':spec['jobId'],'sourceSha256':spec['sourceSha256'],'assets':assets,'gpuCalls':0,'productionEnabled':False}
 assert store.create_json(new+'input-receipt.json',receipt)
 out=ROOT/'front-print-input-proof';out.mkdir();(out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
 print(json.dumps({'state':receipt['state'],'jobId':spec['jobId'],'gpuCalls':0}))
if __name__=='__main__':main()
