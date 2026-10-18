"""Experimental four-view TRELLIS.2 adapter; NOT enabled in production.

Uses the pinned pipeline's public sampling methods and existing licensed DRTK
export path. No upstream file patch, new model, weight download or provider call.
Image cycling is a hypothesis to test on GPU, not calibrated reconstruction or
proof that the output matches the references. Never turns on a readiness gate.
"""
from __future__ import annotations

from contextlib import contextmanager, ExitStack
import hashlib
import threading

VIEWS = ("front", "right_exposed_profile", "left_armored_profile", "back")
STAGES = ("sparse_structure_sampler", "shape_slat_sampler", "tex_slat_sampler")
# Pipeline/samplers are mutable: reject overlapping candidate calls, including
# different wrappers sharing the same process. Production does not import this.
_LOCK = threading.Lock()


class CandidateError(ValueError):
    pass


def require(value, code):
    if not value:
        raise CandidateError(code)


def batch_size(tensor):
    try:
        return int(tensor.shape[0])
    except (AttributeError, IndexError, TypeError, ValueError):
        raise CandidateError("INVALID_CONDITION_BATCH") from None


@contextmanager
def cycle_views(sampler, counts):
    """Select one positive AND corresponding negative view per model call.

    Preserve the sampler's existing CFG, interval and rescale implementation.
    This also handles cascade samplers making more calls than their step count.
    Restore the exact instance state after an exception or a normal return.
    """
    require(len(counts) == 4 and all(n == 0 for n in counts), "INVALID_VIEW_COUNTER")
    original = sampler._inference_model
    had_override = "_inference_model" in vars(sampler)
    previous_override = vars(sampler).get("_inference_model")
    counter = 0

    def infer(model, x_t, t, cond, **kwargs):
        nonlocal counter
        require(batch_size(cond) == 4, "FOUR_POSITIVE_CONDITIONS_REQUIRED")
        index = counter % 4
        negative = kwargs.get("neg_cond")
        if negative is not None:
            size = batch_size(negative)
            require(size in (1, 4), "INVALID_NEGATIVE_CONDITION_BATCH")
            kwargs["neg_cond"] = negative[index:index + 1] if size == 4 else negative
        # Count only successfully completed model calls, not planned inputs.
        result = original(model, x_t, t, cond[index:index + 1], **kwargs)
        counter += 1
        counts[index] += 1
        return result

    sampler._inference_model = infer
    try:
        yield
    finally:
        if had_override:
            sampler._inference_model = previous_override
        else:
            del sampler._inference_model


def input_evidence(images):
    from PIL import Image
    require(type(images) is dict and set(images) == set(VIEWS), "EXACT_FOUR_VIEWS_REQUIRED")
    evidence = {}
    for name in VIEWS:
        im = images[name]
        require(isinstance(im, Image.Image) and im.mode == "RGB", "PREPARED_RGB_VIEW_REQUIRED")
        require(64 <= min(im.size) and max(im.size) <= 1536, "VIEW_SIZE_OUT_OF_RANGE")
        im.load()
        header = f"RGB:{im.width}:{im.height}:".encode("ascii")
        evidence[name] = {"preparedPixelsSha256": hashlib.sha256(header + im.tobytes()).hexdigest(),
                          "size": list(im.size)}
    require(len({x["preparedPixelsSha256"] for x in evidence.values()}) == 4,
            "DUPLICATE_VIEWS_REJECTED")
    return evidence


def run_four_views(pipeline, images, *, seed, resolution=1536, steps=24,
                   max_num_tokens=65536, tensor_runtime=None):
    """Candidate inference on an ALREADY initialized, reviewed pipeline.

    Caller must independently qualify masks, camera correspondence, licenses,
    weights, compute budget and persistence. Does not admit a production job.
    tensor_runtime permits explicit CPU test doubles; the receipt labels them.
    """
    evidence = input_evidence(images)
    require(type(seed) is int and 0 <= seed < 2**32, "INVALID_SEED")
    require(type(steps) is int and steps in (8, 16, 24), "INVALID_STEP_BUDGET")
    require(type(resolution) is int and resolution in (512, 1024, 1536), "INVALID_RESOLUTION")
    require(type(max_num_tokens) is int and 1 <= max_num_tokens <= 65536, "INVALID_TOKEN_BUDGET")
    samplers = [getattr(pipeline, name) for name in STAGES]
    require(len({id(s) for s in samplers}) == 3, "SHARED_SAMPLER_INSTANCE")
    require(_LOCK.acquire(blocking=False), "MULTIVIEW_PIPELINE_BUSY")
    is_test_double = tensor_runtime is not None
    try:
        if tensor_runtime is None:
            import torch as tensor_runtime
        counts = {stage: [0, 0, 0, 0] for stage in STAGES}
        encoded_resolutions = []
        ordered = [images[name] for name in VIEWS]

        def condition(size):
            result = pipeline.get_cond(ordered, size)
            require(type(result) is dict and "cond" in result and "neg_cond" in result,
                    "INVALID_CONDITION_RESULT")
            require(batch_size(result["cond"]) == 4, "ENCODER_DROPPED_VIEWS")
            require(batch_size(result["neg_cond"]) in (1, 4), "INVALID_NEGATIVE_CONDITION_BATCH")
            encoded_resolutions.append(size)
            return result

        with tensor_runtime.inference_mode(), ExitStack() as stack:
            for stage, sampler in zip(STAGES, samplers):
                stack.enter_context(cycle_views(sampler, counts[stage]))
            tensor_runtime.manual_seed(seed)
            low = condition(512)
            high = condition(1024) if resolution != 512 else None
            params = {"steps": steps}
            coords = pipeline.sample_sparse_structure(low, 32, 1, dict(params))
            if resolution == 512:
                shape = pipeline.sample_shape_slat(low, pipeline.models["shape_slat_flow_model_512"],
                                                   coords, dict(params))
                effective = 512
            else:
                shape, effective = pipeline.sample_shape_slat_cascade(
                    low, high, pipeline.models["shape_slat_flow_model_512"],
                    pipeline.models["shape_slat_flow_model_1024"], 512, resolution,
                    coords, dict(params), max_num_tokens)
            texture = pipeline.sample_tex_slat(
                low if resolution == 512 else high,
                pipeline.models["tex_slat_flow_model_512" if resolution == 512 else "tex_slat_flow_model_1024"],
                shape, dict(params))
            require(all(min(values) > 0 for values in counts.values()), "SAMPLER_DROPPED_VIEW")
            mesh = pipeline.decode_latent(shape, texture, effective)
        return mesh, {
            "candidate": "TRELLIS2_FOUR_VIEW_CYCLING_V1",
            "execution": "CPU_TEST_DOUBLE" if is_test_double else "MODEL_CALLS_COMPLETED",
            "inputs": evidence, "encoderResolutions": encoded_resolutions,
            "completedModelCallsByView": {stage: dict(zip(VIEWS, values)) for stage, values in counts.items()},
            "requestedResolution": resolution, "effectiveResolution": effective,
            "geometricFidelityAccepted": False, "cameraCalibrationVerified": False,
            "printReady": False, "productionEnabled": False,
        }
    finally:
        _LOCK.release()
