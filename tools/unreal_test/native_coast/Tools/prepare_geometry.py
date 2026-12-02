"""Stage complete authored glTF triangle surfaces for an Unreal procedural-mesh runtime.
Input positions are baked with glTF node transforms; buffer normals retain inverse-transpose transforms.
Unreal units are centimeters. No decimation, mesh remeshing or reduced-detail export is performed.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path
import numpy as np
from PIL import Image

DTYPES={5121:'<u1',5123:'<u2',5125:'<u4',5126:'<f4'}
WIDTHS={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}
def matrix(n):
    if 'matrix' in n:return np.array(n['matrix']).reshape(4,4).T
    x,y,z,w=n.get('rotation',[0,0,0,1])
    r=np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],[2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],[2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]])
    m=np.eye(4);m[:3,:3]=r@np.diag(n.get('scale',[1,1,1]));m[:3,3]=n.get('translation',[0,0,0]);return m

def stage_glb(src,dst,label):
    raw=src.read_bytes();jl=struct.unpack_from('<I',raw,12)[0];g=json.loads(raw[20:20+jl]);bb=raw[28+jl:]
    def acc(i):
        a=g['accessors'][i];v=g['bufferViews'][a['bufferView']];dt=np.dtype(DTYPES[a['componentType']]);w=WIDTHS[a['type']]
        return np.ndarray((a['count'],w),dt,bb,v.get('byteOffset',0)+a.get('byteOffset',0),strides=(v.get('byteStride',w*dt.itemsize),dt.itemsize))
    mdata=[]
    for m in g['materials']:
        p=m.get('pbrMetallicRoughness',{})
        mdata.append({'name':m['name'],'rgba':p.get('baseColorFactor',[1,1,1,1]),'metal':p.get('metallicFactor',1),'rough':p.get('roughnessFactor',1),'glow':m.get('emissiveFactor',[0,0,0])})
    def string(b,s):
        data=s.encode();b.extend(struct.pack('<I',len(data)));b.extend(data)
    out=bytearray(b'WFC2');out.extend(struct.pack('<I',len(mdata)))
    for m in mdata:
        string(out,m['name']);out.extend(struct.pack('<9f',*m['rgba'],m['metal'],m['rough'],*m['glow']))
    # Engine transforms x/z/y so that the web and native coordinates use the same map and track positions.
    sw=np.array([[1,0,0],[0,0,1],[0,1,0]])
    chunks=[]
    def visit(i,parent):
        node=g['nodes'][i];mt=parent@matrix(node); name=node.get('name','Part')
        if 'mesh'in node:
            for p in g['meshes'][node['mesh']]['primitives']:
                assert p.get('mode',4)==4 and 'indices'in p
                a=p['attributes'];pos=acc(a['POSITION']).astype(float);norm=acc(a['NORMAL']).astype(float)
                world=(pos@mt[:3,:3].T+mt[:3,3])@sw.T*100
                n=norm@np.linalg.inv(mt[:3,:3])@sw.T;n/=np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1e-8)
                uv=acc(a['TEXCOORD_0']) if 'TEXCOORD_0'in a else world[:,:2]/100
                pivot=sw@mt[:3,3]*100
                # Unreal's front side is clockwise; reflection of a CCW glTF face already provides that winding.
                idx=acc(p['indices']).reshape(-1,3).copy()
                if np.linalg.det(mt[:3,:3])<0:idx=idx[:,::-1]
                chunks.append((name,p.get('material',0),pivot,np.concatenate((world-pivot,n,uv),axis=1).astype('<f4'),idx.astype('<u4')))
        for j in node.get('children',[]):visit(j,mt)
    for i in g['scenes'][g.get('scene',0)]['nodes']:visit(i,np.eye(4))
    out.extend(struct.pack('<I',len(chunks)))
    for name,mi,org,vert,idx in chunks:
        string(out,name);out.extend(struct.pack('<I3fII',mi,*org,len(vert),idx.size));out.extend(vert.tobytes());out.extend(idx.tobytes())
    dst.mkdir(exist_ok=True,parents=True)
    path=dst/(label+'.wfc');path.write_bytes(out)
    return {'id':label,'source_sha256':hashlib.sha256(raw).hexdigest(),'packed_sha256':hashlib.sha256(out).hexdigest(),'triangles':sum(len(c[4]) for c in chunks),'sections':len(chunks)}
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('source',type=Path,help='WORLDIFACT asset workspace');parser.add_argument('target',type=Path);opt=parser.parse_args()
    assets={'Coast':'coast-game-work/coastal-site.glb','Coupe':'transport-assets/stage/models/estuary-gt/estuary-gt.glb','Shuttle':'transport-assets/stage/models/solar-coast-train/solar-coast-train.glb'}
    rec=[stage_glb(opt.source/path,opt.target,name) for name,path in assets.items()]
    (opt.target/'geometry.json').write_text(json.dumps(rec,indent=2))
    print(rec)
