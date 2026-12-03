"""Strict expanded-corner proof. Changes are permitted only in UV seam data."""
import json,struct,hashlib,io
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parent
TYPES={5120:np.dtype('i1'),5121:np.dtype('u1'),5122:np.dtype('<i2'),5123:np.dtype('<u2'),5125:np.dtype('<u4'),5126:np.dtype('<f4')}
WIDTH={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}
def sha(b):return hashlib.sha256(b).hexdigest()
class GLB:
 def __init__(self,path):
  self.raw=Path(path).read_bytes();assert struct.unpack_from('<4sII',self.raw)==(b'glTF',2,len(self.raw));n,tag=struct.unpack_from('<II',self.raw,12);assert tag==0x4e4f534a;self.doc=json.loads(self.raw[20:20+n]);size,tag=struct.unpack_from('<II',self.raw,20+n);assert tag==0x004e4942;self.bin=memoryview(self.raw)[28+n:28+n+size]
 def array(self,index):
  a=self.doc['accessors'][index];assert 'sparse' not in a;v=self.doc['bufferViews'][a['bufferView']];d=TYPES[a['componentType']];w=WIDTH[a['type']];return np.ndarray((a['count'],w),dtype=d,buffer=self.bin,offset=v.get('byteOffset',0)+a.get('byteOffset',0),strides=(v.get('byteStride',d.itemsize*w),d.itemsize))
 def image_bytes(self,index):
  i=self.doc['images'][index];v=self.doc['bufferViews'][i['bufferView']];o=v.get('byteOffset',0);return bytes(self.bin[o:o+v['byteLength']])
 def texture(self,index):
  t=self.doc['textures'][index];return {'image_sha256':sha(self.image_bytes(t['source'])),'sampler':self.doc.get('samplers',[])[t['sampler']] if 'sampler' in t else None}
 def canonical(self,value,key=''):
  if isinstance(value,dict):
   out={k:self.canonical(v,k) for k,v in value.items()}
   if key.endswith('Texture') and 'index' in out:out['index']=self.texture(value['index'])
   return out
  if isinstance(value,list):return [self.canonical(x) for x in value]
  return value
 def materials(self):return {m['name']:self.canonical(m) for m in self.doc['materials']}
 def nodes(self):
  out={}
  for n in self.doc['nodes']:
   x=dict(n)
   if 'mesh' in x:x['mesh']=self.doc['meshes'][x['mesh']]['name']
   if 'children' in x:x['children']=[self.doc['nodes'][i]['name'] for i in x['children']]
   out[n['name']]=x
  return out
source=GLB(ROOT.parent/'textile-products/linen-curtain/linen-curtain.glb');candidate=GLB(ROOT/'linen-curtain-uv-candidate.glb');errors=[];reports=[]
def check(condition,message):
 if not condition:errors.append(message)
