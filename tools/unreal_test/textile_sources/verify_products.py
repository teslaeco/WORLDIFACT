"""Validate the actual saved meshes and ten distinct decoded views per product."""
import json,struct,hashlib,io
from pathlib import Path
import numpy as np
from PIL import Image,ImageStat,ImageDraw
OUT=Path(__file__).resolve().parent
catalog=json.loads((OUT/'gallery-input.json').read_text());results=[]
types={5120:np.dtype('i1'),5121:np.dtype('u1'),5122:np.dtype('<i2'),5123:np.dtype('<u2'),5125:np.dtype('<u4'),5126:np.dtype('<f4')};width={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}
for asset in catalog['assets']:
    data=(OUT/asset['glb']).read_bytes();size,tag=struct.unpack_from('<II',data,12);assert tag==0x4e4f534a;g=json.loads(data[20:20+size]);offset=20+size+8;sha=hashlib.sha256(data).hexdigest();triangles=positions=0;uv_ok=True
    def values(i):
        a=g['accessors'][i];v=g['bufferViews'][a['bufferView']];d=types[a['componentType']];w=width[a['type']];start=offset+v.get('byteOffset',0)+a.get('byteOffset',0);return np.ndarray((a['count'],w),dtype=d,buffer=data,offset=start,strides=(v.get('byteStride',d.itemsize*w),d.itemsize))
    for m in g['meshes']:
        for p in m['primitives']:
            v=values(p['attributes']['POSITION']);assert np.isfinite(v).all();positions+=len(v)
            if 'indices' in p:
                idx=values(p['indices']);assert int(idx.max())<len(v);triangles+=len(idx)//3
            else:triangles+=len(v)//3
            mat=g['materials'][p.get('material',0)]
            if mat.get('normalTexture'):uv_ok &= 'TEXCOORD_0' in p['attributes']
    assert uv_ok
    image_sizes=[]
    for image in g.get('images',[]):
        v=g['bufferViews'][image['bufferView']];raw=data[offset+v.get('byteOffset',0):offset+v.get('byteOffset',0)+v['byteLength']];im=Image.open(io.BytesIO(raw));im.load();image_sizes.append(list(im.size));assert im.size==(1024,1024)
    assert len(asset['views'])==10
    views=[];contact=Image.new('RGB',(1500,650),(238,239,235));draw=ImageDraw.Draw(contact)
    for i,view in enumerate(asset['views']):
        assert view['source_sha256']==sha
        f=OUT/view['image'];im=Image.open(f).convert('RGB');im.load();assert im.size==(900,900);std=ImageStat.Stat(im).stddev;assert max(std)>2
        views.append({'view':view['view'],'png_sha256':hashlib.sha256(f.read_bytes()).hexdigest(),'pixels_sha256':hashlib.sha256(im.tobytes()).hexdigest(),'resolution':list(im.size),'stddev':std});im.thumbnail((295,295));contact.paste(im,((i%5)*300,(i//5)*325));draw.text(((i%5)*300+8,(i//5)*325+300),view['view'],fill=(0,0,0))
    assert len({v['pixels_sha256'] for v in views})==10
    folder=OUT/asset['id'];contact.save(folder/'contact-sheet.jpg',quality=93)
    result={'id':asset['id'],'glb_sha256':sha,'glb_bytes':len(data),'gltf_meshes':len(g['meshes']),'triangles':triangles,'exported_positions':positions,'positions_finite':True,'indices_in_bounds':True,'textured_primitives_have_uvs':uv_ok,'embedded_image_dimensions':image_sizes,'views':views};results.append(result)
(OUT/'validation.json').write_text(json.dumps(results,indent=2));print(json.dumps([{k:v for k,v in r.items() if k!='views'} for r in results],indent=2))
