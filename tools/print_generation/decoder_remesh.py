"""Bounded geometry experiment on an existing native decoder, never inference.

The source decoder and its attribute volume are immutable. Two remeshing
projections are compared before texture baking. This does not establish a
filled printable volume; separate topology, section, wall and slicer QA apply.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile


SOURCE_PREFIX = ('jobs/e80449858e15a35a78db978aad3d442f7c7c596a73c488e2631acfeaaa9c3e2d/'
                 'd64ab0c5-d386-4ac4-8171-18d5b4d13d48/')
SOURCE = {
    'jobId': 'd64ab0c5-d386-4ac4-8171-18d5b4d13d48',
    'scope': 'e80449858e15a35a78db978aad3d442f7c7c596a73c488e2631acfeaaa9c3e2d',
    'referenceSha256': 'ef78fd74dc8a0974afe280bf89194afbe21694a040363e08596296ee008e9dbe',
    'decoder': {'key': SOURCE_PREFIX + 'raw/decoder.npz', 'bytes': 156116205,
                'sha256': '0419092e2fbddee05908eda34f81dea4a3ef99b2a385dff7782a871da30d2daa'},
    'engine': {'key': SOURCE_PREFIX + 'raw/engine.json', 'bytes': 2538,
               'sha256': '8b6db80bc58a3b71ee2829c6eda4907b07cfadb7b17d0620d0bc9d9bf2039bae'},
}
VARIANTS = [
    {'id': 'project-0', 'band': 1, 'projectBack': 0, 'targetFaces': 2000000},
    {'id': 'project-03', 'band': 1, 'projectBack': 0.3, 'targetFaces': 2000000},
]
PURPOSE = 'SAME_DECODER_REMESH_QUALIFICATION'
MAX_FACES = 20000000
MAX_VERTICES = 16000000
MAX_EXPANDED_BYTES = 1024 * 1024 * 1024


class Rejected(ValueError):
    pass


def require(value, code):
    if not value:
        raise Rejected(code)


def validate_spec(spec):
    require(type(spec) is dict and set(spec) == {
        'id', 'jobId', 'scope', 'purpose', 'source', 'variants', 'textureSize',
        'bakeTextures', 'executionSeconds', 'wallSeconds', 'maxGpuMicroUsd',
        'automaticRetryAllowed', 'printReady', 'productionEnabled',
    }, 'FIXED_REMESH_SPEC_FIELDS_REQUIRED')
    require(isinstance(spec['id'], str) and re.fullmatch(r'[a-z0-9-]{8,100}', spec['id']),
            'INVALID_REMESH_ID')
    require(isinstance(spec['jobId'], str) and re.fullmatch(
        r'[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}',
        spec['jobId']), 'INVALID_JOB_ID')
    require(isinstance(spec['scope'], str) and re.fullmatch(r'[a-f0-9]{64}', spec['scope']),
            'INVALID_SCOPE')
    require(spec['jobId'] != SOURCE['jobId'] and spec['scope'] != SOURCE['scope'],
            'SOURCE_NAMESPACE_CANNOT_BE_OVERWRITTEN')
    require(spec['purpose'] == PURPOSE and spec['source'] == SOURCE,
            'PINNED_DECODER_SOURCE_REQUIRED')
    require(spec['variants'] == VARIANTS, 'EXACT_TWO_REMESH_VARIANTS_REQUIRED')
    require(all(type(v['band']) is int and type(v['targetFaces']) is int
                and type(v['projectBack']) in (int, float) for v in spec['variants']),
            'INVALID_REMESH_VARIANT_TYPES')
    require(type(spec['textureSize']) is int and spec['textureSize'] == 8192
            and type(spec['bakeTextures']) is bool, 'INVALID_TEXTURE_POLICY')
    require(type(spec['executionSeconds']) is int and 60 <= spec['executionSeconds'] <= 1800
            and type(spec['wallSeconds']) is int
            and spec['executionSeconds'] < spec['wallSeconds'] <= 2400,
            'INVALID_REMESH_TIME_LIMITS')
    require(type(spec['maxGpuMicroUsd']) is int and 0 < spec['maxGpuMicroUsd'] <= 4000000,
            'INVALID_REMESH_COST_LIMIT')
    require(all(spec[name] is False for name in
                ('automaticRetryAllowed', 'printReady', 'productionEnabled')),
            'FALSE_REMESH_APPROVAL')
    return spec


def checked_read(store, descriptor):
    raw = store.read(descriptor['key'], descriptor['bytes'])
    require(isinstance(raw, bytes) and len(raw) == descriptor['bytes']
            and hashlib.sha256(raw).hexdigest() == descriptor['sha256'],
            'PINNED_DECODER_BYTES_CHANGED')
    return raw


def validate_geometry(vertices, faces):
    import numpy as np
    require(vertices.ndim == 2 and vertices.shape[1] == 3
            and 4 <= len(vertices) <= MAX_VERTICES
            and vertices.dtype.kind == 'f' and np.isfinite(vertices).all(),
            'INVALID_GEOMETRY_VERTICES')
    require(faces.ndim == 2 and faces.shape[1] == 3
            and 4 <= len(faces) <= MAX_FACES and faces.dtype.kind in 'iu'
            and int(faces.min()) >= 0 and int(faces.max()) < len(vertices),
            'INVALID_GEOMETRY_FACES')


def load_decoder(raw, metadata):
    import numpy as np
    require(type(metadata) is dict and metadata.get('candidate') == 'NATIVE_FRONT_PRINT_V2'
            and metadata.get('sourceSha256') == SOURCE['referenceSha256']
            and metadata.get('rawTriangles') == 7811304
            and metadata.get('effectiveResolution') == 1536
            and metadata.get('origin') == [-0.5, -0.5, -0.5]
            and metadata.get('voxelSize') == 1 / 1536
            and metadata.get('layout') == {'base_color': [0, 3, None],
                'metallic': [3, 4, None], 'roughness': [4, 5, None], 'alpha': [5, 6, None]},
            'SOURCE_DECODER_METADATA_CHANGED')
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        entries = archive.infolist()
        require(len(entries) == 4 and {x.filename for x in entries} ==
                {'vertices.npy', 'faces.npy', 'coords.npy', 'attrs.npy'}
                and sum(x.file_size for x in entries) <= MAX_EXPANDED_BYTES,
                'INVALID_DECODER_ARCHIVE')
    with np.load(io.BytesIO(raw), allow_pickle=False) as saved:
        arrays = {key: saved[key] for key in ('vertices', 'faces', 'coords', 'attrs')}
    validate_geometry(arrays['vertices'], arrays['faces'])
    require(len(arrays['faces']) == metadata['rawTriangles'], 'DECODER_FACE_COUNT_CHANGED')
    coords, attrs = arrays['coords'], arrays['attrs']
    require(coords.ndim == 2 and coords.shape[1] == 3 and coords.dtype.kind in 'iu'
            and 1 <= len(coords) <= 20000000 and int(coords.min()) >= 0
            and int(coords.max()) < 1536, 'INVALID_DECODER_COORDINATES')
    require(attrs.shape == (len(coords), 6) and attrs.dtype.kind == 'f'
            and np.isfinite(attrs).all(), 'INVALID_DECODER_ATTRIBUTES')
    require(np.abs(arrays['vertices']).max() <= 0.55, 'DECODER_BOUNDS_CHANGED')
    return arrays


def gltf_vertices(vertices):
    """Native Z-up -> glTF Y-up, same proper rotation as pinned to_glb."""
    import numpy as np
    output = np.asarray(vertices, dtype=np.float32).copy()
    output[:, 1] = vertices[:, 2]
    output[:, 2] = -vertices[:, 1]
    return output


def geometry_fingerprint(vertices, faces):
    """Position/triangle identity independent of UV-seam vertex duplication.

    Winding is retained using cyclic face rotations. Coordinates are float32,
    as serialized by glTF; no tolerance quantization hides changed geometry.
    """
    import numpy as np
    positions = np.asarray(vertices, dtype='<f4').copy()
    positions[positions == 0] = 0  # Treat signed zero identically.
    positions, inverse = np.unique(positions, axis=0, return_inverse=True)
    triangles = inverse[faces]
    smallest = triangles.argmin(axis=1)
    triangles = np.take_along_axis(triangles,
        (np.arange(3)[None, :] + smallest[:, None]) % 3, axis=1)
    order = np.lexsort((triangles[:, 2], triangles[:, 1], triangles[:, 0]))
    triangles = np.asarray(triangles[order], dtype='<u4')
    sha = hashlib.sha256()
    sha.update(positions.tobytes())
    sha.update(triangles.tobytes())
    return {'sha256': sha.hexdigest(), 'uniqueVertices': int(len(positions)),
            'triangles': int(len(triangles)), 'coordinateDtype': 'float32',
            'windingIncluded': True, 'quantized': False}


def geometry_report(vertices, faces):
    import numpy as np
    import trimesh
    validate_geometry(vertices, faces)
    mesh = trimesh.Trimesh(vertices=vertices, faces=faces, process=False)
    edges = np.sort(np.concatenate((faces[:, [0, 1]], faces[:, [1, 2]],
                                   faces[:, [2, 0]])), axis=1)
    _, counts = np.unique(edges, axis=0, return_counts=True)
    components = trimesh.graph.connected_components(mesh.face_adjacency,
        nodes=np.arange(len(faces)), min_len=1)
    return {'vertices': int(len(vertices)), 'faces': int(len(faces)),
        'faceComponents': len(components),
        'boundaryEdges': int(np.count_nonzero(counts == 1)),
        'nonManifoldEdges': int(np.count_nonzero(counts > 2)),
        'watertight': bool(mesh.is_watertight),
        'consistentWinding': bool(mesh.is_winding_consistent),
        'signedVolumeNormalized': float(mesh.volume),
        'boundsNormalized': mesh.bounds.tolist(),
        'geometryIdentity': geometry_fingerprint(vertices, faces),
        'wallThickness': 'NOT_MEASURED', 'sectionsReviewed': False,
        'slicerChecked': False, 'printReady': False, 'visualAccepted': False,
        'note': 'Closure does not prove filled cavities or manufacturing acceptance.'}


def export_neutral(vertices, faces, destination):
    import trimesh
    out = trimesh.Trimesh(vertices=gltf_vertices(vertices), faces=faces, process=False)
    out.visual = trimesh.visual.TextureVisuals(material=trimesh.visual.material.PBRMaterial(
        baseColorFactor=[160, 166, 172, 255], metallicFactor=0,
        roughnessFactor=0.65, doubleSided=False))
    out.export(str(destination), file_type='glb')


class CudaRemesh:
    """Only native geometry kernels and optional existing-volume texture bake."""
    def __init__(self, arrays, metadata):
        import torch
        self.torch = torch
        self.arrays = arrays
        self.metadata = metadata
        self.vertices = torch.from_numpy(arrays['vertices']).to('cuda').float().contiguous()
        self.faces = torch.from_numpy(arrays['faces']).to('cuda').int().contiguous()

    def geometry(self, variant, save_stage):
        import cumesh
        mesh = cumesh.CuMesh()
        mesh.init(self.vertices.clone(), self.faces.clone())
        # Match the pinned upstream preprocessing used by the .9 baseline.
        mesh.fill_holes(max_hole_perimeter=3e-2)
        vertices, faces = mesh.read()
        bvh = cumesh.cuBVH(vertices, faces)
        mesh.init(*cumesh.remeshing.remesh_narrow_band_dc(
            vertices, faces, center=self.torch.zeros(3, device='cuda'),
            scale=(1536 + 3 * variant['band']) / 1536, resolution=1536,
            band=variant['band'], project_back=variant['projectBack'],
            verbose=False, bvh=bvh))
        vertices, faces = mesh.read()
        save_stage('remeshed', vertices.detach().cpu().numpy(), faces.detach().cpu().numpy())
        mesh.simplify(variant['targetFaces'], verbose=False)
        vertices, faces = mesh.read()
        result = vertices.detach().cpu().numpy(), faces.detach().cpu().numpy()
        save_stage('simplified', *result)
        del mesh, bvh, vertices, faces
        self.torch.cuda.empty_cache()
        return result

    def texture(self, variant, destination):
        import o_voxel
        from worldifact_drtk_uv import h100_texture_bake
        with h100_texture_bake():
            textured = o_voxel.postprocess.to_glb(
                vertices=self.vertices.clone(), faces=self.faces.clone(),
                attr_volume=self.torch.from_numpy(self.arrays['attrs']).to('cuda'),
                coords=self.torch.from_numpy(self.arrays['coords']).to('cuda'),
                attr_layout={key: slice(*value) for key, value in self.metadata['layout'].items()},
                voxel_size=self.metadata['voxelSize'],
                aabb=[[-0.5, -0.5, -0.5], [0.5, 0.5, 0.5]],
                decimation_target=variant['targetFaces'], texture_size=8192,
                remesh=True, remesh_band=variant['band'], remesh_project=variant['projectBack'],
                verbose=False)
        textured.export(str(destination), extension_webp=False)
        identity = geometry_fingerprint(textured.vertices, textured.faces)
        del textured
        self.torch.cuda.empty_cache()
        return identity
