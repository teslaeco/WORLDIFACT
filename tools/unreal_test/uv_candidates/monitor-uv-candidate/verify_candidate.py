"""Check actual GLB byte/triangle invariants; no Blender or network required."""
from pathlib import Path
import argparse,json,struct,hashlib,io
import numpy as np
from PIL import Image
DT={5120:'i1',5121:'u1',5122:'<i2',5123:'<u2',5125:'<u4',5126:'<f4'}
WIDTH={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}
class GLB:
 def __init__(self,path):
  self.raw=Path(path).read_bytes();assert struct.unpack_from('<4sII',self.raw)==(b'glTF',2,len(self.raw));off=12
  while off<len(self.raw):
   n,t=struct.unpack_from('<II',self.raw,off);off+=8
   if t==0x4e4f534a:self.doc=json.loads(self.raw[off:off+n])
   if t==0x004e4942:self.bin=self.raw[off:off+n]
   off+=n
 def array(self,ai):
  a=self.doc['accessors'][ai];v=self.doc['bufferViews'][a['bufferView']];d=np.dtype(DT[a['componentType']]);w=WIDTH[a['type']]
  return np.ndarray((a['count'],w),dtype=d,buffer=self.bin,offset=v.get('byteOffset',0)+a.get('byteOffset',0),strides=(v.get('byteStride',w*d.itemsize),d.itemsize)).copy()
 def image(self,i):
  v=self.doc['bufferViews'][self.doc['images'][i]['bufferView']];o=v.get('byteOffset',0);return self.bin[o:o+v['byteLength']]
def sha(b):return hashlib.sha256(b).hexdigest()
def area(a):return (a[:,1,0]-a[:,0,0])*(a[:,2,1]-a[:,0,1])-(a[:,1,1]-a[:,0,1])*(a[:,2,0]-a[:,0,0])
def verify(source,candidate):
 old,new=GLB(source),GLB(candidate);changes=[];triangles=0;bad_before=bad_after=0
 for key in set(old.doc)|set(new.doc):
  if key not in {'meshes','accessors','bufferViews','buffers'}:assert old.doc.get(key)==new.doc.get(key),key
 assert new.bin[:len(old.bin)]==old.bin
 assert len(old.doc['meshes'])==len(new.doc['meshes'])
 for mi,(m,n) in enumerate(zip(old.doc['meshes'],new.doc['meshes'])):
  assert {k:v for k,v in m.items() if k!='primitives'}=={k:v for k,v in n.items() if k!='primitives'}
  assert len(m['primitives'])==len(n['primitives'])
  for pi,(p,q) in enumerate(zip(m['primitives'],n['primitives'])):
   assert {k:v for k,v in p.items() if k not in {'attributes','indices'}}=={k:v for k,v in q.items() if k not in {'attributes','indices'}}
   oi=old.array(p['indices']).reshape(-1,3);ni=new.array(q['indices']).reshape(-1,3);assert oi.shape==ni.shape;triangles+=len(oi)
   assert set(p['attributes'])==set(q['attributes']);oattrs={k:old.array(v)[oi] for k,v in p['attributes'].items()};nattrs={k:new.array(v)[ni] for k,v in q['attributes'].items()}
   for k in oattrs:
    if k!='TEXCOORD_0':assert oattrs[k].tobytes()==nattrs[k].tobytes(),(mi,pi,k)
   if 'TEXCOORD_0' not in oattrs:continue
   ouv,nuv=oattrs['TEXCOORD_0'],nattrs['TEXCOORD_0'];changed=np.flatnonzero(np.any(ouv!=nuv,axis=(1,2)))
   if len(changed):
    p3=oattrs['POSITION'].astype(np.float64);ga=np.linalg.norm(np.cross(p3[:,1]-p3[:,0],p3[:,2]-p3[:,0]),axis=1)
    oldbad=np.flatnonzero((ga>1e-20)&(np.abs(area(ouv.astype(np.float64)))<=1e-14));newbad=np.flatnonzero((ga>1e-20)&(np.abs(area(nuv.astype(np.float64)))<=1e-14))
    assert np.array_equal(changed,oldbad);assert not len(newbad);bad_before+=len(oldbad);bad_after+=len(newbad)
    untouched=np.setdiff1d(np.arange(len(oi)),changed);assert ouv[untouched].tobytes()==nuv[untouched].tobytes()
    changes.append({'mesh':mi,'primitive':pi,'triangles':changed.tolist(),'vertices_before':len(old.array(p['attributes']['POSITION'])),'vertices_after':len(new.array(q['attributes']['POSITION'])),'tangent_present':'TANGENT' in p['attributes']})
 assert len(changes)==1 and changes[0]['mesh']==0 and len(changes[0]['triangles'])==55
 images=[]
 for i in range(len(old.doc['images'])):
  a,b=old.image(i),new.image(i);assert a==b
  im=Image.open(io.BytesIO(a));im.load();images.append({'image':i,'sha256':sha(a),'bytes':len(a),'dimensions':list(im.size),'decoded_pixels_unchanged':True})
 return {'status':'candidate_pending_visual_and_engine_review','passed':True,'source_sha256':sha(old.raw),'candidate_sha256':sha(new.raw),'total_triangles':triangles,'expanded_position_normal_and_other_non_uv_attributes_bit_exact':True,'nodes_materials_textures_samplers_images_metadata_exact':True,'all_unaffected_uvs_bit_exact':True,'original_bin_prefix_exact':True,'image_receipts':images,'changed_primitives':changes,'target_bad_uv_before':bad_before,'target_bad_uv_after':bad_after,'unreal_verified':False}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('candidate',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args();r=verify(a.source,a.candidate);a.output.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps({k:v for k,v in r.items() if k not in ['image_receipts','changed_primitives']}))
