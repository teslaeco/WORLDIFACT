#!/usr/bin/env python3
"""Read-only glTF 2.0 audit of catalog GLBs; no Blender, network or mutation.

Usage: python audit_glb_assets.py --catalog ../publication/site/catalog.json \
  --json audit.json --markdown REPORT.md
Requires numpy and Pillow. Exit 2 means a structural error was found; warnings
are measured quality/portability gaps, not proof of an Unreal import failure.
The report covers embedded core glTF buffers and PNG/JPEG/WebP images. Unsupported
compression/required extensions are explicitly reported, never silently passed.
"""
from __future__ import annotations

import argparse
import base64
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import struct
import sys
import warnings

import numpy as np
from PIL import Image

COMPONENTS = {5120: np.dtype('i1'), 5121: np.dtype('u1'),
              5122: np.dtype('<i2'), 5123: np.dtype('<u2'),
              5125: np.dtype('<u4'), 5126: np.dtype('<f4')}
WIDTHS = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4,
          'MAT2': 4, 'MAT3': 9, 'MAT4': 16}
KNOWN_EXTENSIONS = {'KHR_texture_transform', 'KHR_mesh_quantization',
    'KHR_materials_emissive_strength', 'KHR_materials_specular',
    'KHR_materials_transmission', 'KHR_materials_ior', 'KHR_materials_clearcoat',
    'KHR_materials_sheen', 'KHR_materials_volume', 'KHR_materials_unlit',
    'KHR_materials_anisotropy', 'KHR_materials_iridescence', 'KHR_materials_diffuse_transmission'}
