"""One-shot PRIVATE R2 publication of five verified procedural GAME benchmarks.

Never register them in any customer's paid library. No inference, points, API,
DELETE, global quota allocation, hidden rewrite or PRINT_READY claim.
"""
from __future__ import annotations
import hashlib,json,os,re,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runpod_worker'))
from storage import S3Store
OUTPUT=Path(os.environ.get('WORLDIFACT_PILOT_OUT','five-scene-game'))
PREFIX='benchmarks/2026-10-22/five-procedural-game-v1/'
MAX_TOTAL=10_000_000
NAMES=['01_earth','02_dragon','03_led_chess','04_paris_runway','05_desert_pv_excavation']
def validate():
    if (os.environ.get('GITHUB_REPOSITORY')!='teslaeco/WORLDIFACT' or
        os.environ.get('GITHUB_REF')!='refs/heads/main' or
        os.environ.get('GITHUB_RUN_ATTEMPT')!='1' or
        os.environ.get('WORLDIFACT_FIVE_PILOTS_CONFIRM')!='ONE-SHOT-PRIVATE-PROCEDURAL-GAME-R2' or
        os.environ.get('ARTIFACT_BUCKET')!='worldifact-artifacts'):
        raise RuntimeError('OPERATOR_SCOPE_NOT_AUTHORIZED')
    manifest_path=OUTPUT/'manifest.json'
    value=json.loads(manifest_path.read_bytes())
    if (value.get('revision')!='worldifact-five-text-procedural-game-v1' or
        value.get('aiInference') is not False or
        value.get('hasOriginal8KTextures') is not False or
        value.get('ownerGalleryRegistered') is not False or
        value.get('printReady') is not False or
        value.get('makeStatus')!='NOT_VALIDATED' or
        [x.get('name') for x in value.get('models',[])]!=NAMES):
        raise RuntimeError('INVALID_OR_MISLABELED_BENCHMARK_MANIFEST')
    evidence=[];total=0
    for x in value['models']:
        filename=x['name']+'.glb'
        if (x.get('filename')!=filename or x.get('makeStatus')!='NOT_VALIDATED'
            or x.get('printReady') is not False or
            x.get('provenance')!='PROCEDURAL_NON_NEURAL'
            or not isinstance(x.get('objects'),int) or x['objects']<1
            or not isinstance(x.get('triangles'),int) or x['triangles']<1):
            raise RuntimeError('INVALID_MODEL_EVIDENCE')
        file=OUTPUT/filename; data=file.read_bytes()
        if (file.is_symlink() or len(data)!=x['bytes'] or len(data)>5_000_000 or
            data[:4]!=b'glTF' or hashlib.sha256(data).hexdigest()!=x['sha256']):
            raise RuntimeError('MODEL_GLB_SHA_OR_SIZE_MISMATCH')
        total+=len(data);evidence.append((filename,file,x['sha256'],len(data)))
    if total>MAX_TOTAL:raise RuntimeError('PRIVATE_R2_UPLOAD_BUDGET_EXCEEDED')
    evidence.append(('manifest.json',manifest_path,hashlib.sha256(manifest_path.read_bytes()).hexdigest(),manifest_path.stat().st_size))
    return evidence

def main():
    entries=validate() # All five complete before any private R2 write.
    store=S3Store.from_env()
    results=[]
    for filename,file,digest,size in entries:
        key=PREFIX+filename
        # Read-only existing state, preserving an ambiguous partial upload.
        try:
            found=store.client.head_object(Bucket=store.bucket,Key=key)
        except Exception as exc:
            status=getattr(exc,'response',{}).get('ResponseMetadata',{}).get('HTTPStatusCode')
            code=getattr(exc,'response',{}).get('Error',{}).get('Code')
            if status!=404 or code not in ('404','NotFound','NoSuchKey'):
                raise RuntimeError('PRIVATE_R2_HEAD_UNCONFIRMED_NO_RETRY') from None
            found=None
        if found:
            if found.get('ContentLength')!=size or found.get('Metadata',{}).get('sha256')!=digest:
                raise RuntimeError('PRIVATE_R2_EXISTING_OBJECT_CONFLICT')
            status='PREVIOUS_IMMUTABLE_OBJECT_VERIFIED'
        else:
            try:store.put_file(key,file,'application/json' if filename=='manifest.json' else 'model/gltf-binary')
            except Exception:
                raise RuntimeError('PRIVATE_R2_PUT_ACK_UNKNOWN_RECONCILE_NO_RETRY') from None
            status='NEW_IMMUTABLE_R2_WRITE_SHA_READBACK'
        results.append({'artifact':filename,'bytes':size,'sha256':digest,'status':status})
    print(json.dumps({'status':'FIVE_PRIVATE_PROCEDURAL_BENCHMARKS_SAVED',
      'models':5,'objects':len(results),'bytes':sum(x['bytes'] for x in results),
      'r2BucketVerified':True,'customerGalleryChanged':False,'newGpuJobs':0,
      'customerPointsChanged':False,'printReady':False,'results':results},sort_keys=True))
if __name__=='__main__':main()
