#!/usr/bin/env python3
"""Create isolated UV-only GLB candidates; never overwrite source or output.

Only confirmed collapsed XZ caps of four extruded text meshes are reprojected.
Existing material images and healthy UV corners are preserved exactly. Duplicate
attribute vertices are used only where a new UV seam requires them. Tiny bevel
slivers retain their source UV and geometry and remain explicitly reported.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import struct
import sys

import numpy as np

if not __debug__:
    raise RuntimeError('Run without -O: invariant assertions must remain enabled.')

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'asset-test-prep'))
from audit_glb_assets import GLB, audit_asset, sha256

ALLOWED = {'lighthouse': {'Plaque inscription'},
           'viewing-binoculars': {'Coin text','Time label','Operator panel'}}


def append_accessor(doc,binary,array,template,index=False):
    while len(binary)%4:binary.append(0)
    values=np.ascontiguousarray(array)
    raw=values.tobytes();vi=len(doc['bufferViews'])
    doc['bufferViews'].append({'buffer':0,'byteOffset':len(binary),'byteLength':len(raw),
                               'target':34963 if index else 34962})
    binary.extend(raw);accessor=copy.deepcopy(template)
    accessor.pop('sparse',None);accessor.pop('byteOffset',None)
    accessor.update(bufferView=vi,count=len(array))
    if 'min'in accessor:accessor['min']=np.min(values,axis=0).tolist()
    if 'max'in accessor:accessor['max']=np.max(values,axis=0).tolist()
    doc['accessors'].append(accessor)
    return len(doc['accessors'])-1


def triangles(g,p):
    return g.array(p['indices'],False)[:,0].reshape(-1,3)


def repair(slug,source,details,out):
    g=GLB(source);assert sha256(g.raw)==details['source_sha256'],'Source changed since diagnostic audit'
    dest=out/(slug+'-uv-candidate.glb')
    assert not dest.exists(),'Never overwrite a prior candidate'
    doc=copy.deepcopy(g.doc);binary=bytearray(g.bin);changes=[];deferred=[]
    for item in details['primitives']:
        if item['mesh_name'] not in ALLOWED[slug]:
            deferred.append({'mesh':item['mesh_name'],'triangles':len(item['triangle_indices']),
                'reason':'Nanometric bevel slivers; preserve geometry and healthy neighboring UV. Not a visible texture-detail blocker.'})
            continue
        mi,pi=item['mesh'],item['primitive'];old=g.doc['meshes'][mi]['primitives'][pi];new=doc['meshes'][mi]['primitives'][pi]
        assert old.get('mode',4)==4 and not old.get('targets'),'Only static triangle primitives supported'
        attrs=old['attributes'];assert 'TEXCOORD_0'in attrs
        assert 'TANGENT'not in attrs,'Existing tangents require a separately reviewed regeneration, not copying'
        pos=g.array(attrs['POSITION']);uv=g.array(attrs['TEXCOORD_0']);ix=triangles(g,old)
        bad=np.asarray(item['triangle_indices'],dtype=np.int64);points=pos[ix[bad]].astype(float)
        cross=np.cross(points[:,1]-points[:,0],points[:,2]-points[:,0])
        assert np.all(np.argmax(np.abs(cross),axis=1)==1),'Unexpected cap orientation; stop for review'
        ids=np.unique(ix[bad]);count=len(pos)
        replacement={int(vertex):count+i for i,vertex in enumerate(ids)}
        # Local text X/Z plane; a 10cm authored microdetail tile. No photographic
        # scale claim. A common projection preserves the orientation across caps.
        tile=.1;origin=pos[:,[0,2]].min(axis=0).astype(float)
        uvnew=((pos[ids][:,[0,2]].astype(float)-origin)/tile).astype('<f4')
        for semantic,ai in attrs.items():
            values=g.array(ai,False);combined=np.concatenate([values,values[ids]],axis=0)
            if semantic=='TEXCOORD_0':
                assert g.doc['accessors'][ai]['componentType']==5126
                combined[count:]=uvnew
            new['attributes'][semantic]=append_accessor(doc,binary,combined,g.doc['accessors'][ai])
        newix=ix.astype('<u4').copy()
        newix[bad]=np.asarray([[replacement[int(v)]for v in face]for face in ix[bad]],dtype='<u4')
        new['indices']=append_accessor(doc,binary,newix.reshape(-1,1),{'componentType':5125,'type':'SCALAR'},True)
        changes.append({'mesh':mi,'mesh_name':item['mesh_name'],'primitive':pi,'triangles':len(bad),
            'added_attribute_vertices':len(ids),'preserved_healthy_uv_triangles':len(ix)-len(bad),
            'uv_projection':{'axes':['local_X','local_Z'],'tile_model_units':tile,'origin':origin.tolist()},
            'triangle_indices':bad.tolist()})
    assert {x['mesh_name']for x in changes}==ALLOWED[slug]
    doc['buffers'][0]['byteLength']=len(binary)
    rawjson=json.dumps(doc,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
    rawjson+=b' '*((-len(rawjson))%4);binary+=b'\0'*((-len(binary))%4)
    packed=struct.pack('<4sII',b'glTF',2,28+len(rawjson)+len(binary))+struct.pack('<II',len(rawjson),0x4e4f534a)+rawjson+struct.pack('<II',len(binary),0x004e4942)+binary
    with dest.open('xb')as handle:handle.write(packed)
    revised=GLB(dest)
    assert revised.doc['materials']==g.doc['materials']
    assert revised.doc['nodes']==g.doc['nodes']
    assert revised.doc['images']==g.doc['images']
    assert revised.doc['textures']==g.doc['textures']
    assert revised.doc.get('samplers')==g.doc.get('samplers')
    image_hashes=[]
    for before,after in zip(g.doc['images'],revised.doc['images']):
        a,_=g.image_bytes(before);b,_=revised.image_bytes(after);assert a==b
        image_hashes.append(sha256(a))
    changed_keys={(c['mesh'],c['primitive']):set(c['triangle_indices'])for c in changes}
    corner_digest=hashlib.sha256();healthy_uv_digest=hashlib.sha256();total_triangles=0
    for mi,mesh in enumerate(g.doc['meshes']):
        for pi,before in enumerate(mesh['primitives']):
            after=revised.doc['meshes'][mi]['primitives'][pi]
            assert before.get('material')==after.get('material') and before.get('mode',4)==after.get('mode',4)
            bi=triangles(g,before);ai=triangles(revised,after);assert bi.shape==ai.shape
            bad=changed_keys.get((mi,pi),set());total_triangles+=len(bi)
            for semantic,accessor in before['attributes'].items():
                bv=g.array(accessor,False)[bi];av=revised.array(after['attributes'][semantic],False)[ai]
                if semantic=='TEXCOORD_0':
                    healthy=np.array([i not in bad for i in range(len(bi))]);assert bv[healthy].tobytes()==av[healthy].tobytes()
                    healthy_uv_digest.update(bv[healthy].tobytes())
                else:
                    assert bv.tobytes()==av.tobytes(),f'Expanded {semantic} changed in {mi}/{pi}'
                    corner_digest.update(semantic.encode());corner_digest.update(bv.tobytes())
            corner_digest.update(str(before.get('material')).encode())
    measured=audit_asset(dest,{'id':slug+'-uv-candidate','glb':dest.name})
    assert measured['status']!='fail',measured['issues']
    remaining=measured['geometry'].get('collapsed_sampled_uv_nonzero_geometry',0)
    assert remaining==sum(x['triangles']for x in deferred),(remaining,deferred)
    assert sha256(source.read_bytes())==details['source_sha256'],'Source changed'
    blend=source.with_suffix('.blend')
    receipt={'status':'candidate_pending_visual_and_engine_review','asset':slug,
        'source_glb_sha256':details['source_sha256'],'candidate_glb_sha256':sha256(packed),
        'candidate_glb_bytes':len(packed),'source_blend_sha256':sha256(blend.read_bytes())if blend.exists()else None,
        'source_blender_modified':False,'publication_modified':False,'geometry_changed':False,
        'triangles':total_triangles,'repaired_uv_triangles':sum(x['triangles']for x in changes),
        'remaining_nanometric_sliver_uv_triangles':remaining,'deferred':deferred,'changes':changes,
        'proof':{'expanded_all_non_uv_attributes_exact':True,'ordered_material_corners_exact':True,
            'healthy_expanded_uv_exact':True,'nodes_materials_textures_samplers_exact':True,
            'image_encoded_bytes_exact':True,'image_sha256':image_hashes,
            'expanded_non_uv_and_material_digest':corner_digest.hexdigest(),
            'healthy_uv_digest':healthy_uv_digest.hexdigest()},
        'target_engine_tested':False,'visual_accepted':False}
    with (out/(slug+'-proof.json')).open('x')as f:json.dump(receipt,f,indent=2)
    with (out/(slug+'-audit.json')).open('x')as f:json.dump(measured,f,indent=2)
    return {k:v for k,v in receipt.items()if k not in ('proof','changes')}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--catalog-root',type=Path,required=True)
    p.add_argument('--details',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    root=a.catalog_root.resolve();out=a.out.resolve()
    if out.is_relative_to(root):raise ValueError('Output may not be inside published source directory')
    out.mkdir(parents=True,exist_ok=True);details=json.loads(a.details.read_text())['assets']
    for slug in ALLOWED:
        source=(root/details[slug]['path']).resolve()
        assert source.is_relative_to(root)
        print(json.dumps(repair(slug,source,details[slug],out)),flush=True)


if __name__=='__main__':main()
