"""Reusable, source-neutral WORLDIFACT GLB -> separate geometry GLB + unchanged PBR.

No GPU, payment, model fitting, or claimed image quality. The input must be a
real glTF 2.0 with embedded PNG/JPEG. Refuse unknown compression/extensions
rather than silently flatten a commercial customer's geometry.
"""
from __future__ import annotations
import argparse,copy,hashlib,json,struct,tempfile,shutil
from pathlib import Path

MAX_INPUT=1024**3
MAX_MAP=256*1024**2
class InvalidAsset(ValueError):pass
def require(ok,code):
    if not ok:raise InvalidAsset(code)
def sha(value):return hashlib.sha256(value).hexdigest()

def dimensions(raw,mime):
    if mime=='image/png':
        require(raw[:8]==b'\x89PNG\r\n\x1a\n' and len(raw)>24 and raw[12:16]==b'IHDR','BAD_PNG')
        w,h=struct.unpack_from('>II',raw,16)
    elif mime=='image/jpeg':
        require(raw[:2]==b'\xff\xd8','BAD_JPEG')
        at=2;wh=None
        while at+4<=len(raw):
            if raw[at]!=255:at+=1;continue
            while at<len(raw) and raw[at]==255:at+=1
            if at>=len(raw):break
            marker=raw[at];at+=1
            if marker in (0xd8,0xd9,0x01) or 0xd0<=marker<=0xd7:continue
            require(at+2<=len(raw),'BAD_JPEG_MARKER')
            length=int.from_bytes(raw[at:at+2],'big')
            require(length>=2 and at+length<=len(raw),'BAD_JPEG_LENGTH')
            if marker in (0xc0,0xc1,0xc2,0xc3,0xc5,0xc6,0xc7,0xc9,0xca,0xcb,0xcd,0xce,0xcf):
                require(length>=7,'BAD_JPEG_SOF')
                h,w=struct.unpack_from('>HH',raw,at+3);wh=(w,h);break
            at+=length
        require(wh is not None,'JPEG_SIZE_MISSING')
        w,h=wh
    else:raise InvalidAsset('UNSUPPORTED_EMBEDDED_IMAGE')
    require(1<=w<=16384 and 1<=h<=16384,'BAD_IMAGE_DIMENSIONS')
    return (w,h)

def read_glb(path):
    require(path.is_file() and not path.is_symlink() and 20<path.stat().st_size<=MAX_INPUT,'SOURCE_NOT_VERIFIED')
    blob=path.read_bytes()
    magic,version,length=struct.unpack_from('<4sII',blob)
    require(magic==b'glTF' and version==2 and length==len(blob),'BAD_GLB_HEADER')
    chunks={};at=12
    while at<len(blob):
        require(at+8<=len(blob),'TRUNCATED_CHUNK')
        length,kind=struct.unpack_from('<I4s',blob,at);at+=8
        require(length%4==0 and at+length<=len(blob) and kind not in chunks,'BAD_GLB_CHUNK')
        chunks[kind]=blob[at:at+length];at+=length
    require(set(chunks)=={b'JSON',b'BIN\x00'},'GLB_REQUIRES_JSON_BIN')
    doc=json.loads(chunks[b'JSON'].decode('utf8'))
    require(doc.get('asset',{}).get('version')=='2.0' and len(doc.get('buffers',[]))==1
            and 'uri' not in doc['buffers'][0],'UNSUPPORTED_GLTF_BUFFER')
    require(not doc.get('extensionsUsed') and not doc.get('extensionsRequired'),'UNREVIEWED_GLTF_EXTENSION')
    return doc,chunks[b'BIN\x00']

def make_glb(doc,buffer):
    raw=json.dumps(doc,separators=(',',':'),ensure_ascii=False).encode('utf8')
    raw+=b' '*(-len(raw)%4)
    buf=buffer+b'\0'*(-len(buffer)%4)
    size=12+8+len(raw)+8+len(buf)
    require(size<=MAX_INPUT,'OUTPUT_TOO_LARGE')
    return struct.pack('<4sII',b'glTF',2,size)+struct.pack('<I4s',len(raw),b'JSON')+raw+struct.pack('<I4s',len(buf),b'BIN\x00')+buf

