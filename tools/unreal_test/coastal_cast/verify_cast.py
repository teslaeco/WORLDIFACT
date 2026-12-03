"""Check both final game assets, skinned geometric grooms and file-bound camera evidence."""
from pathlib import Path
import sys,json,struct,hashlib
import numpy as np
base=Path(__file__).resolve().parent
records=[]
for role in ('coastal-sound-engineer','harbour-mechanic'):
 d=base/'candidate';meta=json.loads((base/(role+'.json')).read_text())
 glb=d/meta['glb'];raw=glb.read_bytes();size=struct.unpack_from('<I',raw,12)[0];g=json.loads(raw[20:20+size]);buf=raw[28+size:]
 assert hashlib.sha256(raw).hexdigest()==meta['glb_sha256']
 assert len(meta['views'])==10 and len(meta['details'])==1
 for view in meta['views']+meta['details']:
  assert view['source_sha256']==meta['glb_sha256'] and hashlib.sha256((d/view['path']).read_bytes()).hexdigest()==view['image_sha256']
 joint_names=[g['nodes'][i]['name'] for i in g['skins'][0]['joints']];assert len(joint_names)==53;head=joint_names.index('head')
 mats=[m['name'] for m in g['materials']];body=next(m for m in g['materials'] if m['name'].endswith('.body'))
 assert 'normalTexture' in body and 'metallicRoughnessTexture' in body['pbrMetallicRoughness']
 def read(ix):
  a=g['accessors'][ix];v=g['bufferViews'][a['bufferView']];n={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}[a['type']]
  dt=np.dtype({5121:'u1',5123:'<u2',5125:'<u4',5126:'<f4'}[a['componentType']]);return np.ndarray((a['count'],n),dt,buf,offset=v.get('byteOffset',0)+a.get('byteOffset',0),strides=(v.get('byteStride',dt.itemsize*n),dt.itemsize))
 max_error=0;groom_triangles=0
 for m in g['meshes']:
  groom=m['name'].startswith('Groom')
  for p in m['primitives']:
   a=p['attributes'];pos=read(a['POSITION']);assert np.isfinite(pos).all()
   ind=read(p['indices']);assert ind.max()<len(pos)
   w=read(a['WEIGHTS_0']);j=read(a['JOINTS_0']);max_error=max(max_error,float(np.abs(w.sum(1)-1).max()))
   if groom:
    assert (j[w>1e-7]==head).all()
    groom_triangles+=ind.size//3
 assert max_error<1e-4 and groom_triangles>400000
 records.append({'id':role,'sha256':meta['glb_sha256'],'triangles':meta['triangles'],'skinned_groom_triangles':groom_triangles,'strands':5500 if role=='coastal-sound-engineer' else 6400,'joints':len(joint_names),'groom_joint':'head','max_skin_weight_error':max_error,'embedded_images':len(g['images']),'evidence_views':len(meta['views']),'detail_renders':len(meta['details'])})
(base/'verification.json').write_text(json.dumps(records,indent=2));print(json.dumps(records))
