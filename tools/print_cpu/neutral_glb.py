"""Strict embedded neutral GLB reader for exact Blender inspection, not repair."""
import hashlib
import json
import struct
import numpy as np


def require(value, code):
    if not value:
        raise ValueError(code)


def read_neutral(path, expected_sha256, expected_faces):
    require(path.is_file() and not path.is_symlink() and 28 <= path.stat().st_size <= 256 * 1024**2, 'GLB_SIZE')
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == expected_sha256, 'GLB_IDENTITY')
    require(struct.unpack_from('<III', raw) == (0x46546c67, 2, len(raw)), 'GLB_HEADER')
    size, kind = struct.unpack_from('<II', raw, 12)
    require(size % 4 == 0 and kind == 0x4e4f534a and size + 28 <= len(raw), 'GLB_JSON')
    doc = json.loads(raw[20:20+size])
    binary_size, binary_kind = struct.unpack_from('<II', raw, 20+size)
    require(binary_kind == 0x004e4942 and 28 + size + binary_size == len(raw), 'GLB_BINARY')
    binary = memoryview(raw)[28+size:]
    require(len(doc.get('buffers', [])) == 1 and 'uri' not in doc['buffers'][0], 'GLB_EMBEDDED_BUFFER')
    require(not doc.get('images') and not doc.get('textures') and not doc.get('skins') and not doc.get('animations'), 'NEUTRAL_GEOMETRY_REQUIRED')
    require(len(doc.get('meshes', [])) == 1 and len(doc['meshes'][0]['primitives']) == 1, 'ONE_PRIMITIVE_REQUIRED')
    require(all(not any(key in node for key in ('matrix', 'translation', 'rotation', 'scale')) for node in doc.get('nodes', [])), 'NODE_TRANSFORM_FORBIDDEN')
    mesh_nodes = [node for node in doc.get('nodes', []) if 'mesh' in node]
    require(len(mesh_nodes) == 1 and mesh_nodes[0]['mesh'] == 0, 'EXACTLY_ONE_MESH_INSTANCE')
    primitive = doc['meshes'][0]['primitives'][0]
    require(primitive.get('mode', 4) == 4 and not primitive.get('targets'), 'TRIANGLE_PRIMITIVE_REQUIRED')

    def accessor(index, components, expected_type, allowed):
        item = doc['accessors'][index]
        view = doc['bufferViews'][item['bufferView']]
        require('sparse' not in item and not item.get('normalized') and 'byteStride' not in view and view['buffer'] == 0, 'PACKED_ACCESSOR_REQUIRED')
        require(item['type'] == expected_type and item['componentType'] in allowed and 0 < item['count'] <= 9_000_000, 'ACCESSOR_TYPE_OR_BOUND')
        dtype = np.dtype(allowed[item['componentType']])
        offset = view.get('byteOffset', 0) + item.get('byteOffset', 0)
        end = offset + item['count'] * components * dtype.itemsize
        require(0 <= offset <= end <= len(binary) and end <= view.get('byteOffset', 0) + view['byteLength'], 'ACCESSOR_BOUNDS')
        return np.frombuffer(binary, dtype=dtype, count=item['count'] * components, offset=offset).reshape(-1, components).copy()

    vertices = accessor(primitive['attributes']['POSITION'], 3, 'VEC3', {5126: '<f4'})
    faces = accessor(primitive['indices'], 1, 'SCALAR', {5123: '<u2', 5125: '<u4'}).ravel()
    require(4 <= expected_faces <= 3_000_000 and len(faces) == expected_faces * 3 and np.isfinite(vertices).all(), 'GEOMETRY_COUNT_OR_FINITE')
    require(int(faces.max()) < len(vertices), 'INDEX_OUTSIDE_VERTICES')
    # Exact coordinate-basis conversion, no smoothing, repair or resampling.
    xyz = np.column_stack((vertices[:, 0], -vertices[:, 2], vertices[:, 1])).astype(np.float32)
    return xyz, faces.astype(np.int32)
