"""Owner-authorized corrected reconstruction; never automatic print acceptance.

One immutable job and one claim, exact visually inspected inputs, native kernel
probe before inference, durable raw mesh before UV export, no automatic retry.
"""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time

from contracts import Rejected
from storage import S3Store, digest, validate_glb
from engine import (NativeEngine, prepare, h100_gpu_evidence, h100_native_kernel_probe,
                    inspect_glb_textures, resolution_evidence, blender,
                    H100_EXPORT_CHECKPOINTS)
from multiview_candidate import VIEWS
from front_print_candidate import run_front

SPEC_PATH = Path(__file__).with_name('front_print_spec.json')


def require(value, code):
    if not value:
        raise Rejected(code)


def prefix(spec):
    return f"jobs/{spec['scope']}/{spec['jobId']}/"


def context(envelope, spec, environment, now):
    require(type(envelope) is dict and type(envelope.get('input')) is dict, 'INVALID_RUNPOD_ENVELOPE')
    job = envelope['input']
    require(set(job) == {'jobId', 'scope', 'specSha256', 'expiresAt'}, 'FIXED_JOB_FIELDS_REQUIRED')
    require(job['jobId'] == spec['jobId'] and job['scope'] == spec['scope'], 'EXPERIMENT_IDENTITY_MISMATCH')
    require(environment.get('ENABLE_FOUR_VIEW_QUALIFICATION') == 'true'
            and environment.get('FOUR_VIEW_JOB_ID') == spec['jobId']
            and environment.get('FOUR_VIEW_SCOPE') == spec['scope'], 'EXPERIMENT_NOT_BOUND')
    require(job['specSha256'] == digest(SPEC_PATH), 'EXPERIMENT_SPEC_CHANGED')
    require(type(job['expiresAt']) in (int, float) and now < job['expiresAt'] <= now + 2500,
            'JOB_EXPIRED_OR_INVALID_DEADLINE')
    image = environment.get('FOUR_VIEW_IMAGE', '')
    require(re.fullmatch(r'ghcr.io/teslaeco/worldifact-runpod3d@sha256:[a-f0-9]{64}', image),
            'IMMUTABLE_IMAGE_REQUIRED')
    return job, image


def load_views(store, spec, root):
    from PIL import Image
    images = {}
    for name in VIEWS:
        paths = []
        for suffix in ('.png', '.mask.png'):
            filename = name + suffix
            expected = spec['maskReview']['assets'][filename]
            raw = store.read(prefix(spec) + 'inputs/' + filename, 12 * 1024**2)
            require(raw is not None and len(raw) == expected['bytes']
                    and hashlib.sha256(raw).hexdigest() == expected['sha256'], 'REVIEWED_INPUT_BYTES_CHANGED')
            path = root / filename
            path.write_bytes(raw)
            with Image.open(path) as im:
                require(im.format == 'PNG' and getattr(im, 'n_frames', 1) == 1,
                        'INVALID_REFERENCE_IMAGE')
                im.load()
            paths.append(path)
        images[name] = prepare(*paths, max_resolution=1536)
    return images


