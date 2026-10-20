"""CPU-only price and compatibility checks, no RunPod API calls."""
import pathlib
import sys
import unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"tools"/"native_multiview"))
from gpu_selector import choose_gpu, recommend_split, NotQualified

def available():
    return {"gpus":[
        {"id":"NVIDIA L4","memory":24,"price":{"serverless":0.95},"availability":"HIGH"},
        {"id":"NVIDIA A100 80GB","memory":80,"price":{"serverless":2.90},"availability":"MEDIUM"},
        {"id":"NVIDIA H100 80GB","memory":80,"price":{"serverless":4.79},"availability":"HIGH"},
    ]}

class NativeGpuPlanTests(unittest.TestCase):
    def test_l4_mask_is_cheapest(self):
        r=choose_gpu(available(),stage="MASKS",max_usd=6,expected_minutes=8)
        self.assertEqual(r.gpu_class,"L4")
        self.assertEqual(r.stage,"QUOTED_NO_PROVIDER_WRITE")

    def test_native_four_view_never_selects_24gb_l4(self):
        r=choose_gpu(available(),stage="MULTIVIEW_4",max_usd=6,
                     expected_minutes=25,min_vram_gb=72)
        self.assertEqual(r.gpu_class,"A100")
        self.assertLess(r.modeled_cost_usd,6)

    def test_h100_fallback_when_a100_unavailable(self):
        catalog=available()
        catalog["gpus"][1]["availability"]="UNAVAILABLE"
        r=choose_gpu(catalog,stage="MULTIVIEW_4",max_usd=6,
                     expected_minutes=25,min_vram_gb=72)
        self.assertEqual(r.gpu_class,"H100")

    def test_everything_unavailable_fails_closed(self):
        with self.assertRaises(NotQualified):
            choose_gpu({"gpus":[]},stage="MULTIVIEW_4",max_usd=6,expected_minutes=25)

    def test_over_budget_fails_closed(self):
        with self.assertRaises(NotQualified):
            choose_gpu(available(),stage="MULTIVIEW_4",max_usd=.1,expected_minutes=25,min_vram_gb=72)

    def test_no_invented_gpu_pricing(self):
        c=available()
        for i in c["gpus"]:
            i["price"]["serverless"]=None
        with self.assertRaises(NotQualified):
            choose_gpu(c,stage="MASKS",max_usd=6,expected_minutes=8)

    def test_invalid_budget_or_stage(self):
        for stage,cap,minutes in [("OTHER",6,5),("MASKS",60,5),("MASKS",6,200)]:
            with self.assertRaises(NotQualified):
                choose_gpu(available(),stage=stage,max_usd=cap,expected_minutes=minutes)

    def test_plan_is_advisory_and_separate_jobs(self):
        r=recommend_split(available(),max_usd=6)
        self.assertEqual(r["masks"].gpu_class,"L4")
        self.assertEqual(r["fourView"].gpu_class,"A100")
        self.assertIn(r["refinement"].gpu_class,("A100","H100"))

if __name__=="__main__":
    unittest.main()
