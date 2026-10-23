"""WORLDIFACT optional native TEXT->3D neural candidate, isolated from old TRELLIS.2 jobs.

This module is not enabled in the public Studio. Its real model path uses OpenAI
Shap-E text300M + transmitter, with hash-pinned local checkpoints and CUDA.
It NEVER converts text to an image, reads a reference PNG, loads a model on CPU,
downloads weights per paid job, mints credits, or marks MAKE/PRINT_READY.
"""
from __future__ import annotations
import hashlib,json,math,os,re,tempfile,time
from pathlib import Path
import numpy as np
import trimesh

REVISION='worldifact-native-text-shap-e-pilot-v1'
MODEL='openai/shap-e:text300M'
UUID=re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}')
SHA=re.compile(r'[0-9a-f]{64}')
CACHE_HASHES={
 'transmitter.pt':'af02a0b85a8abdfb3919584b63c540ba175f6ad4790f574a7fef4617e5acdc3b',
 'text_cond.pt':'e6b4fa599a7b3c3b16c222d5f5fe56f9db9289ff0b6575fbe5c11bc97106aad4',
 'transmitter_config.yaml':'ffe1bcb405104a37d9408391182ab118a4ef313c391e07689684f1f62071605e',
 'text_cond_config.yaml':'f290beeea3d3e9ff15db01bde5382b6e549e463060c0744f89c049505be246c1',
 'diffusion_config.yaml':'efcb2cd7ee545b2d27223979d41857802448143990572a42645cd09c2942ed57',
 # OpenAI Shap-E text model loads CLIP ViT-L/14 internally via
 # its default cwd-based cache. This exact CLIP SHA comes from upstream _MODELS.
 'ViT-L-14.pt':'b8cca3fd41ae0c99ba7e8951adf17d267cdb84cd88be6f7c2e0eca1737a03836'
}
MAX_GLB=64*1024*1024
PHASES=('CLAIMED','CUDA_VERIFIED','WEIGHTS_VERIFIED','MODELS_LOADED','LATENTS_SAMPLED',
        'MESH_DECODED','GLB_EXPORTED','GLB_UPLOADED','RESULT_COMMITTED')
SAFE_FAILURES=frozenset({'PINNED_NEURAL_MODEL_FILES_UNVERIFIED','NATIVE_TEXT_CUDA_GPU_REQUIRED',
 'NATIVE_TEXT_VRAM_UNQUALIFIED','NATIVE_TEXT_LATENT_COUNT_INVALID',
 'NATIVE_TEXT_NEURAL_MESH_INVALID','INVALID_NATIVE_TEXT_GLB',
 'INVALID_NATIVE_TEXT_GEOMETRY_COUNT','NATIVE_TEXT_PRIVATE_R2_SHA_MISMATCH',
 'NATIVE_TEXT_RESULT_CLAIM_CONFLICT','NATIVE_TEXT_R2_FINAL_READBACK_FAILED'})
class Refused(ValueError):pass
def need(p,code):
 if not p:raise Refused(code)
def immutable_sha(path):
 h=hashlib.sha256()
 with open(path,'rb') as f:
  for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
 return h.hexdigest()
def verify_weights(root:Path):
 root=root.resolve()
 for name,expected in CACHE_HASHES.items():
  target=root/name
  need(target.is_file() and not target.is_symlink() and
       target.resolve().parent==root and immutable_sha(target)==expected,
       'PINNED_NEURAL_MODEL_FILES_UNVERIFIED')
 return True