check(source.materials()==candidate.materials(),'Material definitions/bindings changed')
check(source.nodes()==candidate.nodes(),'Node transforms or model hierarchy changed')
source_images={sha(source.image_bytes(i)):list(Image.open(io.BytesIO(source.image_bytes(i))).size) for i in range(len(source.doc['images']))};candidate_images={sha(candidate.image_bytes(i)):list(Image.open(io.BytesIO(candidate.image_bytes(i))).size) for i in range(len(candidate.doc['images']))};check(source_images==candidate_images,'Embedded image bytes or dimensions changed')
old_mesh={m['name']:m for m in source.doc['meshes']};new_mesh={m['name']:m for m in candidate.doc['meshes']};check(set(old_mesh)==set(new_mesh),'Mesh set changed');old_count=new_count=tri_total=bad_before=bad_after=changed_uv_total=0;tangents_before=tangents_after=0
for name,om in old_mesh.items():
 if name not in new_mesh:continue
 nm=new_mesh[name];check(len(om['primitives'])==len(nm['primitives']),name+': primitive count changed')
 for pi,(op,np_) in enumerate(zip(om['primitives'],nm['primitives'])):
  oi=source.array(op['indices']).reshape(-1);ni=candidate.array(np_['indices']).reshape(-1);check(len(oi)==len(ni),name+': triangle count changed');check(op.get('mode',4)==np_.get('mode',4)==4,name+': primitive mode changed');tri_total+=len(oi)//3
  old_count+=len(source.array(op['attributes']['POSITION']));new_count+=len(candidate.array(np_['attributes']['POSITION']));tangents_before+='TANGENT' in op['attributes'];tangents_after+='TANGENT' in np_['attributes']
  oldmat=source.doc['materials'][op['material']]['name'];newmat=candidate.doc['materials'][np_['material']]['name'];check(oldmat==newmat,name+': triangle material assignment changed')
  hashes={}
  for attr in ['POSITION','NORMAL']:
   oa=source.array(op['attributes'][attr])[oi];na=candidate.array(np_['attributes'][attr])[ni];same=np.array_equal(oa,na);check(same,name+': ordered expanded '+attr+' differs');hashes[attr]={'identical':same,'source':sha(oa.tobytes()),'candidate':sha(na.tobytes()),'max_abs_difference':float(np.max(np.abs(oa.astype(np.float64)-na.astype(np.float64)))) if oa.shape==na.shape else None}
  pos=source.array(op['attributes']['POSITION'])[oi].reshape(-1,3,3).astype(np.float64);ga=np.linalg.norm(np.cross(pos[:,1]-pos[:,0],pos[:,2]-pos[:,0]),axis=1)
  if 'TEXCOORD_0' in op['attributes']:
   ou=source.array(op['attributes']['TEXCOORD_0'])[oi].reshape(-1,3,2);nu=candidate.array(np_['attributes']['TEXCOORD_0'])[ni].reshape(-1,3,2)
   def area(a):
    a=a.astype(np.float64);return np.abs((a[:,1,0]-a[:,0,0])*(a[:,2,1]-a[:,0,1])-(a[:,1,1]-a[:,0,1])*(a[:,2,0]-a[:,0,0]))
   ob=(area(ou)<=1e-14)&(ga>1e-20);nb=(area(nu)<=1e-14)&(ga>1e-20);changed=np.any(ou!=nu,axis=(1,2));bad_before+=int(ob.sum());bad_after+=int(nb.sum());changed_uv_total+=int(changed.sum());check(not np.any(changed&~ob),name+': healthy-face UV changed');check(not nb.any(),name+': collapsed UV remains');uv={'collapsed_before':int(ob.sum()),'collapsed_after':int(nb.sum()),'changed_triangles':int(changed.sum()),'healthy_face_uv_identical':not bool(np.any(changed&~ob))}
  else:uv=None
  reports.append({'mesh':name,'primitive':pi,'triangles':len(oi)//3,'material':oldmat,'expanded_attributes':hashes,'uv':uv})
check(tangents_before==tangents_after==0,'Unexpected TANGENT channel')
proof={'status':'candidate_pending_visual_and_engine_review','passed':not errors,'errors':errors,'source_sha256':sha(source.raw),'candidate_sha256':sha(candidate.raw),'source_vertices':old_count,'candidate_vertices':new_count,'attribute_seam_split_growth':new_count-old_count,'triangles':tri_total,'collapsed_uv_before':bad_before,'collapsed_uv_after':bad_after,'changed_uv_triangles':changed_uv_total,'ordered_expanded_position_normal_material_identical':not any('expanded' in e or 'material' in e.lower() for e in errors),'transforms_identical':source.nodes()==candidate.nodes(),'embedded_texture_bytes_dimensions_identical':source_images==candidate_images,'source_images':source_images,'tangent_note':'Neither source nor candidate contains TANGENT. Target importer must generate the tangent basis from repaired UV; no engine test is claimed.','primitives':reports}
(ROOT/'glb-proof.json').write_text(json.dumps(proof,indent=2));print(json.dumps({k:v for k,v in proof.items() if k!='primitives'},indent=2));raise SystemExit(0 if not errors else 2)
