"""Read-only recovery of the one reviewed H100 experiment into encrypted ZIP parts.

No provider API, signed URL, object listing or storage mutation is used. Actual
object bytes are bounded and hashed; the native decoder and failed-stage
checkpoints remain recoverable. Only ciphertext and a curated, URL-free receipt
may be uploaded as Actions artifacts. Geometry screening never approves a print.
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import struct
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools/runpod_worker'))
from tools.runpod_h100_print.transfer import (
    EXPERIMENT_ID, FIXED_SCOPE, FIXED_JOB_ID, MANIFEST, STORAGE_BUCKET,
    validate_identity, configured_client,
)
from contracts import H100_PRINT_REVISION, fingerprint, validate_job
from tools.runpod_h100_print.prepare import effective_source_config, checked_review_binding, Refused as PreparationRefused

MIB = 1024 * 1024
PREFIX = f'jobs/{FIXED_SCOPE}/{FIXED_JOB_ID}/'
MAX_JSON = 262144
MAX_TOTAL = 2 * 1024**3
MAX_PART = 80 * MIB
PART_PLAINTEXT = MAX_PART - 16384
FORMAT = 'WORLDIFACT_H100_PRIVATE_ZIP_CHUNK_V1'
GPU_RESUME_MANIFEST = 'ops/RUNPOD_H100_PRINT_GPU_RESUME_20261017.json'
OUT = Path('h100-print-delivery')
SHA = re.compile(r'[a-f0-9]{64}')
CODE = re.compile(r'[A-Z0-9_]{1,100}')
APPROVALS = ('printReady', 'visualAccepted', 'supplierAccepted',
             'slicerVerified', 'physicalPrintVerified')
ARTIFACT_TYPES = {
    'raw/decoder.npz': 'application/octet-stream',
    'raw/original.glb': 'model/gltf-binary',
    'raw/engine.json': 'application/json',
    'raw/texture-evidence.json': 'application/json',
    'outputs/game.glb': 'model/gltf-binary',
    'outputs/source.blend': 'application/octet-stream',
    'outputs/scene-report.json': 'application/json',
    'outputs/qa.initial.json': 'application/json',
    'outputs/qa.json': 'application/json',
    'outputs/print-qa.json': 'application/json',
    **{f'outputs/{kind}_{view}.png': 'image/png'
       for kind in ('pbr', 'clay') for view in ('front', 'three_quarter', 'side', 'back')},
    'outputs/make.glb': 'model/gltf-binary',
    'outputs/make.stl': 'model/stl',
    'outputs/make.3mf': 'model/3mf',
    'outputs/make.blend': 'application/octet-stream',
}
MAKE = frozenset('outputs/make.' + extension for extension in ('glb', 'stl', '3mf', 'blend'))
BASE = frozenset(ARTIFACT_TYPES) - MAKE
# This tolerance covers float32 export rounding, not voxel shape repair. MAKE
# is compared with its measured post-repair bounds, never rescaled to the GAME.
MAKE_BOUNDS_TOLERANCE_MM = .01
RECEIPTS = (
    'astra-dispatch-claim.json', 'astra-response.json', 'astra-review-receipt.json', 'prepared-job.json',
    'astra-repair-dispatch-claim.json', 'astra-repair-response.json',
    'operator-run-claim.json', 'operator-endpoint.json', 'operator-dispatch-claim.json',
    'operator-provider-job.json', 'operator-execution.json', 'operator-cleanup.json',
    'claim.json', 'result.json',
)


class CollectionError(ValueError):
    """Constant error codes only; raw SDK errors never enter an artifact or log."""


def require(condition, code):
    if not condition:
        raise CollectionError(code)


def safe_error(error):
    value = str(error)
    return value if isinstance(error, (ValueError, PreparationRefused)) and CODE.fullmatch(value) else 'COLLECTION_VALIDATION_FAILED'


def missing(error):
    response = getattr(error, 'response', {})
    return (type(response) is dict
            and type(response.get('ResponseMetadata')) is dict
            and type(response.get('Error')) is dict
            and response['ResponseMetadata'].get('HTTPStatusCode') == 404
            and response['Error'].get('Code') in ('404', 'NotFound', 'NoSuchKey'))


def parse_json(raw):
    require(type(raw) is bytes and 1 <= len(raw) <= MAX_JSON, 'JSON_RECEIPT_SIZE_INVALID')
    try:
        value = json.loads(raw, parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except Exception:
        raise CollectionError('JSON_RECEIPT_INVALID') from None
    require(type(value) is dict, 'JSON_RECEIPT_INVALID')
    return value


def get_json(client, bucket, relative):
    require(relative in RECEIPTS or relative in {
        'checkpoints/' + name + '.json' for name in ARTIFACT_TYPES}, 'UNAPPROVED_RECEIPT')
    try:
        response = client.get_object(Bucket=bucket, Key=PREFIX + relative)
    except Exception as error:
        if missing(error):
            return None, None
        raise CollectionError('RECEIPT_READ_UNAVAILABLE') from None
    body = response.get('Body')
    require(body is not None, 'RECEIPT_BODY_MISSING')
    try:
        length = response.get('ContentLength')
        require(type(length) is int and 1 <= length <= MAX_JSON, 'JSON_RECEIPT_SIZE_INVALID')
        raw = body.read(MAX_JSON + 1)
        require(len(raw) == length, 'JSON_RECEIPT_LENGTH_CHANGED')
        return parse_json(raw), raw
    finally:
        body.close()


def check_artifact(value):
    require(type(value) is dict and set(value) == {'key', 'bytes', 'sha256', 'mime'},
            'ARTIFACT_FIELDS_INVALID')
    key = value['key']
    require(type(key) is str and key.startswith(PREFIX), 'ARTIFACT_JOB_SCOPE_CHANGED')
    relative = key[len(PREFIX):]
    require(relative in ARTIFACT_TYPES, 'ARTIFACT_PATH_NOT_APPROVED')
    limit = 1024 * MIB if relative == 'raw/decoder.npz' else 256 * MIB
    if relative.endswith('.json'):
        limit = MAX_JSON
    require(type(value['bytes']) is int and 1 <= value['bytes'] <= limit
            and type(value['sha256']) is str and SHA.fullmatch(value['sha256'])
            and value['mime'] == ARTIFACT_TYPES[relative], 'ARTIFACT_METADATA_INVALID')
    return relative


def unapproved_flags(value):
    if type(value) is dict:
        for key, item in value.items():
            if key in APPROVALS:
                require(item is False, 'FALSE_PHYSICAL_OR_VISUAL_APPROVAL')
            unapproved_flags(item)
    elif type(value) is list:
        for item in value:
            unapproved_flags(item)


def inspect_receipts(client, bucket, cfg, *, root=ROOT):
    """Historical claims bind recovery; their old TTL cannot dispatch new work."""
    try:
        checked_review_binding(cfg)
    except (ValueError, PreparationRefused) as error:
        raise CollectionError(safe_error(error)) from None
    _, sources = validate_identity(cfg)
    receipts, private = {}, {}
    for name in RECEIPTS:
        value, raw = get_json(client, bucket, name)
        if value is not None:
            receipts[name] = value
            private['receipts/' + name] = raw
    for name in ('astra-dispatch-claim.json', 'astra-repair-dispatch-claim.json', 'astra-review-receipt.json',
                 'operator-run-claim.json', 'operator-execution.json'):
        record = receipts.get(name)
        if record is not None:
            require(record.get('sourceManifestSha256') == cfg['sourceManifestSha256']
                    and record.get('reviewManifestSha256') == cfg['reviewManifestSha256']
                    and record.get('printProfile') == cfg['printProfile'], 'RECEIPT_REVIEW_BINDING_CHANGED')
    planner_resume = None
    if any(name in receipts for name in ('astra-repair-dispatch-claim.json', 'astra-repair-response.json')):
        from tools.runpod_h100_print.resume_planner import validate_resume_receipts
        raw_records = {name: private['receipts/' + name] for name in receipts}
        try:
            planner_resume = validate_resume_receipts(raw_records, cfg, root=root, allow_incomplete=True)
        except PreparationRefused as error:
            raise CollectionError(safe_error(error)) from None
    gpu_resume = None
    gpu_proofs = [receipts[name] for name in ('operator-run-claim.json', 'operator-execution.json') if name in receipts]
    if (any(proof.get('gpuResume') is not None for proof in gpu_proofs)
            or ((Path(root) / GPU_RESUME_MANIFEST).exists() and 'astra-repair-response.json' in receipts)):
        from tools.runpod_h100_print.resume_gpu import validate_gpu_resume_receipts
        raw_records = {name: private['receipts/' + name] for name in receipts}
        try:
            gpu_resume = validate_gpu_resume_receipts(raw_records, cfg, root=root)
        except PreparationRefused as error:
            raise CollectionError(safe_error(error)) from None
        require(type(planner_resume) is dict and planner_resume.get('repairStatus') == 'completed'
                and gpu_resume.get('plannerResponseId') == planner_resume.get('repairResponseId')
                and gpu_resume.get('plannerResumeActivationSha256') == planner_resume.get('activationSha256')
                and gpu_resume.get('astraCallsAdded') == 0, 'GPU_RESUME_PLANNER_PROVENANCE_CHANGED')
        for proof in gpu_proofs:
            require(proof.get('gpuResume') == gpu_resume and proof.get('plannerResume') == planner_resume,
                    'GPU_RESUME_OPERATOR_PROVENANCE_CHANGED')
            require(type(proof.get('githubRunId')) is str
                    and re.fullmatch(r'[1-9][0-9]{0,24}', proof['githubRunId'])
                    and proof['githubRunId'] != gpu_resume['priorExecutionRunId'], 'GPU_RESUME_OPERATOR_RUN_CHANGED')
        if len(gpu_proofs) == 2:
            require(gpu_proofs[0]['githubRunId'] == gpu_proofs[1]['githubRunId'], 'GPU_RESUME_OPERATOR_RUN_CHANGED')
    dispatch = receipts.get('operator-dispatch-claim.json')
    fp, job = None, None
    if dispatch is not None:
        try:
            job = dispatch['job']
            expiry = job['budget']['expiresAt']
            require(type(expiry) is int, 'DISPATCH_BUDGET_INVALID')
            validate_job(job, now_ms=expiry - 3600000 + 1)
            fp = fingerprint(job)
        except (KeyError, TypeError, ValueError):
            raise CollectionError('DISPATCH_ENVELOPE_INVALID') from None
        by_name = {item['name']: item for item in sources}
        require(job['revision'] == H100_PRINT_REVISION and job['scope'] == FIXED_SCOPE
                and job['jobId'] == FIXED_JOB_ID and job['plan']['subject'] == 'robot'
                and job['reference']['sha256'] == by_name['reference.png']['sha256']
                and job['mask']['sha256'] == by_name['mask.png']['sha256']
                and job['settings'] == cfg['settings'] and job['printProfile'] == cfg['printProfile']
                and dispatch.get('sourceManifestSha256') == cfg['sourceManifestSha256']
                and dispatch.get('reviewManifestSha256') == cfg['reviewManifestSha256']
                and dispatch.get('fingerprint') == fp, 'DISPATCH_SOURCE_BINDING_CHANGED')
        if gpu_resume is not None:
            # A failed worker may leave only checkpoints. Bind that dispatch to
            # the preserved plan too, before a successful final result exists.
            prepared = receipts['prepared-job.json']
            require({key: value for key, value in job.items() if key != 'budget'} ==
                    {key: value for key, value in prepared.items() if key != 'budget'},
                    'GPU_RESUME_DISPATCH_JOB_CHANGED')
    worker = receipts.get('claim.json')
    require(worker is None or (fp is not None and worker.get('revision') == H100_PRINT_REVISION
            and worker.get('fingerprint') == fp), 'WORKER_CLAIM_IDENTITY_CHANGED')
    artifacts, final_names, checkpoint_names = {}, set(), set()
    final = receipts.get('result.json')
    state = 'NOT_DISPATCHED' if fp is None else 'INCOMPLETE_CHECKPOINTS'
    issues = []

    def receipt_identity(value):
        require(worker is not None and value.get('revision') == H100_PRINT_REVISION
                and value.get('jobId') == FIXED_JOB_ID and value.get('fingerprint') == fp,
                'WORKER_RECEIPT_IDENTITY_CHANGED')

    def add(value):
        name = check_artifact(value)
        require(name not in artifacts or artifacts[name] == value, 'ARTIFACT_RECEIPTS_CONFLICT')
        artifacts[name] = dict(value)
        return name

    if final is not None:
        receipt_identity(final)
        state = final.get('state')
        require(state in ('REVIEW_REQUIRED', 'FAILED_RECONCILE'), 'FINAL_STATE_INVALID')
        unapproved_flags(final)
        require(final.get('printReady') is False and final.get('visualAccepted') is False,
                'FINAL_REVIEW_FLAGS_MISSING')
        declared = final.get('artifacts')
        require(type(declared) is list and len(declared) <= len(ARTIFACT_TYPES), 'ARTIFACT_LIST_INVALID')
        for artifact in declared:
            name = add(artifact)
            require(name not in final_names, 'DUPLICATE_FINAL_ARTIFACT')
            final_names.add(name)
        if state == 'REVIEW_REQUIRED':
            require(final.get('supplierAccepted') is False
                    and final.get('slicerVerified') is False and final.get('physicalPrintVerified') is False
                    and final.get('inferenceAttempts') == 1
                    and final.get('referenceSha256') == job['reference']['sha256']
                    and final.get('planner') == job['planner']
                    and final.get('printProfile') == job['printProfile']
                    and final.get('geometryEngine') == 'microsoft/TRELLIS.2-4B'
                    and type(final.get('makeArtifactsExported')) is bool
                    and final.get('makeStatus') in ('REFUSED', 'REVIEW_REQUIRED'),
                    'FINAL_PROVENANCE_INVALID')
            if planner_resume is not None:
                require(planner_resume['repairStatus'] == 'completed'
                        and final['planner']['responseId'] == planner_resume['repairResponseId']
                        and receipts.get('astra-review-receipt.json', {}).get('plannerResume') == planner_resume,
                        'FINAL_REPAIR_PLANNER_PROVENANCE_CHANGED')
            expected = BASE | MAKE if final['makeArtifactsExported'] else BASE
            if final_names != expected:
                issues.append('INCOMPLETE_SUCCESS_ARTIFACT_SET')
            if final['makeArtifactsExported'] and final['makeStatus'] != 'REVIEW_REQUIRED':
                issues.append('MAKE_STATUS_CONFLICT')
    # Read all finite checkpoint names even after a failed final receipt. A
    # completed upload can precede provider termination or result persistence.
    for name in sorted(ARTIFACT_TYPES):
        relative = 'checkpoints/' + name + '.json'
        saved, raw = get_json(client, bucket, relative)
        if saved is None:
            continue
        receipt_identity(saved)
        require(saved.get('state') == 'ARTIFACT_DURABLE', 'CHECKPOINT_STATE_INVALID')
        require(add(saved.get('artifact')) == name, 'CHECKPOINT_PATH_CHANGED')
        checkpoint_names.add(name)
        private['receipts/' + relative] = raw
    if state == 'REVIEW_REQUIRED' and checkpoint_names != final_names:
        issues.append('SUCCESS_CHECKPOINT_SET_MISMATCH')
    return {'state': state, 'fingerprint': fp, 'job': job, 'receipts': receipts,
            'artifacts': artifacts, 'privateReceipts': private, 'issues': issues,
            'checkpointCount': len(checkpoint_names), 'plannerResume': planner_resume, 'gpuResume': gpu_resume}


def download(client, bucket, spec, target):
    require(not target.exists() and not target.is_symlink(), 'LOCAL_OUTPUT_ALREADY_EXISTS')
    try:
        response = client.get_object(Bucket=bucket, Key=spec['key'])
    except Exception:
        raise CollectionError('ARTIFACT_READ_UNAVAILABLE') from None
    body = response.get('Body')
    require(body is not None, 'ARTIFACT_BODY_MISSING')
    try:
        require(response.get('ContentLength') == spec['bytes']
                and response.get('Metadata', {}).get('sha256') == spec['sha256']
                and response.get('ContentType') == spec['mime'], 'ARTIFACT_GET_METADATA_CHANGED')
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        count, digest = 0, hashlib.sha256()
        descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, 'wb') as stream:
            while True:
                chunk = body.read(min(MIB, spec['bytes'] - count + 1))
                if not chunk:
                    break
                count += len(chunk)
                require(count <= spec['bytes'], 'ARTIFACT_LENGTH_CHANGED')
                digest.update(chunk)
                stream.write(chunk)
            stream.flush()
            os.fsync(stream.fileno())
        require(count == spec['bytes'] and digest.hexdigest() == spec['sha256'],
                'ARTIFACT_BYTES_CHANGED')
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    finally:
        body.close()


def glb_header(path):
    """Reject external/data resources and oversized layouts before any importer."""
    with path.open('rb') as stream:
        header = stream.read(20)
        require(len(header) == 20, 'GLB_HEADER_INVALID')
        magic, version, total, size, kind = struct.unpack('<4sIIII', header)
        require(magic == b'glTF' and version == 2 and total == path.stat().st_size
                and kind == 0x4E4F534A and 0 < size <= 4 * MIB and size % 4 == 0,
                'GLB_HEADER_INVALID')
        try:
            doc = json.loads(stream.read(size))
        except Exception:
            raise CollectionError('GLB_JSON_INVALID') from None
        binary_header = stream.read(8)
        require(len(binary_header) == 8, 'GLB_BINARY_INVALID')
        length, kind = struct.unpack('<II', binary_header)
        require(kind == 0x004E4942 and length % 4 == 0 and stream.tell() + length == total,
                'GLB_BINARY_INVALID')
    require(type(doc) is dict and doc.get('asset', {}).get('version') == '2.0', 'GLB_ASSET_INVALID')
    require(type(doc.get('buffers')) is list and len(doc['buffers']) == 1
            and 0 <= length - doc['buffers'][0].get('byteLength', -1) <= 3, 'GLB_BUFFER_INVALID')
    for value in doc.get('buffers', []) + doc.get('images', []):
        require(type(value) is dict and 'uri' not in value, 'GLB_EXTERNAL_RESOURCE_REFUSED')
    for field, count in (('meshes', 4096), ('nodes', 16384), ('accessors', 16384), ('bufferViews', 16384)):
        require(type(doc.get(field)) is list and 1 <= len(doc[field]) <= count, 'GLB_LAYOUT_INVALID')
    accessor_count = 0
    for value in doc['accessors']:
        require(type(value) is dict and type(value.get('count')) is int
                and 0 <= value['count'] <= 6_000_000 and 'sparse' not in value,
                'GLB_ACCESSOR_LIMIT')
        accessor_count += value['count']
    require(accessor_count <= 32_000_000, 'GLB_ACCESSOR_LIMIT')
    for value in doc['bufferViews']:
        require(type(value) is dict and value.get('buffer') == 0
                and type(value.get('byteOffset', 0)) is int and value.get('byteOffset', 0) >= 0
                and type(value.get('byteLength')) is int and value['byteLength'] >= 1
                and value.get('byteOffset', 0) + value['byteLength'] <= doc['buffers'][0]['byteLength'],
                'GLB_BUFFER_RANGE_INVALID')
    return doc


def inspect_glb(path, *, textured, height_mm):
    import numpy as np
    import trimesh
    doc = glb_header(path)
    try:
        scene = trimesh.load_scene(path, file_type='glb', allow_remote=False,
                                   resolver={}, process=False, skip_materials=True, ignore_broken=False)
        vertices, triangles = 0, 0
        require(1 <= len(scene.geometry) <= 4096, 'GLB_GEOMETRY_MISSING')
        for mesh in scene.geometry.values():
            v, f = np.asarray(mesh.vertices), np.asarray(mesh.faces)
            require(v.ndim == 2 and v.shape[1] == 3 and len(v) >= 3
                    and f.ndim == 2 and f.shape[1] == 3 and len(f) >= 1
                    and f.dtype.kind in 'iu' and np.isfinite(v).all()
                    and f.min() >= 0 and f.max() < len(v), 'GLB_GEOMETRY_INVALID')
            vertices += len(v)
            triangles += len(f)
        require(4 <= triangles <= 2_000_000 and vertices <= 6_000_000,
                'GLB_GEOMETRY_LIMIT')
        bounds = np.asarray(scene.bounds)
        require(bounds.shape == (2, 3) and np.isfinite(bounds).all()
                and np.all(bounds[1] - bounds[0] > 1e-9), 'GLB_SPATIAL_EXTENT_INVALID')
        result = {'vertices': vertices, 'triangles': triangles,
                  'boundsNativeUnits': bounds.tolist(), 'geometryBytesDecoded': True}
        if height_mm is not None:
            dimensions = (bounds[1] - bounds[0]) * 1000
            require(math.isclose(float(dimensions.max()), height_mm, abs_tol=.1), 'GLB_PHYSICAL_SCALE_CHANGED')
            result['dimensionsMm'] = dimensions.tolist()
    finally:
        if 'scene' in locals():
            del scene
    if textured:
        from engine import inspect_glb_textures
        from PIL import Image, ImageStat
        result['textures'] = inspect_glb_textures(path, expected_size=8192)
        pixel_evidence = []
        with path.open('rb') as stream:
            header = stream.read(20)
            binary_start = 28 + struct.unpack('<4sIIII', header)[3]
            for image in result['textures']['images']:
                if 'baseColor' not in image['roles']:
                    continue
                view = doc['bufferViews'][doc['images'][image['imageIndex']]['bufferView']]
                stream.seek(binary_start + view.get('byteOffset', 0))
                with Image.open(io.BytesIO(stream.read(view['byteLength']))) as decoded:
                    decoded.load()
                    statistics = ImageStat.Stat(decoded.convert('RGB'))
                    pixel_evidence.append({'imageIndex': image['imageIndex'],
                                           'channelStddev': statistics.stddev, 'pixelsDecoded': True})
        require(pixel_evidence and max(max(item['channelStddev']) for item in pixel_evidence) > 1.0,
                'BASE_COLOR_TEXTURE_HAS_NO_PIXEL_VARIATION')
        result['baseColorPixelEvidence'] = pixel_evidence
    return result


def inspect_png(path, dimensions=None):
    from PIL import Image, ImageStat
    with Image.open(path) as image:
        require(image.format == 'PNG' and getattr(image, 'n_frames', 1) == 1
                and image.width * image.height <= 16_000_000, 'PNG_FORMAT_INVALID')
        if dimensions is not None:
            require(image.size == dimensions, 'PNG_DIMENSIONS_CHANGED')
        image.load()
        rgb = image.convert('RGB')
        statistics = ImageStat.Stat(rgb)
        require(max(statistics.stddev) > 1.0, 'RENDER_HAS_NO_PIXEL_VARIATION')
        return {'width': image.width, 'height': image.height,
                'channelStddev': statistics.stddev, 'pixelsDecoded': True}


def inspect_decoder(path):
    """Read bounded NPZ/NPY headers; never unpickle or allocate native tensors."""
    import numpy as np
    expected = {'vertices.npy', 'faces.npy', 'coords.npy', 'attrs.npy'}
    result = {}
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        require(set(names) == expected and len(names) == len(expected), 'DECODER_ARRAY_SET_CHANGED')
        require(sum(info.file_size for info in archive.infolist()) <= 8 * 1024**3,
                'DECODER_UNCOMPRESSED_SIZE_LIMIT')
        for name in sorted(names):
            info = archive.getinfo(name)
            with archive.open(name) as stream:
                version = np.lib.format.read_magic(stream)
                require(version in ((1, 0), (2, 0)), 'DECODER_HEADER_VERSION_INVALID')
                reader = (np.lib.format.read_array_header_1_0 if version == (1, 0)
                          else np.lib.format.read_array_header_2_0)
                shape, _, dtype = reader(stream)
                require(not dtype.hasobject and len(shape) == 2 and 1 <= shape[0] <= 100_000_000
                        and 1 <= shape[1] <= 64 and stream.tell() + math.prod(shape) * dtype.itemsize == info.file_size,
                        'DECODER_ARRAY_HEADER_INVALID')
                if name in ('vertices.npy', 'faces.npy', 'coords.npy'):
                    require(shape[1] == 3, 'DECODER_ARRAY_SHAPE_INVALID')
                require(dtype.kind in ('iu' if name in ('faces.npy', 'coords.npy') else 'f'),
                        'DECODER_ARRAY_DTYPE_INVALID')
                result[name[:-4]] = {'shape': list(shape), 'dtype': str(dtype)}
    return {'arrays': result, 'nativeTensorValuesRevalidated': False, 'pickleAllowed': False}


def inspect_stl(path, height_mm):
    import numpy as np
    with path.open('rb') as stream:
        header = stream.read(84)
        require(len(header) == 84, 'STL_HEADER_INVALID')
        count = struct.unpack('<I', header[80:])[0]
        require(4 <= count <= 2_000_000 and path.stat().st_size == 84 + count * 50,
                'STL_TRIANGLE_LENGTH_INVALID')
        dtype = np.dtype([('normal', '<f4', (3,)), ('vertices', '<f4', (3, 3)), ('attribute', '<u2')])
        low, high = np.full(3, np.inf), np.full(3, -np.inf)
        for start in range(0, count, 32768):
            raw = stream.read(min(32768, count - start) * 50)
            values = np.frombuffer(raw, dtype=dtype)
            points = values['vertices'].reshape(-1, 3)
            require(np.isfinite(points).all() and np.isfinite(values['normal']).all(), 'STL_NONFINITE_GEOMETRY')
            low = np.minimum(low, points.min(axis=0))
            high = np.maximum(high, points.max(axis=0))
        dimensions = high - low
        require(np.all(dimensions > 0)
                and (height_mm is None or math.isclose(float(dimensions.max()), height_mm, abs_tol=.1)),
                'STL_PHYSICAL_SCALE_CHANGED')
        return {'triangles': count, 'dimensionsMm': dimensions.tolist(),
                'boundsMm': [low.tolist(), high.tolist()], 'boundsCoordinateSystem': 'BLENDER_Z_UP',
                'unitInterpretation': 'MILLIMETER_COORDINATES; STL_HAS_NO_UNIT_FIELD'}


def inspect_3mf(path, height_mm):
    namespace = '{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}'

    class BoundedXml:
        def __init__(self, stream):
            self.stream, self.total, self.tail = stream, 0, b''

        def read(self, count=-1):
            value = self.stream.read(min(count if count >= 0 else MIB, MIB))
            self.total += len(value)
            require(self.total <= 512 * MIB and b'<!' not in self.tail + value,
                    'THREEMF_XML_LIMIT_OR_DECLARATION')
            self.tail = value[-1:]
            return value

    with zipfile.ZipFile(path) as archive:
        require(set(archive.namelist()) == {'[Content_Types].xml', '_rels/.rels', '3D/3dmodel.model'}
                and len(archive.namelist()) == 3, 'THREEMF_CONTAINER_CHANGED')
        require(sum(item.file_size for item in archive.infolist()) <= 512 * MIB,
                'THREEMF_UNCOMPRESSED_LIMIT')
        vertices, triangles, objects, roots, instances = 0, 0, 0, 0, 0
        low, high, stack = [math.inf] * 3, [-math.inf] * 3, []
        with archive.open('3D/3dmodel.model') as raw:
            for event, element in ET.iterparse(BoundedXml(raw), events=('start', 'end')):
                if event == 'start':
                    stack.append(element)
                    if len(stack) == 1:
                        roots += 1
                        require(element.tag == namespace + 'model' and element.get('unit') == 'millimeter',
                                'THREEMF_UNIT_CHANGED')
                    if element.tag == namespace + 'object':
                        objects += 1
                        require(element.get('id') == '1' and element.get('type') == 'model',
                                'THREEMF_OBJECT_CHANGED')
                    continue
                if element.tag == namespace + 'vertex':
                    point = [float(element.attrib[key]) for key in ('x', 'y', 'z')]
                    require(all(math.isfinite(value) for value in point), 'THREEMF_NONFINITE_GEOMETRY')
                    vertices += 1
                    require(vertices <= 6_000_000, 'THREEMF_GEOMETRY_LIMIT')
                    low = [min(a, b) for a, b in zip(low, point)]
                    high = [max(a, b) for a, b in zip(high, point)]
                elif element.tag == namespace + 'triangle':
                    indices = [int(element.attrib[key]) for key in ('v1', 'v2', 'v3')]
                    require(min(indices) >= 0 and max(indices) < vertices, 'THREEMF_INDEX_INVALID')
                    triangles += 1
                    require(triangles <= 2_000_000, 'THREEMF_GEOMETRY_LIMIT')
                elif element.tag == namespace + 'item':
                    instances += 1
                    require(element.get('objectid') == '1' and 'transform' not in element.attrib,
                            'THREEMF_BUILD_TRANSFORM_CHANGED')
                stack.pop()
                element.clear()
                if stack:
                    stack[-1].remove(element)
        dimensions = [b - a for a, b in zip(low, high)]
        require(roots == 1 and objects == 1 and instances == 1 and triangles >= 4 and min(dimensions) > 0
                and (height_mm is None or math.isclose(max(dimensions), height_mm, abs_tol=.1)),
                'THREEMF_GEOMETRY_OR_SCALE_CHANGED')
        return {'vertices': vertices, 'triangles': triangles, 'dimensionsMm': dimensions,
                'boundsMm': [low, high], 'boundsCoordinateSystem': 'BLENDER_Z_UP', 'units': 'millimeter'}


def validate_file(path, relative, cfg):
    height = cfg['printProfile']['heightMm']
    if relative.endswith('.glb'):
        result = inspect_glb(path, textured=relative != 'outputs/make.glb',
                             height_mm=height if relative == 'outputs/game.glb' else None)
        if relative == 'outputs/make.glb':
            # Physical units and axis convention are fixed by the dedicated
            # exporter. The raw native GLB does not inherit this scale claim.
            bounds = [[value * 1000 for value in row] for row in result['boundsNativeUnits']]
            result.update(boundsMm=bounds, boundsCoordinateSystem='GLTF_Y_UP',
                          dimensionsMm=[b - a for a, b in zip(*bounds)])
        return result
    if relative.endswith('.png'):
        if relative.startswith('source/'):
            name = relative.split('/', 1)[1]
            spec = next(item for item in cfg['images'] if item['name'] == name)
            return inspect_png(path, (spec['width'], spec['height']))
        return inspect_png(path, (768, 960))
    if relative.endswith('.npz'):
        return inspect_decoder(path)
    if relative.endswith('.stl'):
        return inspect_stl(path, None)
    if relative.endswith('.3mf'):
        return inspect_3mf(path, None)
    if relative.endswith('.json'):
        report = parse_json(path.read_bytes())
        unapproved_flags(report)
        if relative.startswith('outputs/'):
            require(all(report.get(flag) is False for flag in APPROVALS), 'QA_REVIEW_FLAGS_MISSING')
        elif relative == 'raw/engine.json':
            require(report.get('printReady') is False and report.get('visualAccepted') is False,
                    'ENGINE_REVIEW_FLAGS_MISSING')
        return {'jsonDecoded': True, 'automaticApproval': False}
    require(relative.endswith('.blend'), 'UNAPPROVED_LOCAL_FILE')
    return {'blenderFileBytesVerified': True, 'blenderFileOpened': False}


def make_geometry_evidence(evidence, make_geometry, height_mm):
    """Compare decoded MAKE formats with the measured candidate in Blender Z-up.

    Repair may legitimately move bounds away from the original GAME height.
    The fixed 0.01 mm tolerance only reconciles serialization precision; it is
    not a tolerance for repair or a claim about manufacturing accuracy.
    """
    import numpy as np

    def bounds(value, code):
        require(type(value) is list and len(value) == 2
                and all(type(row) is list and len(row) == 3 for row in value)
                and all(type(item) in (int, float) and math.isfinite(item)
                        for row in value for item in row), code)
        measured = np.asarray(value, dtype=np.float64)
        require(np.all(measured[1] > measured[0]), code)
        return measured

    require(type(make_geometry) is dict and type(height_mm) in (int, float)
            and math.isfinite(height_mm) and height_mm > 0, 'MAKE_BOUNDS_REPORT_INVALID')
    expected = bounds(make_geometry.get('boundsMm'), 'MAKE_BOUNDS_REPORT_INVALID')
    dimensions = make_geometry.get('dimensionsMm')
    require(type(dimensions) is list and len(dimensions) == 3
            and all(type(value) in (int, float) and math.isfinite(value) and value > 0 for value in dimensions)
            and np.allclose(dimensions, expected[1] - expected[0], rtol=0,
                            atol=MAKE_BOUNDS_TOLERANCE_MM), 'MAKE_BOUNDS_REPORT_INVALID')
    formats = {}
    for extension, code in (('glb', 'MAKE_GLB_BOUNDS_CHANGED'), ('stl', 'MAKE_STL_BOUNDS_CHANGED'),
                            ('3mf', 'MAKE_THREEMF_BOUNDS_CHANGED')):
        record = evidence.get('outputs/make.' + extension)
        require(type(record) is dict, 'MAKE_DECODED_BOUNDS_MISSING')
        if extension == 'glb':
            native = bounds(record.get('boundsNativeUnits'), code) * 1000
            # glTF Y-up (x,y,z) -> Blender Z-up (x,-z,y). A negative
            # axis swaps its lower/upper endpoints as well as its sign.
            measured = np.array([[native[0, 0], -native[1, 2], native[0, 1]],
                                 [native[1, 0], -native[0, 2], native[1, 1]]])
        else:
            measured = bounds(record.get('boundsMm'), code)
        deviation = float(np.max(np.abs(measured - expected)))
        require(deviation <= MAKE_BOUNDS_TOLERANCE_MM, code)
        actual_dimensions = measured[1] - measured[0]
        formats[extension] = {'boundsMm': measured.tolist(), 'dimensionsMm': actual_dimensions.tolist(),
            'heightMm': float(actual_dimensions[2]), 'targetHeightDeviationMm': float(actual_dimensions[2] - height_mm),
            'maxBoundsDeviationFromQaMm': deviation}
    maximum_difference = float(np.max(np.ptp(
        np.asarray([item['boundsMm'] for item in formats.values()]), axis=0)))
    require(maximum_difference <= MAKE_BOUNDS_TOLERANCE_MM, 'MAKE_FORMAT_BOUNDS_DIFFER')
    return {'boundsCoordinateSystem': 'BLENDER_Z_UP', 'gltfAxisConversion': 'x,y,z -> x,-z,y',
            'boundsSerializationToleranceMm': MAKE_BOUNDS_TOLERANCE_MM,
            'boundsMatchMakeGeometry': True, 'consistentAcrossFormats': True,
            'maximumFormatBoundsDifferenceMm': maximum_difference,
            'targetHeightMm': height_mm, 'targetHeightIsGameScaleBeforeRepair': True,
            'formats': formats, 'manufacturingAccuracyVerified': False}


def cross_check(paths, evidence, inspection, cfg):
    """Bindings across decoded files; no visual/slicer/supplier acceptance."""
    problems = []

    def check(condition, code):
        if not condition:
            problems.append(code)

    def report(name):
        return parse_json(paths[name].read_bytes()) if name in paths else None

    engine = report('raw/engine.json')
    texture = report('raw/texture-evidence.json')
    qa = report('outputs/qa.json')
    print_qa = report('outputs/print-qa.json')
    job, final = inspection['job'], inspection['receipts'].get('result.json')
    if engine is not None and job is not None:
        check(engine.get('geometryEngine') == 'microsoft/TRELLIS.2-4B'
              and engine.get('sourceSha256') == job['reference']['sha256']
              and engine.get('maskSha256') == job['mask']['sha256']
              and engine.get('settings') == cfg['settings'], 'ENGINE_SOURCE_BINDING_CHANGED')
        if 'raw/decoder.npz' in paths:
            check(engine.get('decoderSha256') == inspection['artifacts']['raw/decoder.npz']['sha256'],
                  'NATIVE_DECODER_BINDING_CHANGED')
        gpu = engine.get('gpu', {})
        check(type(gpu) is dict and type(gpu.get('name')) is str
              and re.search(r'\bH100\b', gpu['name']) is not None
              and gpu.get('computeCapability') == [9, 0]
              and type(gpu.get('vramBytes')) is int and gpu['vramBytes'] >= 75_000_000_000
              and gpu.get('kernelPreflight', {}).get('status') == 'PASS'
              and gpu.get('source') == 'CUDA_RUNTIME_QUERY'
              and re.fullmatch(r'ghcr.io/teslaeco/worldifact-runpod3d@sha256:[a-f0-9]{64}',
                               str(gpu.get('configuredImage', ''))) is not None,
              'H100_RUNTIME_EVIDENCE_INVALID')
        if final is not None and final.get('state') == 'REVIEW_REQUIRED':
            check(final.get('gpuEvidence') == gpu, 'FINAL_GPU_EVIDENCE_CHANGED')
    if texture is not None and 'raw/original.glb' in evidence:
        decoded = evidence['raw/original.glb'].get('textures', {})
        check(texture.get('glbSha256') == decoded.get('glbSha256')
              and texture.get('images') == decoded.get('images')
              and texture.get('atlasResizedAfterBake') is False
              and texture.get('observed8KDetailClaimed') is False
              and texture.get('geometry8KClaimed') is False
              and texture.get('detailOrigin') == 'NATIVE_DECODER_PBR_VOLUME_BAKED_TO_UV_ATLAS',
              'NATIVE_TEXTURE_EVIDENCE_CHANGED')
        if final is not None and final.get('state') == 'REVIEW_REQUIRED':
            check(final.get('textureEvidence') == texture, 'FINAL_NATIVE_TEXTURE_EVIDENCE_CHANGED')
    if final is not None and final.get('state') == 'REVIEW_REQUIRED' and 'outputs/game.glb' in evidence:
        check(final.get('gameTextureEvidence') == evidence['outputs/game.glb'].get('textures'),
              'FINAL_GAME_TEXTURE_EVIDENCE_CHANGED')
    if qa is not None:
        check(qa.get('renderStatus') == 'COMPLETE', 'RENDERS_INCOMPLETE')
        for name in sorted(BASE):
            if name.endswith('.png') and name in paths:
                view = Path(name).stem
                record = qa.get('views', {}).get(view, {})
                artifact = inspection['artifacts'][name]
                check(record.get('sha256') == artifact['sha256'] and record.get('bytes') == artifact['bytes'],
                      'RENDER_QA_BINDING_CHANGED')
        for view in ('front', 'three_quarter', 'side', 'back'):
            names = [f'outputs/{kind}_{view}.png' for kind in ('pbr', 'clay')]
            if all(name in paths for name in names):
                check(inspection['artifacts'][names[0]]['sha256'] != inspection['artifacts'][names[1]]['sha256'],
                      'PBR_AND_CLAY_PIXELS_IDENTICAL')
    if print_qa is not None:
        present = MAKE & set(paths)
        exported = print_qa.get('makeArtifactsExported')
        check(type(exported) is bool and print_qa.get('status') in ('REFUSED', 'REVIEW_REQUIRED'),
              'MAKE_REPORT_INVALID')
        check((exported is True and present == MAKE and print_qa.get('status') == 'REVIEW_REQUIRED')
              or (exported is False and not present), 'MAKE_EXPORT_SET_INCOMPLETE')
        if exported is True:
            records = print_qa.get('files', [])
            check(type(records) is list and len(records) == 4, 'MAKE_FILE_RECEIPTS_MISSING')
            if type(records) is list:
                for record in records:
                    name = 'outputs/' + str(record.get('filename', ''))
                    artifact = inspection['artifacts'].get(name, {})
                    check(name in MAKE and record.get('sha256') == artifact.get('sha256')
                          and record.get('bytes') == artifact.get('bytes'), 'MAKE_FILE_BINDING_CHANGED')
            counts = [evidence[name].get('triangles') for name in MAKE
                      if name in evidence and name.endswith(('.glb', '.stl', '.3mf'))]
            check(len(counts) == 3 and len(set(counts)) == 1, 'MAKE_TRIANGLE_COUNTS_DIFFER')
            check(print_qa.get('makeGeometry', {}).get('topologyPassed') is True,
                  'MAKE_TOPOLOGY_SCREEN_NOT_PASSED')
            try:
                measured = make_geometry_evidence(evidence, print_qa.get('makeGeometry'),
                                                   cfg['printProfile']['heightMm'])
            except CollectionError as error:
                problems.append(safe_error(error))
            else:
                evidence.setdefault('outputs/print-qa.json', {})['makeGeometryValidation'] = measured
        if final is not None and final.get('state') == 'REVIEW_REQUIRED':
            check(final.get('makeArtifactsExported') == exported
                  and final.get('makeStatus') == print_qa.get('status'), 'FINAL_MAKE_STATUS_CHANGED')
    return sorted(set(problems))


def seal_archive(archive, public_key, destination, *, part_size=PART_PLAINTEXT):
    require(type(part_size) is int and 1 <= part_size <= PART_PLAINTEXT, 'ENCRYPTION_PART_LIMIT')
    require(archive.is_file() and not archive.is_symlink() and archive.stat().st_size <= MAX_TOTAL + 16 * MIB,
            'ARCHIVE_SIZE_LIMIT')
    destination.mkdir(mode=0o700, exist_ok=False)
    size, parts, archive_hash = archive.stat().st_size, [], hashlib.sha256()
    with archive.open('rb') as stream:
        while stream.tell() < size:
            start, digest = stream.tell(), hashlib.sha256()
            length = min(part_size, size - start)
            remaining = length
            while remaining:
                chunk = stream.read(min(MIB, remaining))
                require(bool(chunk), 'ARCHIVE_LENGTH_CHANGED')
                archive_hash.update(chunk)
                digest.update(chunk)
                remaining -= len(chunk)
            parts.append((start, length, digest.hexdigest()))
    archive_sha = archive_hash.hexdigest()
    recipient = hashlib.sha256(public_key.public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()
    files = []
    with archive.open('rb') as stream:
        for index, (start, length, checksum) in enumerate(parts):
            secret, nonce = os.urandom(32), os.urandom(12)
            wrapped = public_key.encrypt(secret, padding.OAEP(
                mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=FORMAT.encode()))
            header = {'format': FORMAT, 'id': EXPERIMENT_ID, 'scope': FIXED_SCOPE, 'jobId': FIXED_JOB_ID,
                      'recipientSha256': recipient, 'archiveSha256': archive_sha, 'archiveBytes': size,
                      'chunkIndex': index, 'chunkCount': len(parts), 'offset': start, 'bytes': length,
                      'sha256': checksum, 'nonce': nonce.hex(), 'wrappedKey': wrapped.hex()}
            aad = json.dumps(header, sort_keys=True, separators=(',', ':')).encode()
            require(len(aad) <= 8192, 'ENCRYPTION_HEADER_LIMIT')
            encryptor = Cipher(algorithms.AES(secret), modes.GCM(nonce)).encryptor()
            encryptor.authenticate_additional_data(aad)
            name = f'delivery.part-{index:04d}.sealed'
            target = destination / name
            descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            digest, remaining = hashlib.sha256(), length
            with os.fdopen(descriptor, 'wb') as output:
                output.write(struct.pack('>I', len(aad)))
                output.write(aad)
                stream.seek(start)
                while remaining:
                    chunk = stream.read(min(MIB, remaining))
                    require(bool(chunk), 'ARCHIVE_LENGTH_CHANGED')
                    digest.update(chunk)
                    output.write(encryptor.update(chunk))
                    remaining -= len(chunk)
                require(digest.hexdigest() == checksum, 'ARCHIVE_BYTES_CHANGED')
                output.write(encryptor.finalize())
                output.write(encryptor.tag)
            require(target.stat().st_size <= MAX_PART, 'SEALED_PART_SIZE_LIMIT')
            with target.open('rb') as encrypted:
                encrypted_sha = hashlib.file_digest(encrypted, 'sha256').hexdigest()
            files.append({'file': name, 'index': index, 'offset': start, 'plaintextBytes': length,
                          'plaintextSha256': checksum, 'bytes': target.stat().st_size, 'sha256': encrypted_sha})
    return {'format': FORMAT, 'recipientSha256': recipient,
            'archive': {'format': 'ZIP', 'bytes': size, 'sha256': archive_sha}, 'chunks': files}


def collect(client, bucket, cfg, destination=OUT, *, root=ROOT):
    public_key, sources = validate_identity(cfg)
    require(bucket == STORAGE_BUCKET, 'STORAGE_BUCKET_CHANGED')
    inspection = inspect_receipts(client, bucket, cfg, root=root)
    specs = dict(inspection['artifacts'])
    for source in sources:
        specs['source/' + source['name']] = {
            'key': PREFIX + source['name'], 'bytes': source['bytes'],
            'sha256': source['sha256'], 'mime': 'image/png'}
    total = sum(spec['bytes'] for spec in specs.values())
    receipt_bytes = sum(len(raw) for raw in inspection['privateReceipts'].values())
    require(total + receipt_bytes <= MAX_TOTAL - 2 * MIB, 'DELIVERY_TOTAL_SIZE_LIMIT')
    paths, verified, evidence, failures = {}, [], {}, []
    with tempfile.TemporaryDirectory(prefix='worldifact-h100-private-') as directory:
        private = Path(directory)
        for name, spec in sorted(specs.items()):
            target = private / name
            try:
                download(client, bucket, spec, target)
            except Exception as error:
                failures.append({'file': name, 'phase': 'BYTES', 'reason': safe_error(error)})
                continue
            paths[name] = target
            verified.append({'file': name, 'bytes': spec['bytes'], 'sha256': spec['sha256']})
            try:
                evidence[name] = validate_file(target, name, cfg)
            except Exception as error:
                failures.append({'file': name, 'phase': 'QUALITY', 'reason': safe_error(error)})
        try:
            binding_issues = cross_check(paths, evidence, inspection, cfg)
        except Exception as error:
            binding_issues = [safe_error(error)]
        issues = sorted(set(inspection['issues'] + binding_issues))
        complete = inspection['state'] == 'REVIEW_REQUIRED' and not failures and not issues
        names = set(paths) & set(ARTIFACT_TYPES)
        report = {
            'id': EXPERIMENT_ID, 'scope': FIXED_SCOPE, 'jobId': FIXED_JOB_ID,
            'sourceManifestSha256': cfg['sourceManifestSha256'], 'reviewManifestSha256': cfg['reviewManifestSha256'],
            'printProfile': cfg['printProfile'],
            'revision': H100_PRINT_REVISION, 'workerState': inspection['state'],
            'fingerprint': inspection['fingerprint'], 'checkpointCount': inspection['checkpointCount'],
            'status': 'BYTES_VERIFIED_REVIEW_REQUIRED' if complete else 'PARTIAL_OR_FAILED_REVIEW_REQUIRED',
            'completeArtifactSet': complete, 'artifactCount': len(names),
            'recoveredNativeDecoder': 'raw/decoder.npz' in names,
            'recoveredSourceImageCount': sum(name.startswith('source/') for name in paths),
            'missingBaseArtifacts': sorted(BASE - names), 'files': verified,
            'qualityEvidence': evidence, 'failures': failures, 'bindingIssues': issues,
            'printReady': False, 'visualAccepted': False, 'supplierAccepted': False,
            'slicerVerified': False, 'physicalPrintVerified': False, 'publicationApproved': False,
            'observed8KDetailClaimed': False, 'geometry8KClaimed': False,
            'gpuRequests': 0, 'astraRequests': 0, 'storageWrites': 0,
        }
        if inspection['plannerResume'] is not None:
            report['plannerResume'] = inspection['plannerResume']
        if inspection['gpuResume'] is not None:
            report['gpuResume'] = inspection['gpuResume']
        for name, raw in inspection['privateReceipts'].items():
            target = private / name
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            target.write_bytes(raw)
            paths[name] = target
        # JSON receipts and prompts remain encrypted inside the archive. The
        # outside report consists only of fixed fields, hashes and numeric QA.
        inner_report = private / 'delivery-report.json'
        inner_report.write_text(json.dumps(report, sort_keys=True, allow_nan=False) + '\n')
        paths['delivery-report.json'] = inner_report
        archive = private / 'delivery.zip'
        with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_STORED, allowZip64=True) as bundle:
            for name, path in sorted(paths.items()):
                require(path.is_file() and not path.is_symlink()
                        and not name.startswith('/') and '..' not in Path(name).parts,
                        'PRIVATE_ARCHIVE_PATH_INVALID')
                bundle.write(path, arcname=name)
        sealed = seal_archive(archive, public_key, destination)
        public_report = {**report, **sealed, 'archiveMemberCount': len(paths)}
        descriptor = os.open(destination / 'manifest.json', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, 'w') as stream:
            json.dump(public_report, stream, indent=2, allow_nan=False)
            stream.write('\n')
    return public_report


def main():
    try:
        cfg = effective_source_config(MANIFEST, allow_expired=True)
        validate_identity(cfg)
        client = configured_client(os.environ)
        report = collect(client, os.environ.get('ARTIFACT_BUCKET'), cfg)
        print(json.dumps({key: report[key] for key in (
            'status', 'artifactCount', 'checkpointCount', 'completeArtifactSet',
            'recoveredNativeDecoder', 'gpuRequests', 'astraRequests', 'storageWrites')}))
        return 0
    except Exception as error:
        print('H100_COLLECTION_FAILED:' + safe_error(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
