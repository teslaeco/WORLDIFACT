"""Native front-conditioned reconstruction; other views are retained for QA.

The previous uncalibrated view-cycling experiment lost armor and fragmented the
mesh. This path uses the trained native single-image call, not invented camera
correspondence. Geometry and print acceptance still require actual output QA.
"""
from contextlib import ExitStack, contextmanager
from multiview_candidate import VIEWS, STAGES, input_evidence, require, _LOCK


@contextmanager
def count_calls(sampler, counts, stage):
    original = sampler._inference_model
    had = '_inference_model' in vars(sampler)
    previous = vars(sampler).get('_inference_model')
    def infer(*args, **kwargs):
        result = original(*args, **kwargs)
        counts[stage] += 1
        return result
    sampler._inference_model = infer
    try:
        yield
    finally:
        if had:
            sampler._inference_model = previous
        else:
            del sampler._inference_model


def run_front(pipeline, images, *, tensor_runtime=None):
    evidence = input_evidence(images)
    require(_LOCK.acquire(blocking=False), 'RECONSTRUCTION_PIPELINE_BUSY')
    simulated = tensor_runtime is not None
    try:
        if tensor_runtime is None:
            import torch as tensor_runtime
        counts = {name: 0 for name in STAGES}
        with tensor_runtime.inference_mode(), ExitStack() as stack:
            for stage in STAGES:
                stack.enter_context(count_calls(getattr(pipeline, stage), counts, stage))
            meshes = pipeline.run(images['front'], seed=42, preprocess_image=False,
                pipeline_type='1536_cascade', sparse_structure_sampler_params={'steps':36},
                shape_slat_sampler_params={'steps':36}, tex_slat_sampler_params={'steps':36},
                max_num_tokens=65536)
            require(all(n > 0 for n in counts.values()), 'NATIVE_STAGE_DID_NOT_EXECUTE')
        return meshes, {'candidate':'NATIVE_FRONT_PRINT_V2',
            'execution':'CPU_TEST_DOUBLE' if simulated else 'MODEL_CALLS_COMPLETED',
            'inputs':evidence, 'conditioningViews':['front'],
            'comparisonOnlyViews':[name for name in VIEWS if name != 'front'],
            'completedModelCalls':counts, 'requestedResolution':1536,
            'cameraCalibrationVerified':False, 'geometricFidelityAccepted':False,
            'printReady':False, 'productionEnabled':False}
    finally:
        _LOCK.release()
