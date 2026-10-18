"""Read-only review and gallery staging of an actual same-decoder export.

This does not invoke a generator, remesher, network client or repair operation.
An original GLB is copied byte-for-byte into a fresh TEST staging directory.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.print_generation.decoder_remesh import SOURCE, VARIANTS, geometry_fingerprint

MAX_FILE_BYTES = 512 * 1024**2
MAX_FACES = 20_000_000


def require(condition, code):
    if not condition:
        raise ValueError(code)


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024**2), b''):
            digest.update(block)
    return digest.hexdigest()


def read_json(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 2 * 1024**2,
            'BOUNDED_REPORT_REQUIRED')
    return json.loads(path.read_text())


def read_glb(path, expected_sha, expected_bytes=None, include_images=False, verify_png=True):
    require(path.is_file() and not path.is_symlink() and 28 <= path.stat().st_size <= MAX_FILE_BYTES,
            'GLB_FILE_SIZE_OR_TYPE')
    require(expected_bytes is None or path.stat().st_size == expected_bytes, 'GLB_SIZE_CHANGED')
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == expected_sha, 'GLB_HASH_CHANGED')
    require(struct.unpack_from('<III', raw) == (0x46546c67, 2, len(raw)), 'GLB_HEADER')
    size, kind = struct.unpack_from('<II', raw, 12)
    require(size % 4 == 0 and 0 < size <= 4 * 1024**2 and kind == 0x4e4f534a and size + 28 <= len(raw), 'GLB_JSON')
    doc = json.loads(raw[20:20 + size])
    binary_size, binary_kind = struct.unpack_from('<II', raw, 20 + size)
    require(binary_kind == 0x004e4942 and 28 + size + binary_size == len(raw), 'GLB_BINARY')
    binary = memoryview(raw)[28 + size:]
    require(len(doc.get('buffers', [])) == 1 and 'uri' not in doc['buffers'][0], 'EMBEDDED_BUFFER_REQUIRED')
    require(not doc.get('skins') and not doc.get('animations') and not doc.get('extensionsRequired'), 'UNSUPPORTED_GLB_FEATURE')
    require(len(doc.get('meshes', [])) == 1 and len(doc['meshes'][0]['primitives']) == 1, 'SINGLE_PRIMITIVE_REQUIRED')
    nodes = doc.get('nodes', [])
    require(all(not any(k in n for k in ('matrix', 'translation', 'rotation', 'scale')) for n in nodes), 'NODE_TRANSFORM_FORBIDDEN')
    require(len([n for n in nodes if n.get('mesh') == 0]) == 1 and all(n.get('mesh', 0) == 0 for n in nodes), 'ONE_MESH_INSTANCE_REQUIRED')
    primitive = doc['meshes'][0]['primitives'][0]
    require(primitive.get('mode', 4) == 4 and not primitive.get('targets'), 'TRIANGLE_PRIMITIVE_REQUIRED')

    def accessor(index, components, expected_type, allowed):
        item = doc['accessors'][index]
        view = doc['bufferViews'][item['bufferView']]
        require('sparse' not in item and not item.get('normalized') and 'byteStride' not in view and view['buffer'] == 0, 'PACKED_ACCESSOR_REQUIRED')
        require(item['type'] == expected_type and item['componentType'] in allowed and 0 < item['count'] <= MAX_FACES * 3, 'ACCESSOR_TYPE_OR_COUNT')
        dtype = np.dtype(allowed[item['componentType']])
        offset = view.get('byteOffset', 0) + item.get('byteOffset', 0)
        end = offset + item['count'] * components * dtype.itemsize
        require(0 <= offset <= end <= len(binary) and end <= view.get('byteOffset', 0) + view['byteLength'], 'ACCESSOR_BOUNDS')
        return np.frombuffer(binary, dtype=dtype, count=item['count'] * components, offset=offset).reshape(-1, components).copy()

    attrs = primitive['attributes']
    vertices = accessor(attrs['POSITION'], 3, 'VEC3', {5126: '<f4'})
    indices = accessor(primitive['indices'], 1, 'SCALAR', {5121: 'u1', 5123: '<u2', 5125: '<u4'}).ravel()
    require(len(indices) % 3 == 0 and 4 <= len(indices) // 3 <= MAX_FACES and 4 <= len(vertices) <= 16_000_000,
            'GEOMETRY_COUNTS')
    require(np.isfinite(vertices).all() and int(indices.max()) < len(vertices), 'GEOMETRY_FINITE_OR_INDEX')
    result = {'vertices': vertices, 'faces': indices.reshape(-1, 3).astype(np.int32), 'document': doc}
    for name, count, kind in [('NORMAL', 3, 'VEC3'), ('TEXCOORD_0', 2, 'VEC2')]:
        if name in attrs:
            array = accessor(attrs[name], count, kind, {5126: '<f4'})
            require(len(array) == len(vertices) and np.isfinite(array).all(), 'VERTEX_ATTRIBUTE_INVALID')
            result[name] = array
    images = []
    require(len(doc.get('images', [])) <= 8, 'IMAGE_COUNT_LIMIT')
    for index, record in enumerate(doc.get('images', [])):
        require('uri' not in record and record.get('mimeType') == 'image/png', 'EMBEDDED_PNG_REQUIRED')
        view = doc['bufferViews'][record['bufferView']]
        offset, length = view.get('byteOffset', 0), view['byteLength']
        require(view.get('buffer') == 0 and 0 <= offset < offset + length <= len(binary), 'IMAGE_BUFFER_BOUNDS')
        payload = bytes(binary[offset:offset + length])
        require(payload[:8] == b'\x89PNG\r\n\x1a\n' and payload[12:16] == b'IHDR' and len(payload) >= 33,
                'PNG_HEADER_REQUIRED')
        width, height = struct.unpack_from('>II', payload, 16)
        require(1 <= width <= 8192 and 1 <= height <= 8192, 'PNG_FORMAT_OR_DIMENSIONS')
        if verify_png:
            from PIL import Image
            with Image.open(io.BytesIO(payload)) as image:
                require(image.format == 'PNG' and image.size == (width, height), 'PNG_FORMAT_OR_DIMENSIONS')
                image.verify()
        image = {'index': index, 'width': width, 'height': height, 'bytes': length,
                 'sha256': hashlib.sha256(payload).hexdigest()}
        if include_images:
            image['data'] = payload
        images.append(image)
    result['images'] = images
    result['material'] = doc.get('materials', [{}])[primitive.get('material', 0)]
    return result


def topology(vertices, faces):
    """All edge-sharing face connectivity, including edges with >2 incident faces.

    Unlike manifold-only adjacency, this does not split a connected component
    merely because it contains a nonmanifold edge. Vertex-only contact is not
    counted as a printable face connection.
    """
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    faces = np.asarray(faces, dtype=np.int32)
    require(faces.ndim == 2 and faces.shape[1] == 3 and 4 <= len(faces) <= MAX_FACES, 'TOPOLOGY_FACE_LIMIT')
    edges = np.concatenate((faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]))
    edges.sort(axis=1)
    order = np.lexsort((edges[:, 1], edges[:, 0]))
    edges = edges[order]
    same = np.all(edges[1:] == edges[:-1], axis=1)
    starts = np.r_[0, np.flatnonzero(~same) + 1, len(edges)]
    incidence = np.diff(starts)
    owners = (order % len(faces)).astype(np.int32)
    source, target = owners[:-1][same], owners[1:][same]
    graph = coo_matrix((np.ones(len(source), dtype=np.uint8), (source, target)), shape=(len(faces), len(faces))).tocsr()
    count, labels = connected_components(graph, directed=False)
    sizes = np.bincount(labels)
    repeated = np.any(faces[:, 0:1] == faces[:, 1:], axis=1) | (faces[:, 1] == faces[:, 2])
    ordered = np.sort(faces, axis=1)
    duplicate_faces = len(faces) - len(np.unique(ordered, axis=0))
    bounds = np.stack((vertices.min(axis=0), vertices.max(axis=0)))
    return {'vertices': int(len(vertices)), 'faces': int(len(faces)), 'uniqueEdges': len(incidence),
        'boundaryEdges': int(np.count_nonzero(incidence == 1)),
        'nonManifoldEdges': int(np.count_nonzero(incidence > 2)),
        'maximumFacesPerEdge': int(incidence.max()), 'edgeConnectedComponents': int(count),
        'largestComponentFaces': int(sizes.max()), 'largestComponentFaceFraction': float(sizes.max() / len(faces)),
        'smallComponentsUnderTenFaces': int(np.count_nonzero(sizes < 10)),
        'indexDegenerateFaces': int(repeated.sum()), 'duplicateFacesIgnoringWinding': int(duplicate_faces),
        'boundsNormalizedGltfYUp': bounds.tolist(),
        'topologyPassed': bool(np.all(incidence == 2) and count == 1 and not repeated.any() and duplicate_faces == 0),
        'note': 'This edge-incidence screen does not prove winding, absence of self-intersections, filled cores or printable walls.'}


def stage(source, geometry_report_path, texture_report_path, appearance, output, variant):
    geometry = read_json(geometry_report_path)
    require(geometry.get('variant') in VARIANTS and geometry['variant']['id'] == variant
            and geometry.get('sourceDecoderSha256') == SOURCE['decoder']['sha256']
            and geometry.get('printReady') is False, 'WORKER_GEOMETRY_SOURCE_MISMATCH')
    texture = read_json(texture_report_path) if texture_report_path else None
    if appearance == 'neutral':
        record = geometry['neutralGlb']
        expected_identity = geometry['neutralGeometryIdentity']
    else:
        require(texture is not None and texture.get('status') in ('BAKED_MATCHING_GEOMETRY', 'GEOMETRY_MISMATCH_REVIEW'), 'ACTUAL_BAKE_REPORT_REQUIRED')
        record, expected_identity = texture['artifact'], texture['geometryIdentity']
    require(re.fullmatch(r'[a-f0-9]{64}', record['sha256']) and isinstance(record['bytes'], int), 'EXACT_ARTIFACT_IDENTITY_REQUIRED')
    data = read_glb(source, record['sha256'], record['bytes'])
    actual_identity = geometry_fingerprint(data['vertices'], data['faces'])
    require(actual_identity == expected_identity, 'GLB_GEOMETRY_FINGERPRINT_MISMATCH')
    indexed = topology(data['vertices'], data['faces'])
    positions, inverse = np.unique(data['vertices'], axis=0, return_inverse=True)
    welded = topology(positions, inverse[data['faces']]) if len(positions) != len(data['vertices']) else indexed
    require(appearance != 'pbr' or data['images'], 'ACTUAL_PBR_IMAGES_REQUIRED')
    require(not output.exists(), 'FRESH_OUTPUT_DIRECTORY_REQUIRED')
    output.mkdir(parents=True, mode=0o700)
    shutil.copyfile(source, output / 'make.glb')
    require(sha256(output / 'make.glb') == record['sha256'], 'STAGED_BYTES_CHANGED')
    status = 'UNSLICED' if welded['topologyPassed'] else 'FAILED_GEOMETRY'
    report = {'schema': 'WORLDIFACT_SAME_DECODER_EXPORT_TEST_V1', 'kind': 'TEST',
        'variant': variant, 'appearance': appearance, 'status': status,
        'sourceGlbSha256': record['sha256'], 'sourceGlbBytes': record['bytes'],
        'sourceDecoderSha256': SOURCE['decoder']['sha256'], 'inferenceAttempts': 0,
        'sourceOriginalPreserved': True, 'geometryModified': False, 'geometryRegenerated': False,
        'indexedTopology': indexed, 'exactPositionWeldedTopology': welded,
        'weldingIsAnalysisOnly': True, 'geometryIdentity': actual_identity,
        'textures': data['images'], 'textureStatus': texture.get('status') if texture else 'NOT_APPLICABLE',
        'matchesNeutralGeometry': texture.get('matchesNeutralGeometry') if texture else True,
        'topologyPassed': welded['topologyPassed'], 'sliceCompleted': False, 'printReady': False,
        'physicalPrintVerified': False, 'visualAccepted': False,
        'coordinateSystem': 'GLTF_Y_UP_NORMALIZED_NO_PHYSICAL_PRINT_SCALE',
        'limitations': ['UV seam welding is exact-position analysis only; published source bytes are unchanged.',
            'No manufacturing units, filled-core, wall, slicer or physical-print acceptance is established.',
            'PBR and neutral files are separate actual exports; a geometry mismatch must remain visible.']}
    (output / 'test-qa.json').write_text(json.dumps(report, indent=2) + '\n')
    require(sha256(source) == record['sha256'], 'SOURCE_CHANGED_DURING_REVIEW')
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source-glb', type=Path, required=True)
    parser.add_argument('--geometry-report', type=Path, required=True)
    parser.add_argument('--texture-report', type=Path)
    parser.add_argument('--appearance', choices=('neutral', 'pbr'), required=True)
    parser.add_argument('--variant', choices=('project-0', 'project-03'), required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--blender', help='Optional existing Blender executable; never downloaded or provisioned.')
    args = parser.parse_args()
    report = stage(args.source_glb, args.geometry_report, args.texture_report,
                   args.appearance, args.output_dir, args.variant)
    if args.blender:
        subprocess.run([args.blender, '--background', '--threads', '2', '--factory-startup',
            '--disable-autoexec', '--python-exit-code', '3', '--python',
            str(Path(__file__).with_name('render_review.py')), '--', str(args.output_dir.resolve())],
            check=True, timeout=1800)
    print(json.dumps({'variant': report['variant'], 'appearance': report['appearance'],
        'status': report['status'], 'sourceGlbSha256': report['sourceGlbSha256'],
        'printReady': False, 'renderCompleted': (args.output_dir / 'visual-result.json').exists()}))


if __name__ == '__main__':
    main()