def detach(source:Path,dest:Path,require_8k=False):
    require(not dest.exists(),'OUTPUT_EXISTS_NEVER_OVERWRITE')
    require(not dest.parent.is_symlink(),'UNSAFE_OUTPUT_PARENT')
    doc,buf=read_glb(source)
    views=doc.get('bufferViews',[])
    require(doc.get('images'),'NO_EMBEDDED_PBR_IMAGES')
    images={}; image_views=set()
    for idx,item in enumerate(doc['images']):
        view_id=item.get('bufferView')
        require(type(view_id) is int and 0<=view_id<len(views) and 'uri' not in item,'EXTERNAL_OR_INVALID_IMAGE')
        v=views[view_id]; start=v.get('byteOffset',0);length=v.get('byteLength')
        require(v.get('buffer',0)==0 and type(start) is int and type(length) is int and
                start>=0 and 0<length<=MAX_MAP and length<=len(buf)-start,'IMAGE_RANGE_INVALID')
        raw=buf[start:start+length]
        width,height=dimensions(raw,item.get('mimeType'))
        fingerprint=sha(raw);ext='png' if item['mimeType']=='image/png' else 'jpg'
        images[idx]={'raw':raw,'sha256':fingerprint,'bytes':len(raw),'width':width,'height':height,
                     'path':f'textures/{fingerprint}.{ext}'}
        image_views.add(view_id)
    if require_8k:
        require(any(min(v['width'],v['height'])>=8192 for v in images.values()),'REAL_8192_MAP_REQUIRED')
    active=set()
    for a in doc.get('accessors',[]):
        for index in (a.get('bufferView'),a.get('sparse',{}).get('indices',{}).get('bufferView'),
                      a.get('sparse',{}).get('values',{}).get('bufferView')):
            if index is not None:
                require(type(index) is int and 0<=index<len(views),'ACCESSOR_VIEW_INVALID');active.add(index)
    require(not(active&image_views),'IMAGE_GEOMETRY_VIEW_SHARED')
    require(set(range(len(views)))<=active|image_views,'UNACCOUNTED_BUFFER_VIEW')
    new_views=[];mapping={};geo_bin=bytearray()
    for idx,v in enumerate(views):
        if idx in image_views:continue
        start=v.get('byteOffset',0);length=v.get('byteLength')
        require(v.get('buffer',0)==0 and type(start) is int and type(length) is int and
                start>=0 and 0<length<=len(buf)-start,'GEOMETRY_VIEW_INVALID')
        geo_bin.extend(b'\0'*(-len(geo_bin)%4))
        new=copy.deepcopy(v);new['byteOffset']=len(geo_bin)
        mapping[idx]=len(new_views);new_views.append(new);geo_bin.extend(buf[start:start+length])
    geo_bin.extend(b'\0'*(-len(geo_bin)%4))
    geometry=copy.deepcopy(doc)
    geometry['bufferViews']=new_views;geometry['buffers'][0]['byteLength']=len(geo_bin)
    for a in geometry.get('accessors',[]):
        if 'bufferView' in a:a['bufferView']=mapping[a['bufferView']]
        sparse=a.get('sparse')
        if sparse:
            sparse['indices']['bufferView']=mapping[sparse['indices']['bufferView']]
            sparse['values']['bufferView']=mapping[sparse['values']['bufferView']]
    textured=copy.deepcopy(geometry)
    textured['buffers'][0]['uri']='geometry.bin'
    textured['images']=[]
    for idx,img in enumerate(doc['images']):
        it=copy.deepcopy(img)
        it.pop('bufferView',None);it.pop('mimeType',None);it['uri']=images[idx]['path']
        textured['images'].append(it)
    roles=[]
    for idx,mat in enumerate(doc.get('materials',[])):
        require(not mat.get('extensions'),'MATERIAL_EXTENSION_NEEDS_EXPLICIT_SUPPORT')
        rel={}
        pbr=mat.get('pbrMetallicRoughness',{})
        for label,slot in (('baseColor',pbr.get('baseColorTexture')),
                           ('metallicRoughness',pbr.get('metallicRoughnessTexture')),
                           ('normal',mat.get('normalTexture')),
                           ('ao',mat.get('occlusionTexture')),
                           ('emissive',mat.get('emissiveTexture'))):
            if slot is None:continue
            ti=slot.get('index');tx=doc.get('textures',[])
            require(type(ti) is int and 0<=ti<len(tx),'TEXTURE_INDEX_INVALID')
            ii=tx[ti].get('source');require(ii in images,'TEXTURE_SOURCE_INVALID')
            rel[label]=images[ii]['path']
        roles.append({'name':mat.get('name',f'material-{idx}'),'maps':rel})
    for mat in geometry.get('materials',[]):
        pbr=mat.get('pbrMetallicRoughness',{})
        for k in ('baseColorTexture','metallicRoughnessTexture'):pbr.pop(k,None)
        for k in ('normalTexture','occlusionTexture','emissiveTexture'):mat.pop(k,None)
    for key in ('images','textures','samplers'):geometry.pop(key,None)
    counts=0
    for mesh in doc.get('meshes',[]):
        for p in mesh.get('primitives',[]):
            require(p.get('mode',4)==4,'TRIANGLES_ONLY')
            i=p.get('indices');access=doc.get('accessors',[])
            require(type(i) is int and 0<=i<len(access),'MESH_MUST_BE_INDEXED')
            n=access[i].get('count')
            require(type(n) is int and n>=3 and n%3==0,'INVALID_FACE_COUNT')
            counts+=n//3
    gbytes=make_glb(geometry,bytes(geo_bin))
    output={'revision':'general3d-detached-v1','state':'DERIVED_FROM_EXISTING_MODEL_REVIEW_REQUIRED',
            'input':{'name':source.name,'sha256':sha(source.read_bytes()),'bytes':source.stat().st_size},
            'geometry':{'file':'model.geometry.glb','sha256':sha(gbytes),'bytes':len(gbytes),
                        'meshes':len(doc.get('meshes',[])),'triangles':counts},
            'materials':roles,'images':[{key:v for key,v in item.items() if key!='raw'} for item in images.values()],
            'textureCount':len(images),'actual8192Maps':sum(min(x['width'],x['height'])>=8192 for x in images.values()),
            'newNeuralInference':False,'approvedByOwner':False}
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.general3d-',dir=dest.parent) as tmp:
        root=Path(tmp);(root/'textures').mkdir()
        (root/'model.geometry.glb').write_bytes(gbytes)
        (root/'geometry.bin').write_bytes(geo_bin)
        for v in images.values():
            target=root/v['path']
            if not target.exists():target.write_bytes(v['raw'])
        gj=json.dumps(textured,separators=(',',':'),ensure_ascii=False)
        (root/'model.textured.gltf').write_text(gj,encoding='utf8')
        output['external']={'gltf':'model.textured.gltf','gltfSha256':sha(gj.encode()),
                            'binary':'geometry.bin','binarySha256':sha(geo_bin)}
        (root/'manifest.json').write_text(json.dumps(output,indent=2,ensure_ascii=False)+'\n')
        require(sha((root/'model.geometry.glb').read_bytes())==output['geometry']['sha256'],
                'GEOMETRY_DURABILITY_MISMATCH')
        for v in images.values():
            require(sha((root/v['path']).read_bytes())==v['sha256'],'TEXTURE_DURABILITY_MISMATCH')
        require(not dest.exists(),'RACE_DESTINATION_EXISTS')
        shutil.move(tmp,dest)
    return output

if __name__=='__main__':
    arg=argparse.ArgumentParser()
    arg.add_argument('glb',type=Path)
    arg.add_argument('destination',type=Path)
    arg.add_argument('--require-8k',action='store_true')
    a=arg.parse_args()
    try:
        r=detach(a.glb,a.destination,a.require_8k)
        print(json.dumps({'geometry':r['geometry'],'imageCount':r['textureCount'],
                          'authentic8192Maps':r['actual8192Maps'],'state':r['state']}))
    except InvalidAsset as error:
        arg.exit(2,'GENERAL_3D_ASSET_REFUSED: '+str(error)+'\n')
