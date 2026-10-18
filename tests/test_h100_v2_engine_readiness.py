"""Offline no-paid-API H100 V2 multiview model-eligibility gate tests."""
from dataclasses import replace
import unittest
from tools.oracle_h100_bridge import v2_engine_readiness as p

def eligible():
    return p.Claim(
        engine_name="audited_test_engine",
        version_sha="a"*64,weight_sha="b"*64,
        asset_license_approved=True,dependency_license_approved=True,
        full_input_sha=p.V2_SOURCE,
        consumed_view_hashes={name: str(i+1)*64 for i,name in enumerate(p.CAMERA_VIEWS)},
        masks_verified=True,camera_poses_verified=True,
        runtime_4view_smoke_pass=True,geometric_qc_pass=True,
        gpu_idle_before_job=True,
        original_job_id="12345678-1234-4123-8123-123456789abc",
        no_automatic_retry=True,user_job_permission=True)

class V2ModelReadinessTests(unittest.TestCase):
    def test_staged_r2_not_a_generated_model(self):
        x=p.current_no_go()
        self.assertEqual(x["status"],"BLOCKED_TRUE_4VIEW_H100")
        self.assertFalse(x["modelActuallyGenerated"])
        self.assertEqual(x["GPUCharge"],0)
    def test_existing_single_front_blocked(self):
        x=replace(eligible(),engine_name="front-only-TRELLIS")
        with self.assertRaisesRegex(p.Refusal,"NO_GENUINE_FOUR_VIEW_ENGINE"):p.qualified(x)
    def test_nvidia_dependency_requires_license(self):
        with self.assertRaisesRegex(p.Refusal,"COMMERCIAL_DEPENDENCY_LICENSE_NOT_APPROVED"):
            p.qualified(replace(eligible(),dependency_license_approved=False))
    def test_model_weights_must_be_pinned(self):
        with self.assertRaisesRegex(p.Refusal,"CODE_AND_MODEL_WEIGHTS_NOT_PINNED"):
            p.qualified(replace(eligible(),weight_sha="UNKNOWN"))
    def test_v1_reference_must_be_refused(self):
        with self.assertRaisesRegex(p.Refusal,"WRONG_OWNER_REFERENCE"):
            p.qualified(replace(eligible(),full_input_sha="6b1a00fd87b189850d3f2e208ce946703a94087edac6a4bc98c50512fafce3a7"))
    def test_four_images_consumed_not_just_in_prompt(self):
        x=eligible()
        x.consumed_view_hashes.pop("back")
        with self.assertRaisesRegex(p.Refusal,"MISSING_RUNTIME_VIEW_CONSUMPTION"):p.qualified(x)
    def test_generative_camera_assumption_not_verified(self):
        with self.assertRaisesRegex(p.Refusal,"UNCALIBRATED_MULTIVIEW_SOURCE"):
            p.qualified(replace(eligible(),camera_poses_verified=False))
    def test_missing_rgba_masks_refused(self):
        with self.assertRaisesRegex(p.Refusal,"UNCALIBRATED_MULTIVIEW_SOURCE"):
            p.qualified(replace(eligible(),masks_verified=False))
    def test_multiview_runtime_smoke_is_required(self):
        with self.assertRaisesRegex(p.Refusal,"FOUR_VIEW_GEOMETRIC_QA_NOT_PROVEN"):
            p.qualified(replace(eligible(),runtime_4view_smoke_pass=False))
    def test_geometry_must_be_checked_against_reference(self):
        with self.assertRaisesRegex(p.Refusal,"FOUR_VIEW_GEOMETRIC_QA_NOT_PROVEN"):
            p.qualified(replace(eligible(),geometric_qc_pass=False))
    def test_no_paid_auto_retry(self):
        with self.assertRaisesRegex(p.Refusal,"POSSIBLE_IDLE_GPU_OR_REPEAT_CHARGE"):
            p.qualified(replace(eligible(),no_automatic_retry=False))
    def test_no_launch_when_gpu_is_idle_and_billing(self):
        with self.assertRaisesRegex(p.Refusal,"POSSIBLE_IDLE_GPU_OR_REPEAT_CHARGE"):
            p.qualified(replace(eligible(),gpu_idle_before_job=False))
    def test_requires_exact_owner_paid_job(self):
        with self.assertRaisesRegex(p.Refusal,"SINGLE_PAID_JOB_NOT_AUTHORIZED"):
            p.qualified(replace(eligible(),original_job_id=""))
    def test_requires_owner_authorization(self):
        with self.assertRaisesRegex(p.Refusal,"SINGLE_PAID_JOB_NOT_AUTHORIZED"):
            p.qualified(replace(eligible(),user_job_permission=False))
    def test_full_synthetic_gate_does_not_launch_job(self):
        self.assertEqual(p.qualified(eligible()),
            "FOUR_VIEW_ENGINE_CANDIDATE_PREQUALIFIED_REQUIRES_PROVIDER_CHECK")
        self.assertIsNone(p.current_no_go()["commerciallyAcceptedEngine"])

if __name__=="__main__":unittest.main()