def execute(envelope, store):
    spec = json.loads(SPEC_PATH.read_bytes())
    job, image = context(envelope, spec, os.environ, time.time())
    p = prefix(spec)
    require(store.create_json(p + 'claim.json', {'job': job, 'image': image,
                'automaticRetryAllowed': False}), 'EXISTING_CLAIM_RECONCILE_NO_RETRY')
    artifacts, stage = [], 'INPUTS'
    started = time.monotonic()

    def save(relative, path, mime):
        require(time.time() < job['expiresAt'], 'JOB_EXECUTION_DEADLINE')
        if path.suffix == '.glb':
            validate_glb(path)
        item = store.put_file(p + relative, path, mime)
        artifacts.append(item)
        require(store.create_json(p + 'checkpoints/' + relative + '.json',
                    {'jobId': job['jobId'], 'artifact': item}), 'CHECKPOINT_COMMIT_CONFLICT')
        return item

    def save_json(root, name, value, group='raw'):
        path = root / name
        path.write_text(json.dumps(value, indent=2) + '\n')
        save(group + '/' + name, path, 'application/json')

    try:
        with tempfile.TemporaryDirectory(prefix='four-view-') as temp:
            root = Path(temp)
            images = load_views(store, spec, root)
            stage = 'NATIVE_PREFLIGHT'
            import torch
            require(torch.cuda.is_available(), 'H100_CUDA_UNAVAILABLE')
            device = torch.cuda.get_device_properties(0)
            major, minor = torch.cuda.get_device_capability(0)
            gpu = h100_gpu_evidence(device.name, device.total_memory, major, minor,
                                     torch.__version__, torch.version.cuda)
            probe = h100_native_kernel_probe(torch)
            require(probe.get('status') == 'PASS', 'H100_NATIVE_KERNEL_PREFLIGHT_FAILED')
            gpu.update(kernelPreflight=probe, configuredImage=image)
            save_json(root, 'gpu.json', gpu)
            stage = 'MODEL_INITIALIZATION'
            engine = NativeEngine()
            engine.initialize()  # Existing immutable-source, weights and MIT DRTK checks.
            stage = 'NATIVE_FRONT_INFERENCE'
            meshes, receipt = run_front(engine.pipeline, images)
            require(len(meshes) == 1, 'ONE_ROBOT_REQUIRED')
            mesh = meshes[0]
            import numpy as np
            arrays = {k: getattr(mesh, k).detach().cpu().numpy()
                      for k in ('vertices', 'faces', 'coords', 'attrs')}
            require(len(arrays['faces']) >= 4 and all(np.isfinite(a).all() for a in arrays.values()),
                    'INVALID_DECODER_OUTPUT')
            require(arrays['faces'].min() >= 0 and arrays['faces'].max() < len(arrays['vertices']),
                    'INVALID_FACE_INDICES')
            np.savez_compressed(root / 'decoder.npz', **arrays)
            save('raw/decoder.npz', root / 'decoder.npz', 'application/octet-stream')
            receipt.update(sourceSha256=spec['sourceSha256'], gpu=gpu,
                           rawTriangles=int(len(arrays['faces'])),
                           origin=mesh.origin.detach().cpu().tolist(), voxelSize=float(mesh.voxel_size),
                           voxelShape=list(mesh.voxel_shape),
                           layout={k: [v.start, v.stop, v.step] for k, v in mesh.layout.items()},
                           **resolution_evidence(1536, mesh.voxel_size))
            save_json(root, 'engine.json', receipt)
            stage = 'UV_8192_EXPORT'
            import o_voxel
            from worldifact_drtk_uv import h100_texture_bake
            mesh.simplify(16777216)
            with h100_texture_bake():
                glb = o_voxel.postprocess.to_glb(
                    vertices=mesh.vertices, faces=mesh.faces, attr_volume=mesh.attrs,
                    coords=mesh.coords, attr_layout=mesh.layout, voxel_size=mesh.voxel_size,
                    aabb=[[-.5, -.5, -.5], [.5, .5, .5]], decimation_target=1000000,
                    texture_size=8192, remesh=False, verbose=False)
            glb.export(str(root / 'original.glb'), extension_webp=False)
            save('raw/original.glb', root / 'original.glb', 'model/gltf-binary')
            texture = inspect_glb_textures(root / 'original.glb', 8192)
            texture.update(detailOrigin='NATIVE_DECODER_PBR_VOLUME_BAKED_TO_UV_ATLAS',
                           atlasResizedAfterBake=False, geometry8KClaimed=False)
            save_json(root, 'texture-evidence.json', texture)
            # Preserve the native GLB above, then build a separate closed-surface
            # candidate. Do not claim topology or dimensional acceptance here.
            stage = 'SEPARATE_SURFACE_RECONSTRUCTION'
            del glb
            with h100_texture_bake():
                remeshed = o_voxel.postprocess.to_glb(
                    vertices=mesh.vertices, faces=mesh.faces, attr_volume=mesh.attrs,
                    coords=mesh.coords, attr_layout=mesh.layout, voxel_size=mesh.voxel_size,
                    aabb=[[-.5, -.5, -.5], [.5, .5, .5]], decimation_target=1000000,
                    texture_size=8192, remesh=True, remesh_band=1, remesh_project=.9,
                    verbose=False)
            remeshed.export(str(root / 'surface.glb'), extension_webp=False)
            save('raw/surface.glb', root / 'surface.glb', 'model/gltf-binary')
            surface_texture = inspect_glb_textures(root / 'surface.glb', 8192)
            save_json(root, 'surface-evidence.json', {
                'operation':'NARROW_BAND_DUAL_CONTOURING', 'band':1, 'projectBack':.9,
                'sourceDecoderPreserved':True, 'nativeOriginalPreserved':True,
                'surfaceTexture':surface_texture, 'sourceTriangleCount':len(arrays['faces']),
                'surfaceTriangleCount':len(remeshed.faces), 'shapeDeviationVerified':False,
                'printReady':False})
            del remeshed, mesh
            stage = 'BLENDER_EXPORT'

            def preserve_export(path):
                require(path.name in H100_EXPORT_CHECKPOINTS, 'UNEXPECTED_EXPORT_FILE')
                mime = {'.glb': 'model/gltf-binary', '.png': 'image/png', '.json': 'application/json',
                        '.stl': 'model/stl', '.3mf': 'model/3mf'}.get(path.suffix, 'application/octet-stream')
                save('outputs/' + path.name, path, mime)

            remaining = min(spec['executionSeconds'] - (time.monotonic() - started),
                            job['expiresAt'] - time.time())
            require(remaining > 60, 'NO_EXPORT_TIME_REMAINING')
            blender(root / 'surface.glb', root / 'outputs', remaining,
                    preserve=preserve_export, profile='h100_print', print_profile=spec['printProfile'])
            qa = json.loads((root / 'outputs/print-qa.json').read_text())
            result = {'state': 'QUALIFICATION_REVIEW_REQUIRED', 'jobId': spec['jobId'],
                      'scope': spec['scope'], 'inferenceAttempts': 1, 'artifacts': artifacts,
                      'gpu': gpu, 'conditioning': receipt, 'texture': texture,
                      'makeStatus': qa['status'], 'makeArtifactsExported': qa['makeArtifactsExported'],
                      'printReady': False, 'visualAccepted': False, 'productionEnabled': False}
            require(store.create_json(p + 'result.json', result), 'RESULT_COMMIT_CONFLICT')
            return result
    except Exception as error:
        # Only controlled exception codes; never serialize request/error bodies.
        reason = str(error) if isinstance(error, Rejected) and re.fullmatch(r'[A-Z0-9_]{1,100}', str(error)) else type(error).__name__
        failed = {'state': 'FAILED_RECONCILE_PARTIAL_OUTPUTS', 'jobId': spec['jobId'],
                  'stage': stage, 'failure': reason, 'artifacts': artifacts,
                  'automaticRetryAllowed': False, 'printReady': False, 'productionEnabled': False}
        store.create_json(p + 'failure.json', failed)
        return failed


def handler(envelope):
    return execute(envelope, S3Store.from_env())


if __name__ == '__main__':
    import runpod
    runpod.serverless.start({'handler': handler})