def validate(job,now=None):
 now=int(time.time()*1000) if now is None else now
 need(type(job) is dict and set(job)=={'revision','jobId','scope','subject','prompt','seed','expiresAt'},
      'INVALID_NATIVE_TEXT_ENVELOPE')
 need(job['revision']==REVISION and isinstance(job['jobId'],str) and UUID.fullmatch(job['jobId'])
      and isinstance(job['scope'],str) and SHA.fullmatch(job['scope']),
      'INVALID_NATIVE_TEXT_IDENTITY')
 need(job['subject'] in ('earth','dragon','chess','paris','desert-solar'),'UNAPPROVED_TEXT_SUBJECT')
 prompt=job['prompt']
 need(type(prompt) is str and 15<=len(prompt.strip())<=1800 and
      not any(ord(ch)<32 and ch not in ('\n','\t') for ch in prompt),
      'INVALID_NATIVE_TEXT_PROMPT')
 need(type(job['seed']) is int and 0<=job['seed']<2**31,'INVALID_NATIVE_TEXT_SEED')
 need(type(job['expiresAt']) is int and now<job['expiresAt']<=now+3600000,
      'EXPIRED_OR_UNBOUNDED_NATIVE_TEXT_JOB')
 return job
def fingerprint(job):
 return hashlib.sha256(json.dumps([job[k] for k in
   ('revision','jobId','scope','subject','prompt','seed','expiresAt')],
   ensure_ascii=False,separators=(',',':')).encode('utf8')).hexdigest()

def infer_shap_e(job,out,progress=lambda stage: None):
 """Actual direct prompt -> latent diffusion -> mesh; only called on qualified GPU."""
 import torch
 from shap_e.diffusion.sample import sample_latents
 from shap_e.diffusion.gaussian_diffusion import diffusion_from_config
 from shap_e.models.download import load_model,load_config
 from shap_e.util.notebooks import decode_latent_mesh
 need(torch.cuda.is_available(),'NATIVE_TEXT_CUDA_GPU_REQUIRED')
 device=torch.device('cuda:0')
 need(torch.cuda.get_device_properties(device).total_memory>=20_000_000_000,
      'NATIVE_TEXT_VRAM_UNQUALIFIED')
 progress('CUDA_VERIFIED')
 weights=Path(os.environ.get('WORLDIFACT_SHAPE_CACHE','/models/shap-e'))
 verify_weights(weights)
 progress('WEIGHTS_VERIFIED')
 torch.manual_seed(job['seed']);torch.cuda.manual_seed_all(job['seed'])
 transmitter=load_model('transmitter',device=device,cache_dir=str(weights))
 model=load_model('text300M',device=device,cache_dir=str(weights))
 diffusion=diffusion_from_config(load_config('diffusion',cache_dir=str(weights)))
 progress('MODELS_LOADED')
 with torch.inference_mode():
  latents=sample_latents(batch_size=1,model=model,diffusion=diffusion,
   guidance_scale=15.0,model_kwargs={'texts':[job['prompt']]},
   progress=False,clip_denoised=True,use_fp16=True,use_karras=True,
   karras_steps=64,sigma_min=1e-3,sigma_max=160,s_churn=0)
  need(len(latents)==1,'NATIVE_TEXT_LATENT_COUNT_INVALID')
  progress('LATENTS_SAMPLED')
  decoded=decode_latent_mesh(transmitter,latents[0]).tri_mesh()
  progress('MESH_DECODED')
  obj=out.with_suffix('.obj')
  with obj.open('w') as f:decoded.write_obj(f)
 mesh=trimesh.load(obj,force='mesh')
 need(isinstance(mesh,trimesh.Trimesh) and len(mesh.faces)>=100
      and np.isfinite(mesh.vertices).all(),'NATIVE_TEXT_NEURAL_MESH_INVALID')
 out.write_bytes(trimesh.Scene(mesh).export(file_type='glb'))
 progress('GLB_EXPORTED')
 return {'engine':MODEL,'realTextConditioning':True,'inputReferenceImages':0,
         'modelWeightsSha256':CACHE_HASHES['text_cond.pt']}

