"""CPU contract tests only. No model weights, GPU or production acceptance."""
from contextlib import nullcontext
from types import SimpleNamespace
import unittest
import numpy as np
from PIL import Image

from tools.runpod_worker.multiview_candidate import (
    VIEWS, STAGES, CandidateError, cycle_views, run_four_views,
)


class Sampler:
    def __init__(self):
        self.seen = []

    def _inference_model(self, model, x_t, t, cond, *, neg_cond, **kwargs):
        if model == "fail":
            raise RuntimeError("synthetic failure")
        self.seen.append((float(cond[0, 0]), float(neg_cond[0, 0]), kwargs))
        return cond - neg_cond


class Pipeline:
    def __init__(self):
        for stage in STAGES:
            setattr(self, stage, Sampler())
        self.models = {k: k for k in ("shape_slat_flow_model_512", "shape_slat_flow_model_1024",
                                     "tex_slat_flow_model_512", "tex_slat_flow_model_1024")}

    def get_cond(self, images, resolution):
        a = np.array([[im.getpixel((0, 0))[0]] for im in images], dtype=float)
        return {"cond": a, "neg_cond": a / 10}

    def sample(self, stage, condition, params):
        result = 0
        for i in range(params["steps"]):
            result = result + getattr(self, stage)._inference_model(
                "model", None, i, **condition, guidance_strength=7.5, guidance_rescale=0.2)
        return result

    def sample_sparse_structure(self, condition, resolution, samples, params):
        return self.sample(STAGES[0], condition, params)

    def sample_shape_slat(self, condition, model, coords, params):
        return self.sample(STAGES[1], condition, params)

    def sample_shape_slat_cascade(self, low, high, lm, hm, lr, hr, coords, params, tokens):
        return self.sample(STAGES[1], low, params) + self.sample(STAGES[1], high, params), hr

    def sample_tex_slat(self, condition, model, shape, params):
        return self.sample(STAGES[2], condition, params)

    def decode_latent(self, shape, texture, resolution):
        return [shape + texture]


RUNTIME = SimpleNamespace(inference_mode=nullcontext, manual_seed=lambda seed: None)


def images():
    return dict(zip(VIEWS, [Image.new("RGB", (64, 64), (n, 0, 0)) for n in (20, 40, 60, 80)]))


class MultiViewCandidateTests(unittest.TestCase):
    def test_all_views_in_geometry_and_texture_in_both_cascades(self):
        pipeline = Pipeline()
        _, report = run_four_views(pipeline, images(), seed=42, steps=8, tensor_runtime=RUNTIME)
        self.assertEqual(report["execution"], "CPU_TEST_DOUBLE")
        self.assertFalse(report["productionEnabled"])
        self.assertFalse(report["geometricFidelityAccepted"])
        self.assertEqual(report["encoderResolutions"], [512, 1024])
        for stage in STAGES:
            seen = getattr(pipeline, stage).seen
            self.assertEqual({(a, b) for a, b, _ in seen}, {(20, 2), (40, 4), (60, 6), (80, 8)})
            self.assertTrue(all(k == {"guidance_strength": 7.5, "guidance_rescale": 0.2} for _, _, k in seen))
            self.assertNotIn("_inference_model", vars(getattr(pipeline, stage)))
        self.assertEqual(set(report["completedModelCallsByView"][STAGES[1]].values()), {4})

    def test_changing_rear_condition_changes_candidate_output(self):
        first, _ = run_four_views(Pipeline(), images(), seed=42, resolution=512, steps=8, tensor_runtime=RUNTIME)
        altered = images()
        altered["back"] = Image.new("RGB", (64, 64), (160, 0, 0))
        second, _ = run_four_views(Pipeline(), altered, seed=42, resolution=512, steps=8, tensor_runtime=RUNTIME)
        self.assertFalse(np.array_equal(first[0], second[0]))

    def test_sampler_is_restored_on_model_failure_and_counter_not_faked(self):
        sampler = Sampler()
        counts = [0] * 4
        with self.assertRaises(RuntimeError), cycle_views(sampler, counts):
            sampler._inference_model("fail", None, 0, np.ones((4, 1)), neg_cond=np.zeros((1, 1)))
        self.assertEqual(counts, [0] * 4)
        self.assertNotIn("_inference_model", vars(sampler))

    def test_existing_instance_override_is_restored(self):
        sampler = Sampler()
        custom = lambda *a, **k: "existing"
        sampler._inference_model = custom
        with cycle_views(sampler, [0] * 4):
            pass
        self.assertIs(sampler._inference_model, custom)

    def test_missing_or_duplicate_input_rejected_before_model(self):
        bad = images()
        bad.pop("back")
        with self.assertRaisesRegex(CandidateError, "EXACT_FOUR"):
            run_four_views(Pipeline(), bad, seed=42, tensor_runtime=RUNTIME)
        bad = images()
        bad["back"] = bad["front"].copy()
        with self.assertRaisesRegex(CandidateError, "DUPLICATE"):
            run_four_views(Pipeline(), bad, seed=42, tensor_runtime=RUNTIME)

    def test_encoder_dropping_views_rejected_and_lock_released(self):
        pipeline = Pipeline()
        pipeline.get_cond = lambda *a: {"cond": np.zeros((1, 1)), "neg_cond": np.zeros((1, 1))}
        with self.assertRaisesRegex(CandidateError, "ENCODER_DROPPED"):
            run_four_views(pipeline, images(), seed=42, tensor_runtime=RUNTIME)
        run_four_views(Pipeline(), images(), seed=42, tensor_runtime=RUNTIME)

    def test_stage_that_never_evaluates_all_views_rejected(self):
        pipeline = Pipeline()
        pipeline.sample_tex_slat = lambda *a: np.ones((1, 1))
        with self.assertRaisesRegex(CandidateError, "SAMPLER_DROPPED"):
            run_four_views(pipeline, images(), seed=42, tensor_runtime=RUNTIME)

    def test_negative_batch_mismatch_rejected(self):
        sampler = Sampler()
        with cycle_views(sampler, [0] * 4), self.assertRaisesRegex(CandidateError, "NEGATIVE"):
            sampler._inference_model("model", None, 0, np.ones((4, 1)), neg_cond=np.ones((2, 1)))

    def test_one_shared_negative_condition_and_long_cascade_cycle(self):
        sampler = Sampler()
        counts = [0] * 4
        with cycle_views(sampler, counts):
            for _ in range(17):
                sampler._inference_model("model", None, 0, np.arange(4).reshape((4, 1)),
                                         neg_cond=np.zeros((1, 1)))
        self.assertEqual(counts, [5, 4, 4, 4])
        self.assertTrue(all(negative == 0 for _, negative, _ in sampler.seen))

    def test_overlapping_candidate_is_refused_without_corrupting_first(self):
        pipeline = Pipeline()
        original = pipeline.get_cond
        def nested(images_arg, size):
            with self.assertRaisesRegex(CandidateError, "PIPELINE_BUSY"):
                run_four_views(Pipeline(), images(), seed=42, tensor_runtime=RUNTIME)
            return original(images_arg, size)
        pipeline.get_cond = nested
        run_four_views(pipeline, images(), seed=42, tensor_runtime=RUNTIME)


if __name__ == "__main__":
    unittest.main()
