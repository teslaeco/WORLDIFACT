"""Independent full-byte readback of ONE known native-text H100 result from private R2.

Run only after the exact owner-approved paid GitHub workflow succeeds. GET-only:
no inference, provider requests, R2 writes, customer points or public access.
"""
from __future__ import annotations
import hashlib,json,math,os,re,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runpod_worker'))
import numpy as np
import trimesh
from storage import S3Store

JOB_ID='f9ff09f3-e395-4bc4-ba53-76c26230f830'
SCOPE='55055d5f79ce5573d5fb08fb0b0ca7295fe32385ba172872dc2843b51d5d7249'
PREFIX=f'jobs/native-text-pilot-v1/{SCOPE}/{JOB_ID}/'
MODEL='openai/shap-e:text300M'
REV='worldifact-native-text-shap-e-pilot-v1'
SHA=re.compile(r'[a-f0-9]{64}')
MAX_GLB=64*1024*1024
class QARefused(ValueError):pass

def need(ok,code):
 if not ok:raise QARefused(code)
def verify_existing_result(store, *, job_id=JOB_ID, scope=SCOPE, subject='dragon'):
 prefix=f'jobs/native-text-pilot-v1/{scope}/{job_id}/'
 raw=store.read(prefix+'result.json',262144)
 need(raw is not None,'EXPERIMENTAL_NEURAL_RESULT_MISSING')
 try:result=json.loads(raw)
 except (ValueError,TypeError):raise QARefused('EXPERIMENTAL_NEURAL_RESULT_INVALID') from None
 need(type(result) is dict and result.get('revision')==REV
  and result.get('jobId')==job_id and result.get('scope')==scope
  and result.get('model')==MODEL and result.get('subject')==subject
  and result.get('state')=='GAME_EXPERIMENTAL_REVIEW_REQUIRED'
  and result.get('realTextConditioning') is True
  and result.get('referenceImages')==0 and result.get('has8kTextures') is False
  and result.get('makeReady') is False and result.get('printReady') is False
  and result.get('ownerGalleryRegistered') is False,
  'NEURAL_RESULT_PROVENANCE_MISMATCH')
 art=result.get('artifact')
 need(type(art) is dict and art.get('key')==prefix+'outputs/game.glb'
  and isinstance(art.get('sha256'),str) and SHA.fullmatch(art['sha256'])
  and type(art.get('bytes')) is int and 28<=art['bytes']<=MAX_GLB
  and art.get('mime')=='model/gltf-binary','NEURAL_GLB_IDENTITY_INVALID')
 head=store.client.head_object(Bucket=store.bucket,Key=art['key'])
 need(head.get('ContentLength')==art['bytes'] and
  head.get('Metadata',{}).get('sha256')==art['sha256'],
  'NEURAL_GLB_R2_HEAD_MISMATCH')
 response=store.client.get_object(Bucket=store.bucket,Key=art['key'])
 need(response.get('ContentLength')==art['bytes'],'NEURAL_GLB_R2_READ_SIZE_MISMATCH')
 received=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix='worldifact-neural-readback-') as tmp:
  glb=Path(tmp)/'game.glb'
  with glb.open('xb') as out:
   while True:
    try:chunk=response['Body'].read(1024*1024)
    except Exception:raise QARefused('NEURAL_GLB_STREAM_UNAVAILABLE') from None
    if not chunk:break
    received+=len(chunk)
    need(received<=MAX_GLB and received<=art['bytes'],'NEURAL_GLB_R2_STREAM_OVERFLOW')
    digest.update(chunk);out.write(chunk)
  response['Body'].close()
  need(received==art['bytes'] and digest.hexdigest()==art['sha256'],
       'NEURAL_GLB_FULL_SHA256_MISMATCH')
  try:scene=trimesh.load(glb,force='scene')
  except Exception:raise QARefused('NEURAL_GLB_DECODE_FAILED') from None
  mesh_count=len(scene.geometry)
  triangles=sum(len(x.faces) for x in scene.geometry.values())
  bounds=np.asarray(scene.bounds,dtype=float)
  need(mesh_count>0 and 100<=triangles<=2000000
       and bounds.shape==(2,3) and np.isfinite(bounds).all()
       and (bounds[1]>bounds[0]).all(),'NEURAL_GLB_GEOMETRY_INVALID')
  geometry=result.get('geometry')
  need(type(geometry) is dict and geometry.get('meshCount')==mesh_count
       and geometry.get('triangleCount')==triangles,
       'NEURAL_GLB_REPORTED_TRIANGLES_MISMATCH')
  return {'status':'NEURAL_TEXT_3D_GAME_GLB_FULL_HASH_VERIFIED',
          'jobId':job_id,'model':MODEL,'bytes':received,
          'glbSha256':digest.hexdigest(),'meshes':mesh_count,'triangles':triangles,
          'bounds':[[round(float(n),5) for n in b] for b in bounds],
          'sourceTextOnly':True,'R2GET':True,'R2Wwrites':0,'providerCalls':0,
          'ownerGalleryRegistered':False,'printReady':False,'8kOriginals':False}

def main():
 if (os.environ.get('GITHUB_REPOSITORY')!='teslaeco/WORLDIFACT' or
     os.environ.get('GITHUB_EVENT_NAME')!='workflow_run' or
     os.environ.get('APPROVED_H100_SOURCE_RUN_ID')!='39767834512' or
     os.environ.get('APPROVED_H100_SOURCE_SHA')!='ded9c487a55d614e8e50baf1b21cd84b814b6799' or
     os.environ.get('ARTIFACT_BUCKET')!='worldifact-artifacts'):
   raise QARefused('EXPECTED_H100_COMPLETED_IDENTITY_REQUIRED')
 try:
  report=verify_existing_result(S3Store.from_env())
  print(json.dumps(report,sort_keys=True))
 except QARefused as e:
  print(json.dumps({'status':'READBACK_REFUSED','reason':str(e),'providerCalls':0}))
  raise SystemExit(2)
 except Exception:
  print(json.dumps({'status':'READBACK_UNCONFIRMED','reason':'R2_OR_DECODER_ERROR','providerCalls':0}))
  raise SystemExit(2)
if __name__=='__main__':main()
