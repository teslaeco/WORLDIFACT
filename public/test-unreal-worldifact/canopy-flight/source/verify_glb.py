from pathlib import Path
import json,struct,hashlib
import numpy as np
B=Path(__file__).resolve().parents[1];f=B/'models'/'ram-air-canopy'/'ram-air-canopy.glb'
data=f.read_bytes();jn=int.from_bytes(data[12:16],'little');j=json.loads(data[20:20+jn]);buf=data[28+jn:]
def read(ix):
 a=j['accessors'][ix];s=j['bufferViews'][a['bufferView']];dim={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}[a['type']]
 dt=np.dtype({5123:'<u2',5125:'<u4',5126:'<f4',5121:'u1'}[a['componentType']])
 return np.ndarray((a['count'],dim),dtype=dt,buffer=buf,offset=s.get('byteOffset',0)+a.get('byteOffset',0),strides=(s.get('byteStride',dt.itemsize*dim),dt.itemsize))
summary=[];low=[];high=[]
for m in j['meshes']:
 row={'mesh':m['name'],'triangles':0,'degenerate_geometry':0,'tangent_primitives':0}
 for p in m['primitives']:
  assert p.get('mode',4)==4
  a=p['attributes'];ix=read(p['indices']).reshape(-1,3);v=read(a['POSITION']);uv=read(a['TEXCOORD_0']);norm=read(a['NORMAL'])
  assert np.isfinite(v).all() and np.isfinite(uv).all() and np.isfinite(norm).all() and ix.max()<len(v)
  tri=v[ix].astype('float64');area=np.linalg.norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]),axis=1)
  row['triangles']+=len(ix);row['degenerate_geometry']+=int((area<1e-13).sum())
  if 'TANGENT' in a:row['tangent_primitives']+=1
  low.append(v.min(0));high.append(v.max(0))
 summary.append(row)
doc={'glb_sha256':hashlib.sha256(data).hexdigest(),'byte_length':len(data),'triangle_count':sum(i['triangles'] for i in summary),'mesh_count':len(summary),'material_count':len(j['materials']),'embedded_images':len(j['images']),'bounds_gltf_metres':[np.min(low,axis=0).tolist(),np.max(high,axis=0).tolist()],'meshes':summary}
assert sum(m['degenerate_geometry'] for m in summary)==0
assert all('bufferView' in im for im in j['images']);assert doc['triangle_count']>140000 and doc['mesh_count']==8
(B/'evidence'/'geometry.json').write_text(json.dumps(doc,indent=2));print(json.dumps(doc))