def run_once(job,store,*,infer=infer_shap_e,now=None):
 """One immutable job claim, one infer attempt and R2 HEAD-verified GLB upload."""
 j=validate(job,now);fp=fingerprint(j)
 prefix=f"jobs/native-text-pilot-v1/{j['scope']}/{j['jobId']}/"
 claim={'revision':REVISION,'fingerprint':fp,'subject':j['subject'],'engine':MODEL}
 if not store.create_json(prefix+'claim.json',claim):
  old=store.read(prefix+'claim.json',262144)
  need(old is not None and json.loads(old)==claim,'NATIVE_TEXT_JOB_CLAIM_CONFLICT')
  completed=store.read(prefix+'result.json',262144)
  need(completed is not None,'NATIVE_TEXT_INCOMPLETE_RECONCILE_NO_PAID_RETRY')
  result=json.loads(completed)
  need(result.get('fingerprint')==fp,'NATIVE_TEXT_RESULT_IDENTITY_CHANGED')
  return result
 phase='CLAIMED'
 def checkpoint(next_phase):
  nonlocal phase
  need(next_phase in PHASES and PHASES.index(next_phase)>=PHASES.index(phase),
       'INVALID_NATIVE_TEXT_PROGRESS_PHASE')
  if next_phase==phase and next_phase!='CLAIMED':
   return
  receipt={'revision':REVISION,'fingerprint':fp,'phase':next_phase}
  need(store.create_json(prefix+'progress/'+next_phase+'.json',receipt),
       'NATIVE_TEXT_PROGRESS_CLAIM_UNCONFIRMED')
  phase=next_phase
 try:
  # The FIRST checkpoint must be included in failure containment. A lost
  # progress PUT must not escape before writing a sanitized failure receipt.
  checkpoint('CLAIMED')
  with tempfile.TemporaryDirectory(prefix='worldifact-native-text-') as temp:
   target=Path(temp)/'game.glb'
   if infer is infer_shap_e:
    evidence=infer(j,target,progress=checkpoint)
   else:
    evidence=infer(j,target)
    checkpoint('GLB_EXPORTED')
   raw=target.read_bytes()
   need(32<=len(raw)<=MAX_GLB and raw[:4]==b'glTF'
        and int.from_bytes(raw[8:12],'little')==len(raw),'INVALID_NATIVE_TEXT_GLB')
   scene=trimesh.load(target,force='scene')
   triangles=sum(len(g.faces) for g in scene.geometry.values())
   need(triangles>=100 and triangles<=2_000_000,'INVALID_NATIVE_TEXT_GEOMETRY_COUNT')
   saved=store.put_file(prefix+'outputs/game.glb',target,'model/gltf-binary')
   need(saved['sha256']==hashlib.sha256(raw).hexdigest()
        and saved['bytes']==len(raw),'NATIVE_TEXT_PRIVATE_R2_SHA_MISMATCH')
   checkpoint('GLB_UPLOADED')
   result={'revision':REVISION,'jobId':j['jobId'],'scope':j['scope'],
        'fingerprint':fp,'state':'GAME_EXPERIMENTAL_REVIEW_REQUIRED',
        'model':MODEL,'subject':j['subject'],'promptSha256':hashlib.sha256(j['prompt'].encode()).hexdigest(),
        'realTextConditioning':True,'referenceImages':0,
        'geometry':{'triangleCount':triangles,'meshCount':len(scene.geometry)},
        'artifact':saved,'modelEvidence':evidence,'has8kTextures':False,
        'makeReady':False,'printReady':False,'ownerGalleryRegistered':False,
        'providerInvoiceUsd':None}
   need(store.create_json(prefix+'result.json',result),'NATIVE_TEXT_RESULT_CLAIM_CONFLICT')
   saved_receipt=store.read(prefix+'result.json',262144)
   need(saved_receipt is not None and json.loads(saved_receipt)==result,'NATIVE_TEXT_R2_FINAL_READBACK_FAILED')
   checkpoint('RESULT_COMMITTED')
   return result
 except Exception as exc:
  # Never serialize arbitrary exception text, secrets, prompts or stack traces.
  safe_reason=str(exc) if isinstance(exc,Refused) and str(exc) in SAFE_FAILURES else 'NATIVE_TEXT_UNKNOWN_NO_PAID_RETRY'
  failure={'revision':REVISION,'fingerprint':fp,'lastDurablePhase':phase,
           'reason':safe_reason,'automaticRetry':False,'modelCreated':False}
  try:
   store.create_json(prefix+'failure.json',failure)
  except Exception:
   pass
  raise
