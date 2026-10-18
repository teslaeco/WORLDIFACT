"""One owned Runpod request: two exports from an already saved decoder.

No weights are loaded and no generator/model inference is called. Every geometry
checkpoint is durable before the next stage. Existing source keys are read-only.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import tempfile
import time

from storage import S3Store, digest, validate_glb
from engine import (h100_gpu_evidence, h100_native_kernel_probe, inspect_glb_textures)
from trellis_mit_patch import audit
from decoder_remesh import (SOURCE, PURPOSE, CudaRemesh, Rejected, checked_read,
    export_neutral, geometry_fingerprint, geometry_report, gltf_vertices,
    load_decoder, require, validate_geometry, validate_spec)

SPEC_PATH = Path(__file__).with_name('decoder_remesh_spec.json')


def prefix(spec):
    return f"jobs/{spec['scope']}/{spec['jobId']}/"


def context(envelope, spec, environment, now):
    validate_spec(spec)
    require(type(envelope) is dict and type(envelope.get('input')) is dict,
            'INVALID_RUNPOD_ENVELOPE')
    job = envelope['input']
    require(set(job) == {'jobId', 'scope', 'specSha256', 'expiresAt'},
            'FIXED_REMESH_JOB_FIELDS_REQUIRED')
    require(job['jobId'] == spec['jobId'] and job['scope'] == spec['scope'],
            'REMESH_IDENTITY_MISMATCH')
    require(environment.get('ENABLE_FOUR_VIEW_QUALIFICATION') == 'true'
            and environment.get('FOUR_VIEW_JOB_ID') == spec['jobId']
            and environment.get('FOUR_VIEW_SCOPE') == spec['scope'], 'REMESH_NOT_BOUND')
    require(job['specSha256'] == digest(SPEC_PATH), 'REMESH_SPEC_CHANGED')
    require(type(job['expiresAt']) in (int, float) and now < job['expiresAt']
            <= now + spec['wallSeconds'] + 30, 'INVALID_REMESH_DEADLINE')
    image = environment.get('FOUR_VIEW_IMAGE', '')
    require(re.fullmatch(r'ghcr.io/teslaeco/worldifact-runpod3d@sha256:[a-f0-9]{64}', image),
            'IMMUTABLE_IMAGE_REQUIRED')
    return job, image


def preflight(image):
    import torch
    require(torch.cuda.is_available(), 'H100_CUDA_UNAVAILABLE')
    device = torch.cuda.get_device_properties(0)
    major, minor = torch.cuda.get_device_capability(0)
    gpu = h100_gpu_evidence(device.name, device.total_memory, major, minor,
                           torch.__version__, torch.version.cuda)
    probe = h100_native_kernel_probe(torch)
    require(probe.get('status') == 'PASS', 'H100_NATIVE_KERNEL_PREFLIGHT_FAILED')
    gpu.update(kernelPreflight=probe, configuredImage=image,
               upstream=audit(Path(os.environ['TRELLIS_CODE_DIR']), apply=False),
               modelWeightsLoaded=False, inferenceAttempts=0)
    return gpu


def execute(envelope, store):
    spec = json.loads(SPEC_PATH.read_bytes())
    job, image = context(envelope, spec, os.environ, time.time())
    p = prefix(spec)
    require(store.create_json(p + 'claim.json', {'job': job, 'image': image,
        'purpose': PURPOSE, 'automaticRetryAllowed': False, 'inferenceAttempts': 0}),
        'EXISTING_REMESH_CLAIM_NO_RETRY')
    artifacts, stages, reports = [], [], {}
    stage = 'SOURCE_VERIFY'
    started = time.monotonic()

    def time_left():
        return min(job['expiresAt'] - time.time(),
                   spec['executionSeconds'] - (time.monotonic() - started))

    def save(relative, path, mime):
        require(time_left() > 0, 'REMESH_EXECUTION_DEADLINE')
        if path.suffix == '.glb':
            validate_glb(path)
        item = store.put_file(p + relative, path, mime)
        artifacts.append(item)
        require(store.create_json(p + 'checkpoints/' + relative + '.json',
            {'jobId': spec['jobId'], 'artifact': item, 'sourceDecoderSha256': SOURCE['decoder']['sha256']}),
            'CHECKPOINT_COMMIT_CONFLICT')
        return item

    try:
        import numpy as np
        with tempfile.TemporaryDirectory(prefix='decoder-remesh-') as temp:
            root = Path(temp)

            def save_json(relative, value):
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(value, indent=2) + '\n')
                return save(relative, path, 'application/json')

            metadata = json.loads(checked_read(store, SOURCE['engine']))
            raw = checked_read(store, SOURCE['decoder'])
            arrays = load_decoder(raw, metadata)
            del raw
            save_json('source-verified.json', {'source': SOURCE, 'actualHashVerified': True,
                'sourceNamespaceUnchanged': True, 'inferenceAttempts': 0,
                'rawTriangles': len(arrays['faces']), 'nativeResolution': 1536})
            stage = 'NATIVE_PREFLIGHT'
            gpu = preflight(image)
            save_json('gpu.json', gpu)
            runner = CudaRemesh(arrays, metadata)
            geometry_ids = {}
            for variant in spec['variants']:
                require(time_left() > 180, 'INSUFFICIENT_REMESH_TIME')
                name = variant['id']
                stage = name + ':GEOMETRY'
                directory = root / name
                directory.mkdir()

                def save_stage(label, vertices, faces):
                    validate_geometry(vertices, faces)
                    path = directory / (label + '.npz')
                    np.savez_compressed(path, vertices=vertices, faces=faces)
                    save(name + '/' + path.name, path, 'application/octet-stream')
                    stages.append({'variant': name, 'stage': label, 'faces': len(faces)})

                vertices, faces = runner.geometry(variant, save_stage)
                stage = name + ':NEUTRAL_EXPORT'
                neutral = directory / 'geometry.glb'
                export_neutral(vertices, faces, neutral)
                neutral_item = save(name + '/' + neutral.name, neutral, 'model/gltf-binary')
                stage = name + ':GEOMETRY_QA'
                report = geometry_report(vertices, faces)
                geometry_ids[name] = geometry_fingerprint(gltf_vertices(vertices), faces)
                report.update(variant=variant, sourceDecoderSha256=SOURCE['decoder']['sha256'],
                    sourceCoordinateSystem='NATIVE_Z_UP_NORMALIZED',
                    gltfCoordinateSystem='Y_UP_NORMALIZED_NOT_PHYSICAL_SCALE',
                    neutralGlb=neutral_item, neutralGeometryIdentity=geometry_ids[name],
                    inferenceAttempts=0, sourceHoleFillMaxPerimeterNormalized=0.03,
                    sourceOriginalPreserved=True, texelUpscaling=False,
                    sourceComparison='SAME_DECODER_DIFFERENT_SURFACE_PROJECTION',
                    productionEnabled=False)
                save_json(name + '/geometry-report.json', report)
                reports[name] = {'geometry': report, 'texture': {'status': 'PENDING'}}
                del vertices, faces

            # Both variants are preserved before either optional 8K bake.
            for variant in spec['variants']:
                name = variant['id']
                stage = name + ':TEXTURE'
                if not spec['bakeTextures'] or time_left() < 420:
                    report = {'status': 'SKIPPED_DISABLED_OR_DEADLINE',
                              'geometryPreserved': True, 'inferenceAttempts': 0}
                    save_json(name + '/texture-report.json', report)
                    reports[name]['texture'] = report
                    continue
                path = root / name / 'pbr.glb'
                try:
                    identity = runner.texture(variant, path)
                    # Persist the actual bake even if its geometry differs; the
                    # receipt makes that difference explicit and blocks acceptance.
                    item = save(name + '/pbr.glb', path, 'model/gltf-binary')
                    texture = inspect_glb_textures(path, spec['textureSize'])
                    same = identity == geometry_ids[name]
                    report = {'status': 'BAKED_MATCHING_GEOMETRY' if same else 'GEOMETRY_MISMATCH_REVIEW',
                        'geometryIdentity': identity, 'matchesNeutralGeometry': same,
                        'actualTextures': texture, 'artifact': item,
                        'textureSource': 'UNCHANGED_SAVED_NATIVE_ATTRIBUTE_VOLUME',
                        'atlasResizedAfterBake': False, 'inferenceAttempts': 0,
                        'printReady': False}
                except Exception as exc:
                    reason = str(exc) if isinstance(exc, Rejected) and re.fullmatch(r'[A-Z0-9_]{1,100}', str(exc)) else type(exc).__name__
                    report = {'status': 'FAILED_GEOMETRY_PRESERVED', 'reason': reason,
                              'inferenceAttempts': 0, 'printReady': False}
                    # Do not retry the failing bake or proceed into another heavy
                    # GPU operation after an unknown CUDA/OOM failure.
                    save_json(name + '/texture-report.json', report)
                    reports[name]['texture'] = report
                    for pending in spec['variants']:
                        if reports[pending['id']]['texture']['status'] == 'PENDING':
                            skipped = {'status': 'SKIPPED_AFTER_BAKE_FAILURE',
                                       'geometryPreserved': True, 'inferenceAttempts': 0}
                            save_json(pending['id'] + '/texture-report.json', skipped)
                            reports[pending['id']]['texture'] = skipped
                    break
                save_json(name + '/texture-report.json', report)
                reports[name]['texture'] = report
            result = {'state': 'QUALIFICATION_REVIEW_REQUIRED', 'jobId': spec['jobId'],
                'scope': spec['scope'], 'purpose': PURPOSE, 'inferenceAttempts': 0,
                'artifacts': artifacts, 'stages': stages, 'variants': reports,
                'source': SOURCE, 'gpu': gpu, 'printReady': False,
                'visualAccepted': False, 'productionEnabled': False}
            require(store.create_json(p + 'result.json', result), 'RESULT_COMMIT_CONFLICT')
            return result
    except Exception as exc:
        reason = str(exc) if isinstance(exc, Rejected) and re.fullmatch(r'[A-Z0-9_]{1,100}', str(exc)) else type(exc).__name__
        failed = {'state': 'FAILED_RECONCILE_PARTIAL_OUTPUTS', 'jobId': spec['jobId'],
            'scope': spec['scope'], 'stage': stage, 'failure': reason,
            'artifacts': artifacts, 'stages': stages, 'variants': reports,
            'inferenceAttempts': 0, 'automaticRetryAllowed': False,
            'printReady': False, 'productionEnabled': False}
        store.create_json(p + 'failure.json', failed)
        return failed


def handler(envelope):
    return execute(envelope, S3Store.from_env())


if __name__ == '__main__':
    import runpod
    runpod.serverless.start({'handler': handler})