MAX_ACCESSOR_BYTES = 1024 ** 3
MAX_DECODED_BYTES = 2 * 1024 ** 3


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def json_safe(value):
    """Malformed inputs must still yield valid JSON evidence, never NaN tokens."""
    if isinstance(value, dict):
        return {k: json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    if isinstance(value, (float, np.floating)) and not np.isfinite(value):
        return None
    return value


def strict_json(raw):
    def unique(pairs):
        value = {}
        for key, child in pairs:
            if key in value:
                raise ValueError(f'duplicate JSON key: {key}')
            value[key] = child
        return value
    def reject_constant(value):
        raise ValueError(f'nonfinite JSON constant: {value}')
    return json.loads(raw, object_pairs_hook=unique, parse_constant=reject_constant)


def entry(seq, index, label):
    if type(index) is not int or index < 0 or index >= len(seq):
        raise ValueError(f'{label}: invalid index {index!r}')
    return seq[index]


def integer(n, label, low=0):
    if type(n) is not int or n < low:
        raise ValueError(f'{label}: invalid integer {n!r}')
    return n


class GLB:
    def __init__(self, path):
        self.raw = Path(path).read_bytes()
        if len(self.raw) < 20 or struct.unpack_from('<4sII', self.raw) != (b'glTF', 2, len(self.raw)):
            raise ValueError('invalid GLB header, version or byte count')
        self.doc = None
        self.bin = None
        offset = 12
        while offset < len(self.raw):
            if offset + 8 > len(self.raw):
                raise ValueError('truncated chunk header')
            size, kind = struct.unpack_from('<II', self.raw, offset)
            offset += 8
            if size % 4 or offset + size > len(self.raw):
                raise ValueError('invalid chunk size')
            chunk = memoryview(self.raw)[offset:offset + size]
            if kind == 0x4E4F534A:
                if self.doc is not None or self.bin is not None:
                    raise ValueError('invalid JSON chunk order/count')
                self.doc = strict_json(bytes(chunk))
            elif kind == 0x004E4942:
                if self.doc is None or self.bin is not None:
                    raise ValueError('invalid BIN chunk order/count')
                self.bin = chunk
            offset += size
        if not isinstance(self.doc, dict) or self.bin is None:
            raise ValueError('missing GLB JSON or embedded BIN')
        if self.doc.get('asset', {}).get('version') != '2.0':
            raise ValueError('JSON asset.version must be 2.0')
        buffers = self.doc.get('buffers', [])
        if len(buffers) != 1 or 'uri' in buffers[0]:
            raise ValueError('audit requires a single embedded GLB buffer')
        n = integer(buffers[0].get('byteLength'), 'buffer byteLength', 1)
        if n > len(self.bin) or len(self.bin) - n > 3:
            raise ValueError('BIN byte count differs from declared buffer')
        self.bin = self.bin[:n]
        self.cache = {}
        self.decoded_bytes = 0
        for i in range(len(self.doc.get('bufferViews', []))):
            self.view(i)

    def view(self, index):
        v = entry(self.doc.get('bufferViews', []), index, 'bufferView')
        if v.get('buffer', 0) != 0:
            raise ValueError('bufferView references an external buffer')
        start = integer(v.get('byteOffset', 0), 'bufferView offset')
        n = integer(v.get('byteLength'), 'bufferView length', 1)
        if start + n > len(self.bin):
            raise ValueError('bufferView exceeds embedded BIN')
        return v, self.bin[start:start + n]

    def array(self, index, normalized=True):
        integer(index, 'accessor index')
        key = (index, normalized)
        if key in self.cache:
            return self.cache[key]
        a = entry(self.doc.get('accessors', []), index, 'accessor')
        dtype = COMPONENTS.get(a.get('componentType'))
        width = WIDTHS.get(a.get('type'))
        if dtype is None or width is None:
            raise ValueError('unsupported accessor component/type')
        count = integer(a.get('count'), 'accessor count', 1)
        decoded = count * width * (8 if normalized and a.get('normalized') else dtype.itemsize)
        if decoded > MAX_ACCESSOR_BYTES or self.decoded_bytes + decoded > MAX_DECODED_BYTES:
            raise ValueError('Accessor decode memory bound exceeded; geometry is not simplified. Run a separately reviewed higher-memory audit.')
        self.decoded_bytes += decoded
        # glTF small integer matrices pad each column to a four-byte boundary.
        matrix = a['type'].startswith('MAT')
        cols = int(a['type'][-1]) if matrix else 1
        rows = cols if matrix else width
        col_stride = ((rows * dtype.itemsize + 3) // 4 * 4) if matrix else rows * dtype.itemsize
        element_size = col_stride * cols
        offsets = [c * col_stride + r * dtype.itemsize for c in range(cols) for r in range(rows)]

        def decode(view_id, offset, n, use_stride):
            v, raw = self.view(view_id)
            stride = integer(v.get('byteStride', element_size) if use_stride else element_size, 'stride', element_size)
            if 'byteStride' in v and use_stride and (stride > 252 or stride % 4):
                raise ValueError('invalid accessor stride')
            offset = integer(offset, 'accessor byteOffset')
            if offset % dtype.itemsize or (v.get('byteOffset', 0) + offset) % dtype.itemsize:
                raise ValueError('misaligned accessor')
            if offset + (n - 1) * stride + element_size > len(raw):
                raise ValueError('accessor range exceeds bufferView')
            if offsets == list(range(0, width * dtype.itemsize, dtype.itemsize)):
                return np.ndarray((n, width), dtype=dtype, buffer=raw, offset=offset, strides=(stride, dtype.itemsize))
            return np.column_stack([np.ndarray((n,), dtype=dtype, buffer=raw,
                offset=offset + k, strides=(stride,)) for k in offsets])

        if 'bufferView' in a:
            result = decode(a['bufferView'], a.get('byteOffset', 0), count, True)
        else:
            result = np.zeros((count, width), dtype=dtype)
        if 'sparse' in a:
            s = a['sparse']; n = integer(s.get('count'), 'sparse count', 1)
            if n > count:
                raise ValueError('sparse count exceeds accessor')
            si = s['indices']; sd = COMPONENTS.get(si.get('componentType'))
            if si.get('componentType') not in (5121, 5123, 5125):
                raise ValueError('invalid sparse index component')
            _, raw = self.view(si['bufferView']); off = integer(si.get('byteOffset', 0), 'sparse offset')
            if off % sd.itemsize or off + n * sd.itemsize > len(raw):
                raise ValueError('sparse index range/alignment invalid')
            ix = np.frombuffer(raw, dtype=sd, count=n, offset=off)
            if int(ix[-1]) >= count or (n > 1 and np.any(ix[1:] <= ix[:-1])):
                raise ValueError('sparse indices are out of range or not increasing')
            vals = decode(s['values']['bufferView'], s['values'].get('byteOffset', 0), n, False)
            result = result.copy(); result[ix] = vals
        if normalized and a.get('normalized'):
            if dtype.kind not in ('i', 'u') or dtype.itemsize > 2:
                raise ValueError('invalid normalized component type')
            result = result.astype(np.float64) / np.iinfo(dtype).max
            if dtype.kind == 'i':
                result = np.maximum(result, -1.0)
        self.cache[key] = result
        return result

    def image_bytes(self, obj):
        if 'bufferView' in obj:
            return bytes(self.view(obj['bufferView'])[1]), 'bufferView'
        uri = obj.get('uri', '')
        if uri.startswith('data:') and ';base64,' in uri:
            return base64.b64decode(uri.split(',', 1)[1], validate=True), 'data_uri'
        raise ValueError('image is not embedded; external URIs are never fetched')


def texture_slots(value, path=''):
    """Find core and extension textureInfo entries, preserving actual slot names."""
    if isinstance(value, dict):
        for key, child in value.items():
            name = f'{path}.{key}' if path else key
            if key.endswith('Texture') and isinstance(child, dict) and 'index' in child:
                yield name, child
            else:
                yield from texture_slots(child, name)


def audit_asset(path, item):
    issues = []
    def issue(severity, code, message, **context):
        issues.append(dict(severity=severity, code=code, message=message, **context))
    result = {'id': item['id'], 'path': item['glb'], 'issues': issues}
    try:
        glb = GLB(path); d = glb.doc
        result.update(bytes=len(glb.raw), sha256=sha256(glb.raw))
        if item.get('glb_sha256') and item['glb_sha256'] != result['sha256']:
            issue('error', 'catalog_hash_mismatch', 'File differs from the catalog SHA256.')
        if item.get('glb_bytes') and item['glb_bytes'] != result['bytes']:
            issue('error', 'catalog_bytes_mismatch', 'File size differs from the catalog.')
        required = d.get('extensionsRequired', [])
        result['extensions_used'] = d.get('extensionsUsed', [])
        result['extensions_required'] = required
        for ext in required:
            if ext not in KNOWN_EXTENSIONS:
                issue('error', 'unsupported_required_extension', f'Required extension {ext} is not validated by this audit.')
        # Decode every accessor, including attributes/morph targets not explicitly
        # summarized below. This also validates sparse ranges and normalization.
        nonfinite = []
        for i, a in enumerate(d.get('accessors', [])):
            values = glb.array(i)
            if values.dtype.kind == 'f' and not np.all(np.isfinite(values)):
                nonfinite.append(i)
        if nonfinite:
            issue('error', 'nonfinite_accessors', 'Non-finite floating values in accessors.', accessors=nonfinite)
        result['accessors'] = {'count': len(d.get('accessors', [])), 'nonfinite': nonfinite}

        images = []
        for i, obj in enumerate(d.get('images', [])):
            info = {'index': i, 'name': obj.get('name', f'image_{i}'), 'mime_type': obj.get('mimeType')}
            try:
                raw, storage = glb.image_bytes(obj)
                with warnings.catch_warnings():
                    warnings.simplefilter('error', Image.DecompressionBombWarning)
                    with Image.open(io.BytesIO(raw)) as im:
                        im.verify()
                    with Image.open(io.BytesIO(raw)) as im:
                        im.load(); rgba = im.convert('RGBA')
                        alpha = np.asarray(rgba.getchannel('A'))
                        info.update(storage=storage, bytes=len(raw), sha256=sha256(raw),
                            width=im.width, height=im.height, mode=im.mode, format=im.format,
                            channel_extrema=[list(x) for x in rgba.getextrema()],
                            alpha_below_255=int(np.count_nonzero(alpha < 255)),
                            alpha_zero=int(np.count_nonzero(alpha == 0)),
                            alpha_partial=int(np.count_nonzero((alpha > 0) & (alpha < 255))))
                        expected_format = {'image/png': 'PNG', 'image/jpeg': 'JPEG', 'image/webp': 'WEBP'}.get(obj.get('mimeType'))
                        if expected_format and expected_format != im.format:
                            issue('error', 'image_mime_mismatch', 'Declared MIME does not match decoded bytes.', image=i)
            except Exception as e:
                issue('error', 'image_decode', str(e), image=i)
            images.append(info)
        result['images'] = images

        textures = d.get('textures', [])
        material_records = []; material_slots = {}; used_materials = Counter()
        for i, mat in enumerate(d.get('materials', [])):
            slots = []
            for name, info in texture_slots(mat):
                tex = entry(textures, info.get('index'), 'texture')
                if 'sampler' in tex:
                    entry(d.get('samplers', []), tex['sampler'], 'texture sampler')
                source = tex.get('source')
                if source is None:
                    issue('error', 'unsupported_texture_source', 'Texture has no core image source; extension decoder required.', material=i, slot=name)
                    continue
                img = entry(images, source, 'texture image')
                transform = info.get('extensions', {}).get('KHR_texture_transform', {})
                coord = transform.get('texCoord', info.get('texCoord', 0))
                integer(coord, 'texture texCoord')
                scale = transform.get('scale', [1, 1]); offset = transform.get('offset', [0, 0]); rotation = transform.get('rotation', 0)
                if len(scale) != 2 or len(offset) != 2 or not np.isfinite([*scale, *offset, rotation]).all():
                    issue('error', 'invalid_texture_transform', 'Texture transform has invalid/nonfinite values.', material=i, slot=name)
                elif abs(scale[0] * scale[1]) <= 1e-14:
                    issue('warning', 'singular_texture_transform', 'Texture transform collapses the sampled UV plane.', material=i, slot=name)
                slots.append({'slot': name, 'texture': info['index'], 'image': source, 'texcoord': coord,
                    'dimensions': [img.get('width'), img.get('height')],
                    'transform': info.get('extensions', {}).get('KHR_texture_transform')})
            pbr = mat.get('pbrMetallicRoughness', {})
            for key, default in [('metallicFactor', 1), ('roughnessFactor', 1)]:
                v = pbr.get(key, default)
                if not isinstance(v, (int, float)) or not np.isfinite(v) or not 0 <= v <= 1:
                    issue('error', 'invalid_material_factor', f'{key} is outside finite [0,1].', material=i)
            base = pbr.get('baseColorFactor', [1, 1, 1, 1])
            if len(base) != 4 or not np.isfinite(base).all() or min(base) < 0 or max(base) > 1:
                issue('error', 'invalid_basecolor_factor', 'baseColorFactor must have four finite [0,1] channels.', material=i)
            alpha_mode = mat.get('alphaMode', 'OPAQUE')
            if alpha_mode not in ('OPAQUE', 'MASK', 'BLEND'):
                issue('error', 'invalid_alpha_mode', 'Unknown alphaMode.', material=i)
            if alpha_mode == 'OPAQUE' and len(base) == 4 and base[3] < 1:
                issue('warning', 'opaque_ignores_factor_alpha', 'OPAQUE ignores baseColorFactor alpha.', material=i)
            rec = {'index': i, 'name': mat.get('name', f'material_{i}'), 'alpha_mode': alpha_mode,
                'double_sided': mat.get('doubleSided', False), 'texture_slots': slots,
                'base_color_factor': base, 'metallic_factor': pbr.get('metallicFactor', 1),
                'roughness_factor': pbr.get('roughnessFactor', 1), 'extensions': mat.get('extensions', {})}
            material_records.append(rec); material_slots[i] = slots
        result['materials'] = material_records

        primitives = []; stats = Counter(); normal_min = float('inf'); normal_max = 0.0
        mesh_skin = defaultdict(list)
        nodes = d.get('nodes', []); skins = d.get('skins', [])
        active = set(); parents = {}
        def visit(ni, chain):
            n = entry(nodes, ni, 'node')
            if ni in chain or ni in active:
                raise ValueError('cycle or repeated node in active scene')
            active.add(ni)
            for child in n.get('children', []):
                parents[child] = ni; visit(child, chain | {ni})
        for ni in entry(d.get('scenes', []), d.get('scene', 0), 'scene').get('nodes', []):
            visit(ni, set())
        for ni, node in enumerate(nodes):
            if 'matrix' in node and any(k in node for k in ('translation','rotation','scale')):
                issue('error', 'matrix_and_trs', 'Node must use matrix OR TRS, not both.', node=ni)
            for k, width in [('translation',3), ('rotation',4), ('scale',3), ('matrix',16)]:
                if k in node and (len(node[k]) != width or not np.isfinite(node[k]).all()):
                    issue('error', 'invalid_node_transform', f'Invalid {k}.', node=ni)
            if 'rotation' in node and len(node['rotation']) == 4 and np.isfinite(node['rotation']).all():
                if abs(float(np.linalg.norm(node['rotation'])) - 1) > 1e-4:
                    issue('error', 'nonunit_node_quaternion', 'Node rotation must be a unit quaternion.', node=ni)
            if 'mesh' in node:
                entry(d.get('meshes', []), node['mesh'], 'mesh')
            if 'skin' in node:
                entry(skins, node['skin'], 'skin')
                if 'mesh' not in node:
                    issue('error', 'skin_without_mesh', 'Node has skin without mesh.', node=ni)
                else:
                    mesh_skin[node['mesh']].append((ni, node['skin']))
        skin_records = []
        for si, sk in enumerate(skins):
            joints = sk.get('joints', [])
            if not joints or len(set(joints)) != len(joints):
                issue('error', 'invalid_skin_joints', 'Skin has empty or repeated joints.', skin=si)
            for ji in joints:
                entry(nodes, ji, 'skin joint')
                if ji not in active:
                    issue('error', 'joint_outside_active_scene', 'Skin joint is not in the active scene.', skin=si, joint=ji)
            ibm = None
            if 'inverseBindMatrices' in sk:
                ai = sk['inverseBindMatrices']; a = d['accessors'][ai]; ibm = glb.array(ai)
                if a['type'] != 'MAT4' or a['componentType'] != 5126 or len(ibm) < len(joints):
                    issue('error', 'invalid_inverse_bind_matrices', 'Expected float MAT4 for every joint.', skin=si)
                elif np.isfinite(ibm).all():
                    singular = int(np.count_nonzero(np.abs(np.linalg.det(ibm.reshape(-1,4,4))) < 1e-12))
                    if singular:
                        issue('error', 'singular_inverse_bind_matrices', 'Inverse bind matrix is singular.', skin=si, count=singular)
            skin_records.append({'index':si, 'name':sk.get('name'), 'joints':len(joints),
                'joint_node_indices':joints, 'inverse_bind_matrices':0 if ibm is None else len(ibm),
                'mesh_nodes':[ni for pairs in mesh_skin.values() for ni,s in pairs if s == si]})
        result['skins'] = skin_records
        result['animations'] = len(d.get('animations', []))

        for mi, mesh in enumerate(d.get('meshes', [])):
            for pi, primitive in enumerate(mesh.get('primitives', [])):
                attrs = primitive.get('attributes', {})
                if 'POSITION' not in attrs:
                    raise ValueError(f'mesh {mi} primitive {pi} lacks POSITION')
                pos = glb.array(attrs['POSITION']); count = len(pos)
                pa = d['accessors'][attrs['POSITION']]
                if pa['componentType'] != 5126 and 'KHR_mesh_quantization' not in d.get('extensionsUsed', []):
                    issue('error','position_component_type','Non-float POSITION requires KHR_mesh_quantization.',mesh=mi,primitive=pi)
                if pos.shape[1] != 3:
                    raise ValueError('POSITION must be VEC3')
                for semantic, ai in attrs.items():
                    if len(glb.array(ai)) != count:
                        issue('error', 'attribute_count_mismatch', f'{semantic} count differs from POSITION.', mesh=mi, primitive=pi)
                if 'indices' in primitive:
                    ia = d['accessors'][primitive['indices']]
                    if ia['type'] != 'SCALAR' or ia['componentType'] not in (5121,5123,5125) or ia.get('normalized'):
                        raise ValueError('primitive indices must be unsigned nonnormalized SCALAR')
                inds = glb.array(primitive['indices'], normalized=False)[:,0] if 'indices' in primitive else np.arange(count)
                if inds.dtype.kind != 'u' and 'indices' in primitive:
                    raise ValueError('primitive indices are not unsigned integers')
                if len(inds) and int(inds.max()) >= count:
                    raise ValueError('primitive index exceeds vertex count')
                mode = primitive.get('mode',4)
                if type(mode) is not int or not 0 <= mode <= 6:
                    raise ValueError('primitive mode must be an integer in [0,6]')
                if mode != 4:
                    issue('warning', 'nontriangle_primitive', 'UV triangle-area inspection only supports triangle lists.', mesh=mi, primitive=pi, mode=mode)
                    tri = np.empty((0,3), dtype=np.int64)
                elif len(inds)%3:
                    raise ValueError('triangle index count is not divisible by three')
                else:
                    tri = inds.reshape(-1,3)
                mat = primitive.get('material')
                if mat is not None:
                    entry(material_records,mat,'material'); used_materials[mat]+=1
                record={'mesh':mi,'mesh_name':mesh.get('name'), 'primitive':pi, 'vertices':count,
                    'triangles':len(tri),'material':mat,'normal':None,'uv':[],'skin':[]}
                stats['primitives']+=1;stats['vertices']+=count;stats['triangles']+=len(tri)
                if 'NORMAL' not in attrs:
                    stats['primitives_missing_normals']+=1
                else:
                    norm = glb.array(attrs['NORMAL'])
                    na = d['accessors'][attrs['NORMAL']]
                    if na['componentType'] != 5126 and not ('KHR_mesh_quantization' in d.get('extensionsUsed', []) and na['componentType'] in (5120,5122) and na.get('normalized')):
                        issue('error','normal_component_type','NORMAL must be float or explicitly quantized signed normalized.',mesh=mi,primitive=pi)
                    if norm.shape != pos.shape:
                        issue('error','normal_shape','NORMAL shape differs from POSITION.',mesh=mi,primitive=pi)
                    else:
                        lengths = np.linalg.norm(norm.astype(np.float64),axis=1)
                        finite = np.isfinite(lengths)
                        bad = int(np.count_nonzero(~finite)); zero=int(np.count_nonzero(lengths<=1e-12))
                        nonunit=int(np.count_nonzero(finite & (np.abs(lengths-1)>1e-3)))
                        if finite.any():
                            normal_min=min(normal_min,float(lengths[finite].min()));normal_max=max(normal_max,float(lengths[finite].max()))
                        stats['normal_vectors']+=len(norm);stats['nonfinite_normals']+=bad
                        stats['zero_normals']+=zero;stats['nonunit_normals']+=nonunit
                        record['normal']={'nonfinite':bad,'zero':zero,'nonunit_1e_3':nonunit}
                if 'TANGENT' in attrs:
                    tangent=glb.array(attrs['TANGENT']);ta=d['accessors'][attrs['TANGENT']]
                    if tangent.shape != (count,4):
                        issue('error','tangent_shape','TANGENT must be VEC4 matching POSITION.',mesh=mi,primitive=pi)
                    elif not np.isfinite(tangent).all() or np.any(np.abs(np.linalg.norm(tangent[:,:3].astype(float),axis=1)-1)>1e-3) or np.any(np.abs(np.abs(tangent[:,3])-1)>1e-6):
                        issue('error','invalid_tangents','TANGENT must have finite unit xyz and w of +1 or -1.',mesh=mi,primitive=pi)
                    if ta['componentType'] != 5126 and not ('KHR_mesh_quantization' in d.get('extensionsUsed', []) and ta['componentType'] in (5120,5122) and ta.get('normalized')):
                        issue('error','tangent_component_type','TANGENT must be float or explicitly quantized signed normalized.',mesh=mi,primitive=pi)
                if any(s['slot'].endswith('normalTexture') or s['slot'].endswith('NormalTexture') for s in material_slots.get(mat,[])) and 'TANGENT' not in attrs:
                    stats['normal_mapped_primitives_without_tangent']+=1
                uv_channels=sorted({s['texcoord'] for s in material_slots.get(mat,[])})
                for channel in uv_channels:
                    name=f'TEXCOORD_{channel}'
                    if name not in attrs:
                        issue('error','missing_material_uv',f'Material samples missing {name}.',mesh=mi,primitive=pi,material=mat)
                        continue
                    uv=glb.array(attrs[name])
                    ua = d['accessors'][attrs[name]]
                    if (ua['componentType'] != 5126 and not (ua['componentType'] in (5121,5123) and ua.get('normalized'))
                            and 'KHR_mesh_quantization' not in d.get('extensionsUsed', [])):
                        issue('error','uv_component_type','UV must be float or normalized unsigned byte/short unless quantized.',mesh=mi,primitive=pi)
                    if uv.shape != (count,2):
                        issue('error','uv_shape',f'{name} must be VEC2 matching POSITION.',mesh=mi,primitive=pi);continue
                    nonfinite_uv=int(np.count_nonzero(~np.isfinite(uv).all(axis=1)))
                    collapsed=collapsed_valid=geometric_zero=0
                    for start in range(0,len(tri),65536):
                        ids=tri[start:start+65536]
                        pts=pos[ids].astype(np.float64)
                        area3=np.linalg.norm(np.cross(pts[:,1]-pts[:,0],pts[:,2]-pts[:,0]),axis=1)
                        coords=uv[ids].astype(np.float64);a=coords[:,1]-coords[:,0];b=coords[:,2]-coords[:,0]
                        area2=np.abs(a[:,0]*b[:,1]-a[:,1]*b[:,0])
                        # Absolute thresholds intentionally explicit in report.
                        z=area2<=1e-14;valid=area3>1e-20
                        collapsed+=int(np.count_nonzero(z));collapsed_valid+=int(np.count_nonzero(z&valid));geometric_zero+=int(np.count_nonzero(~valid))
                    record['uv'].append({'channel':channel,'nonfinite_vertices':nonfinite_uv,
                        'range_min':np.min(uv,axis=0).tolist() if not nonfinite_uv else None,
                        'range_max':np.max(uv,axis=0).tolist() if not nonfinite_uv else None,
                        'collapsed_uv_triangles':collapsed,'collapsed_uv_on_nonzero_geometry':collapsed_valid,
                        'geometric_zero_triangles':geometric_zero,'sampled_slots':[s['slot'] for s in material_slots.get(mat,[]) if s['texcoord']==channel]})
                    stats['sampled_uv_channels']+=1;stats['collapsed_sampled_uv_nonzero_geometry']+=collapsed_valid
                    stats['nonfinite_sampled_uv_vertices']+=nonfinite_uv
                for ni,si in mesh_skin.get(mi,[]):
                    indices=sorted(int(k.split('_')[1]) for k in attrs if k.startswith('JOINTS_'))
                    weight_indices=sorted(int(k.split('_')[1]) for k in attrs if k.startswith('WEIGHTS_'))
                    if not indices or indices!=weight_indices:
                        issue('error','skin_attribute_pairs','Skinned primitive lacks matching JOINTS_n/WEIGHTS_n.',mesh=mi,primitive=pi,node=ni);continue
                    if indices != list(range(len(indices))):
                        issue('error','nonsequential_joint_sets','JOINTS/WEIGHTS sets are not sequential.',mesh=mi,primitive=pi)
                    sums=np.zeros(count);bad_joint=negative=nonfinite_weight=0;max_influences=np.zeros(count,dtype=np.int32)
                    for setid in indices:
                        ja=d['accessors'][attrs[f'JOINTS_{setid}']];wa=d['accessors'][attrs[f'WEIGHTS_{setid}']]
                        js=glb.array(attrs[f'JOINTS_{setid}'],normalized=False);ws=glb.array(attrs[f'WEIGHTS_{setid}'])
                        if ja['componentType'] not in (5121,5123) or ja.get('normalized') or ja['type']!='VEC4':
                            issue('error','joint_accessor_type','JOINTS must be unsigned nonnormalized VEC4.',mesh=mi,primitive=pi)
                        if wa['type']!='VEC4' or wa['componentType'] not in (5126,5121,5123) or (wa['componentType']!=5126 and not wa.get('normalized')):
                            issue('error','weight_accessor_type','WEIGHTS must be float or normalized unsigned VEC4.',mesh=mi,primitive=pi)
                        if js.shape!=(count,4) or ws.shape!=(count,4):
                            issue('error','skin_attribute_shape','JOINTS/WEIGHTS shape mismatch.',mesh=mi,primitive=pi);continue
                        bad_joint+=int(np.count_nonzero(js>=len(skins[si]['joints'])))
                        negative+=int(np.count_nonzero(ws<0));nonfinite_weight+=int(np.count_nonzero(~np.isfinite(ws)))
                        sums+=ws.sum(axis=1);max_influences+=(ws>0).sum(axis=1)
                    zero=int(np.count_nonzero(sums<=1e-8));nonunit=int(np.count_nonzero(np.abs(sums-1)>1e-3))
                    sr={'node':ni,'skin':si,'joint_sets':indices,'out_of_range_joint_indices':bad_joint,
                        'negative_weights':negative,'nonfinite_weights':nonfinite_weight,'zero_weight_vertices':zero,
                        'weight_sum_outside_1e_3':nonunit,'weight_sum_min':float(sums.min()),
                        'weight_sum_max':float(sums.max()),'maximum_nonzero_influences':int(max_influences.max())}
                    record['skin'].append(sr)
                    for k in ('out_of_range_joint_indices','negative_weights','nonfinite_weights','zero_weight_vertices','weight_sum_outside_1e_3'):
                        if sr[k]:issue('error',k,'Invalid skin data measured in primitive.',mesh=mi,primitive=pi,count=sr[k])
                    stats['skinned_vertices']+=count
                primitives.append(record)
        result['geometry'] = dict(stats)
        result['geometry']['normal_length_range'] = [normal_min,normal_max] if np.isfinite(normal_min) else None
        result['primitives'] = primitives
        for mat in material_records:mat['primitive_uses']=used_materials[mat['index']]
        if stats['zero_normals'] or stats['nonfinite_normals']:
            issue('error','invalid_normals','Zero or non-finite vertex normals.',zero=stats['zero_normals'],nonfinite=stats['nonfinite_normals'])
        elif stats['nonunit_normals']:
            issue('warning','nonunit_normals','Normals differ from unit length by more than 0.001.',count=stats['nonunit_normals'])
        if stats['collapsed_sampled_uv_nonzero_geometry']:
            issue('warning','collapsed_sampled_uv','Nonzero geometry triangles have collapsed UV in a channel actually sampled by the material; texture/normal detail can collapse into a line or point.',count=stats['collapsed_sampled_uv_nonzero_geometry'])
        if stats['normal_mapped_primitives_without_tangent']:
            issue('info','tangent_generation_needed','Normal-mapped primitives omit TANGENT; legal glTF, importer must generate a consistent tangent basis.',count=stats['normal_mapped_primitives_without_tangent'])
        if not images:
            issue('warning','no_image_textures','GLB contains no image textures; material detail is limited to exported PBR factors and modeled geometry.')
        if skins and not d.get('animations'):
            issue('warning','rig_without_animation_clips','Rig/weights exist but GLB contains no animation clips; runtime animation/retargeting remains untested.')
        alpha_mats=[m['index'] for m in material_records if m['alpha_mode']=='BLEND' and m['primitive_uses']]
        if alpha_mats:
            issue('info','blend_materials','Alpha BLEND is intentional-capable, not an error; verify sorting/coverage in target renderer.',materials=alpha_mats)
        active_textures={s['image'] for m in material_records if m['primitive_uses'] for s in m['texture_slots']}
        result['texture_summary']={'image_count':len(images),'used_image_count':len(active_textures),
            'dimensions':dict(Counter(f"{im.get('width')}x{im.get('height')}" for im in images)),
            'embedded_images':sum(im.get('storage') in ('bufferView','data_uri') for im in images),
            'factor_only_materials':[m['index'] for m in material_records if m['primitive_uses'] and not m['texture_slots']],
            'unused_images':[im['index'] for im in images if im['index'] not in active_textures]}
        result['status']='fail' if any(x['severity']=='error' for x in issues) else 'pass_with_warnings' if any(x['severity']=='warning' for x in issues) else 'pass'
    except Exception as e:
        issue('error','audit_exception',f'{type(e).__name__}: {e}')
        result['status']='fail'
    return json_safe(result)


def audit_catalog(catalog):
    root=catalog.parent.resolve();doc=strict_json(catalog.read_text())
    results=[];ids=set()
    for asset in doc['assets']:
        if asset['id'] in ids:raise ValueError('duplicate catalog asset id')
        ids.add(asset['id']);relative=Path(asset['glb']);path=(root/relative).resolve()
        if relative.is_absolute() or not path.is_relative_to(root):
            raise ValueError('catalog GLB path escapes the catalog directory')
        results.append(audit_asset(path,asset))
    return {'schema':'worldifact-glb-import-preflight-v1','generated_utc':datetime.now(timezone.utc).isoformat(),
        'catalog_sha256':sha256(catalog.read_bytes()),'source_mutation':False,'network_access':False,
        'tools':{'python':sys.version.split()[0],'numpy':np.__version__,'Pillow':Image.__version__},
        'scope':'Embedded bytes, decoded images, core material/UV bindings, accessor numeric validity and skin data. No target-engine import, animation deformation test, visual photorealism certification or shader equivalence claim.',
        'thresholds':{'normal_length_error':0.001,'skin_weight_sum_error':0.001,
            'collapsed_uv_twice_area':1e-14,'nonzero_geometric_twice_area':1e-20},
        'summary':{'assets':len(results),'errors':sum(x['severity']=='error' for a in results for x in a['issues']),
            'warnings':sum(x['severity']=='warning' for a in results for x in a['issues']),
            'assets_failed':sum(a['status']=='fail' for a in results)},'assets':results}


def markdown(report):
    lines=['# GLB preflight — measured local bytes','',
        'Read-only audit. No source model, image or published file was changed. Passing this audit is not an Unreal import test or visual acceptance.','',
        f"Assets: **{report['summary']['assets']}**; errors: **{report['summary']['errors']}**; warnings: **{report['summary']['warnings']}**.",'',
        '| Asset | Images / sizes | Sampled collapsed UV triangles | Rig | Result |',
        '|---|---|---:|---|---|']
    for a in report['assets']:
        ts=a.get('texture_summary',{});sizes=', '.join(f'{k} × {v}' for k,v in ts.get('dimensions',{}).items()) or 'no image textures'
        skin=', '.join(f"{s['joints']} joints" for s in a.get('skins',[])) or 'static'
        lines.append(f"| {a['id']} | {sizes} | {a.get('geometry',{}).get('collapsed_sampled_uv_nonzero_geometry',0)} | {skin} | {a['status']} |")
    lines+=['','## Concrete findings','']
    for a in report['assets']:
        interesting=[i for i in a['issues'] if i['severity']!='info']
        if interesting:
            lines.append(f"### {a['id']}");lines.append('')
            for i in interesting:
                ctx={k:v for k,v in i.items() if k not in ('severity','code','message')}
                lines.append(f"- **{i['severity']} / {i['code']}**: {i['message']}"+(f" `{json.dumps(ctx,ensure_ascii=False)}`" if ctx else ''))
            lines.append('')
    lines+=['## Interpretation','',
        'Collapsed UV is counted only where an exported material samples that UV channel, and only on nonzero geometric triangles. UV outside 0–1 is not an error: wrapping can be intentional. Texture size alone does not establish detail quality. Missing tangents are legal glTF and require importer generation.',
        '', 'The JSON preserves every image hash/dimension, material slot → texture → image → effective TEXCOORD binding, per-primitive numeric/UV/skin measurements, and complete issue context. Skin presence does not establish animation quality. Alpha BLEND and material extensions require target-renderer review, not automatic conversion.','']
    return '\n'.join(lines)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--catalog',type=Path,required=True)
    parser.add_argument('--json',type=Path)
    parser.add_argument('--markdown',type=Path)
    args=parser.parse_args(argv);catalog=args.catalog.resolve()
    outputs = [o.absolute() for o in (args.json,args.markdown) if o]
    if len(set(outputs)) != len(outputs):
        parser.error('Report destinations must be different files.')
    for output in (args.json,args.markdown):
        if output and output.resolve().is_relative_to(catalog.parent):
            parser.error('Report outputs must be outside the catalog source directory.')
        if output and (output.exists() or any(p.is_symlink() for p in (output.absolute(), *output.absolute().parents))):
            parser.error('Report outputs must be NEW files with no symlink in their paths.')
    report=audit_catalog(catalog)
    if args.json:
        with args.json.open('x') as out:out.write(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
    if args.markdown:
        with args.markdown.open('x') as out:out.write(markdown(report))
    print(json.dumps(report['summary'] if args.json else report,ensure_ascii=False,allow_nan=False))
    return 2 if report['summary']['errors'] else 0


if __name__=='__main__':
    raise SystemExit(main())
