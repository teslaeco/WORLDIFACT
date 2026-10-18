"""Export the existing final MAKE and render it; no regeneration or GPU API."""
import json,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tools/runpod_worker'))
from storage import S3Store,digest
from tools.runpod_h100_print.execute_front_print import SPEC,RUN,read_json,prefix,require
from tools.runpod_h100_print.collect import download
from tools.runpod_h100_print.prepare_four_view_masks import seal

def main():
 visual_only='--visual-only' in sys.argv
 spec,cfg=json.loads(SPEC.read_bytes()),json.loads(RUN.read_bytes())
 store=S3Store.from_env();p=prefix(spec);source=p+'manufacturing/cpu-solid-v4/'
 receipt=read_json(store,source+'result.json')
 require(receipt['finalGroup']=='refined-2' and receipt['sliceCompleted'] and receipt['topologyPassed'],'FINAL_MAKE_REQUIRED')
 require(receipt['wallThickness']['samplesBelowThreshold']==0,'THICKNESS_FAILED')
 delivery=ROOT/'front-final-make-delivery';delivery.mkdir()
 visuals=ROOT/'front-final-render-delivery';visuals.mkdir()
 with tempfile.TemporaryDirectory(prefix='front-final-') as tmp:
  root=Path(tmp)
  for item in receipt['files']:
   if not item['key'].startswith(source+'refined-2/'):continue
   name=item['key'].split('/')[-1]
   if name=='voxel-solid.npz' or (visual_only and name!='make.glb'):continue
   require(item['bytes']<300*1024**2 and name==Path(name).name,'FILE_BOUND')
   target=root/name;download(store.client,store.bucket,item,target)
   seal(target.read_bytes(),cfg['recipientPublicKeyPem'],delivery/(name+'.sealed'))
  seal(json.dumps(receipt,indent=2).encode(),cfg['recipientPublicKeyPem'],delivery/'cpu-result.json.sealed')
  require(digest(root/'make.glb')=='ef64bafccecdb0c148b4cb056784ed68b168d8845e0685bb63d268679046829c','EXACT_FINAL_GLB_REQUIRED')
  # Print only the tail of the local renderer diagnostic; it contains no credentials.
  if not visual_only:print('PRIOR_BLENDER_DIAGNOSTIC', (root/'blender.log').read_text()[-5000:])
  with (root/'render-final.log').open('w') as log:
   run=subprocess.run(['blender','--background','--threads','2','--python',str(ROOT/'tools/runpod_h100_print/render_front_make.py'),'--',str(root)],stdout=log,stderr=subprocess.STDOUT,timeout=900)
  output=[]
  for name in ('make.blend','make_front.png','make_three_quarter.png','make_back.png','render-qa.json','render-final.log'):
   path=root/name
   if path.is_file():
    output.append(store.put_file(source+('visual-v2/' if visual_only else 'visual-v1/')+name,path,'application/octet-stream'))
    seal(path.read_bytes(),cfg['recipientPublicKeyPem'],visuals/(name+'.sealed'))
  summary={'sourceRevision':'cpu-solid-v4/refined-2','sourceGlbSha256':digest(root/'make.glb'),'geometryRegenerated':False,'cpuOnly':True,'renderReturnCode':run.returncode,'renderCompleted':all((root/n).exists() for n in ('make_front.png','make_three_quarter.png','make_back.png','render-qa.json')),'printReady':False,'files':output}
  require(store.create_json(source+('visual-v2/' if visual_only else 'visual-v1/')+'result.json',summary),'VISUAL_RECEIPT_EXISTS')
  seal(json.dumps(summary,indent=2).encode(),cfg['recipientPublicKeyPem'],visuals/'visual-result.json.sealed')
  print(json.dumps({k:v for k,v in summary.items() if k!='files'}))
  if run.returncode:print((root/'render-final.log').read_text()[-5000:])
  require(run.returncode==0 and summary['renderCompleted'],'VISUAL_RENDER_FAILED')
if __name__=='__main__':main()
