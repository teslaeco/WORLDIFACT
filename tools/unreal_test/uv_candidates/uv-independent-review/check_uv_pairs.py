#!/usr/bin/env python3
"""Read-only UV comparison with an independent, strict GLB accessor decoder.

No renderer, source mutation, model reduction, network, or image rewriting.
Usage: python check_uv_pairs.py --workspace /path --output /new/report.json
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import numpy as np
from PIL import Image

def sha(data):
    return hashlib.sha256(data).hexdigest()

class BinaryModel:
    def __init__(self, path):
        self.path = path
        self.raw = path.read_bytes()
        magic, version, length = struct.unpack_from('<4sII', self.raw)
        assert (magic, version, length) == (b'glTF', 2, len(self.raw))
        offset = 12
        chunks = {}
        while offset < length:
            size, kind = struct.unpack_from('<II', self.raw, offset)
            assert offset + 8 + size <= length and kind not in chunks
            chunks[kind] = self.raw[offset+8:offset+8+size]
            offset += size + 8
        assert offset == length
        self.doc = json.loads(chunks[0x4e4f534a])
        self.bin = chunks[0x004e4942]

    def accessor(self, index):
        a = self.doc['accessors'][index]
        assert 'sparse' not in a
        view = self.doc['bufferViews'][a['bufferView']]
        assert view['buffer'] == 0
        dtype = np.dtype({5120:'i1',5121:'u1',5122:'<i2',5123:'<u2',5125:'<u4',5126:'<f4'}[a['componentType']])
        width = {'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}[a['type']]
        offset = view.get('byteOffset', 0) + a.get('byteOffset', 0)
        stride = view.get('byteStride', width*dtype.itemsize)
        end = offset + (a['count']-1)*stride + width*dtype.itemsize
        assert end <= view.get('byteOffset', 0) + view['byteLength'] <= len(self.bin)
        return np.ndarray((a['count'], width), dtype=dtype, buffer=self.bin,
                          offset=offset, strides=(stride, dtype.itemsize)).copy()

    def image(self, entry):
        assert 'bufferView' in entry and 'uri' not in entry
        view = self.doc['bufferViews'][entry['bufferView']]
        start = view.get('byteOffset', 0)
        return self.bin[start:start+view['byteLength']]

def sampled_uv_channels(material):
    result = set()
    def visit(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key.endswith('Texture') and isinstance(child, dict) and 'index' in child:
                    transform = child.get('extensions', {}).get('KHR_texture_transform', {})
                    assert not transform, 'Texture transform needs separately derived UV area.'
                    result.add(child.get('texCoord', 0))
                visit(child)
        elif isinstance(value, list):
            for child in value: visit(child)
    visit(material)
    return result

def compare(source, candidate, expected_before, expected_after, expected_changed):
    a, b = BinaryModel(source), BinaryModel(candidate)
    for key in ('nodes','scenes','scene','skins','animations','materials','textures','samplers','extensionsUsed','extensionsRequired'):
        assert a.doc.get(key) == b.doc.get(key), key
    assert len(a.doc.get('images', [])) == len(b.doc.get('images', []))
    images = []
    for ia, ib in zip(a.doc.get('images', []), b.doc.get('images', [])):
        ba, bb = a.image(ia), b.image(ib)
        assert ba == bb
        images.append({'sha256':sha(ba),'bytes':len(ba)})
    assert len(a.doc['meshes']) == len(b.doc['meshes'])
    totals = {'triangles':0,'primitives':0,'collapsed_sampled_before':0,
              'collapsed_sampled_after':0,'changed_uv_triangles':0,'tangent_primitives':0}
    changed = []
    digest = hashlib.sha256()
    for mi, (ma, mb) in enumerate(zip(a.doc['meshes'], b.doc['meshes'])):
        assert len(ma['primitives']) == len(mb['primitives'])
        for pi, (pa, pb) in enumerate(zip(ma['primitives'], mb['primitives'])):
            assert pa.get('mode',4) == pb.get('mode',4) == 4
            assert pa.get('material') == pb.get('material')
            assert pa.get('targets') == pb.get('targets') == None
            assert set(pa['attributes']) == set(pb['attributes'])
            ix, iy = a.accessor(pa['indices']).reshape(-1,3), b.accessor(pb['indices']).reshape(-1,3)
            assert ix.shape == iy.shape
            totals['triangles'] += len(ix); totals['primitives'] += 1
            positions = a.accessor(pa['attributes']['POSITION'])[ix].astype(np.float64)
            nonzero = np.linalg.norm(np.cross(positions[:,1]-positions[:,0], positions[:,2]-positions[:,0]),axis=1) > 1e-20
            sampled = sampled_uv_channels(a.doc['materials'][pa['material']]) if 'material' in pa else set()
            for semantic in pa['attributes']:
                ia, ib = pa['attributes'][semantic], pb['attributes'][semantic]
                for field in ('componentType','type','normalized'):
                    assert a.doc['accessors'][ia].get(field) == b.doc['accessors'][ib].get(field)
                va, vb = a.accessor(ia)[ix], b.accessor(ib)[iy]
                assert va.shape == vb.shape and np.isfinite(va).all() and np.isfinite(vb).all()
                if not semantic.startswith('TEXCOORD_'):
                    assert va.tobytes() == vb.tobytes(), (mi,pi,semantic)
                    digest.update(semantic.encode()); digest.update(va.tobytes())
                    if semantic == 'TANGENT': totals['tangent_primitives'] += 1
                    continue
                def collapsed(values):
                    v = values.astype(np.float64)
                    e, f = v[:,1]-v[:,0], v[:,2]-v[:,0]
                    return (np.abs(e[:,0]*f[:,1]-e[:,1]*f[:,0]) <= 1e-14) & nonzero
                ca, cb = collapsed(va), collapsed(vb)
                difference = np.any(va != vb, axis=(1,2))
                assert not np.any(difference & ~ca), (mi,pi,'healthy UV changed')
                assert va[~ca].tobytes() == vb[~ca].tobytes()
                assert not np.any(difference & cb), (mi,pi,'modified UV still collapsed')
                if int(semantic.split('_')[1]) in sampled:
                    totals['collapsed_sampled_before'] += int(ca.sum())
                    totals['collapsed_sampled_after'] += int(cb.sum())
                if difference.any():
                    totals['changed_uv_triangles'] += int(difference.sum())
                    changed.append({'mesh':mi,'name':ma.get('name'),'primitive':pi,
                                    'semantic':semantic,'count':int(difference.sum())})
    assert totals['collapsed_sampled_before'] == expected_before, totals
    assert totals['collapsed_sampled_after'] == expected_after, totals
    assert totals['changed_uv_triangles'] == expected_changed, totals
    return {'source_sha256':sha(a.raw),'candidate_sha256':sha(b.raw), **totals,
            'expanded_non_uv_attributes_materials_nodes_and_textures_exact':True,
            'healthy_uv_bit_exact':True,'changed_uv_only_previously_collapsed':True,
            'expanded_non_uv_digest':digest.hexdigest(),'images':images,'changed_primitives':changed}

def coastal_renders(root, models):
    receipt = json.loads((root/'render-receipts.json').read_text())
    pairs = {}
    for r in receipt['renders']:
        path = root/r['image']; raw = path.read_bytes()
        assert sha(raw) == r['image_sha256'] and len(raw) == r['image_bytes']
        expected = models[r['asset']]['source_sha256' if r['variant']=='before' else 'candidate_sha256']
        assert r['source_glb_sha256'] == expected
        with Image.open(path) as image:
            image.load(); pixels = np.asarray(image.convert('RGB')).astype(np.int16)
        assert list(reversed(pixels.shape[:2])) == r['settings']['resolution']
        pairs.setdefault((r['asset'],r['shot']),{})[r['variant']] = (r,pixels)
    assert len(pairs) == 4
    result = []
    for (asset,shot), entries in pairs.items():
        ra, a = entries['before']; rb, b = entries['candidate']
        assert ra['settings'] == rb['settings']
        diff = np.abs(a-b)
        result.append({'asset':asset,'shot':shot,'matched_settings':True,
                       'before_sha256':ra['image_sha256'],'candidate_sha256':rb['image_sha256'],
                       'mean_absolute_channel_difference_8bit':float(diff.mean()),
                       'changed_pixels':int(np.any(diff,axis=2).sum())})
    return result

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workspace', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args(); r = args.workspace
    result = {'checker':'oracle_archive independent raw GLB decoder',
              'target_engine_tested':False,'publication_modified':False,'models':{}}
    for slug,before,after,changed in [('lighthouse',1988,22,1966),('viewing-binoculars',2080,26,2054),('linen-curtain',12264,0,12264)]:
        source = r/'publication/site/models'/slug/(slug+'.glb')
        folder = 'curtain-uv-candidate' if slug=='linen-curtain' else 'coastal-uv-candidates'
        candidate = r/folder/(slug+'-uv-candidate.glb')
        result['models'][slug] = compare(source,candidate,before,after,changed)
    result['coastal_render_pairs'] = coastal_renders(r/'coastal-uv-candidates',result['models'])
    result['checks_passed'] = True
    with args.output.open('x') as out: json.dump(result,out,indent=2)
    print(json.dumps({key:{k:v for k,v in model.items() if k not in ('images','changed_primitives')} for key,model in result['models'].items()},indent=2))

if __name__ == '__main__':
    if not __debug__: raise RuntimeError('Assertions must remain enabled.')
    main()
