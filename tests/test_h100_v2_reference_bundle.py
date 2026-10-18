"""CPU-only tests; synthetic fixtures are NOT purported generated models."""
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from tools.runpod_h100_print import v2_reference_bundle as v2

class V2ReferenceTests(unittest.TestCase):
    def manifest(self):
        return {"canonicalSha256":v2.SOURCES["orthographic"][0],
            "assets":[{"name":"views/"+name+".png","sha256":str(i)*64}
                for i,name in enumerate(v2.PANELS,1)]}
    def proof(self,manifest):
        return {"licensedForCommercialUse":True,"conditioningMode":"TRUE_MULTIVIEW_4",
                "consumedViewHashes":{x["name"]:x["sha256"] for x in manifest["assets"]},
                "backgroundMasksVerified":True,"cameraCorrespondenceReviewed":True,
                "ownerR2SourceReadback":True,"noAutomaticPaidRetry":True,
                "idleGpuCountBeforeRun":0}
    def test_three_distinct_sources(self):
        self.assertEqual(len(set(row[0] for row in v2.SOURCES.values())),3)
    def test_four_panels_exact_width(self):
        self.assertEqual(len(v2.PANELS),4)
        self.assertEqual(sum(box[2]-box[0] for box in v2.PANELS.values()),1448)
    def test_refuse_unverified_private_source(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"not-reference.png"
            Image.new("RGBA",(1448,1086),color=(0,0,0,255)).save(path)
            with self.assertRaisesRegex(v2.Rejected,"REFERENCE_BYTES_CHANGED"):
                v2.check_image(path,"orthographic")
    def test_old_front_only_engine_refused(self):
        m=self.manifest();p=self.proof(m);p["conditioningMode"]="FRONT_ONLY"
        with self.assertRaisesRegex(v2.Rejected,"FRONTAL_ONLY_PIPELINE_REJECTED"):
            v2.verify_multiview_admission(m,p)
    def test_missing_one_camera_refused(self):
        m=self.manifest();p=self.proof(m);p["consumedViewHashes"].pop("views/front.png")
        with self.assertRaisesRegex(v2.Rejected,"FOUR_VIEW_CONSUMPTION_NOT_PROVEN"):
            v2.verify_multiview_admission(m,p)
    def test_unknown_license_refused(self):
        m=self.manifest();p=self.proof(m);p["licensedForCommercialUse"]=None
        with self.assertRaisesRegex(v2.Rejected,"ENGINE_LICENSE_UNVERIFIED"):
            v2.verify_multiview_admission(m,p)
    def test_missing_masks_refused(self):
        m=self.manifest();p=self.proof(m);p["backgroundMasksVerified"]=False
        with self.assertRaisesRegex(v2.Rejected,"MASKS_OR_CAMERAS_UNVERIFIED"):
            v2.verify_multiview_admission(m,p)
    def test_no_storage_readback_refused(self):
        m=self.manifest();p=self.proof(m);p["ownerR2SourceReadback"]=False
        with self.assertRaisesRegex(v2.Rejected,"SOURCE_NOT_DURABLE"):
            v2.verify_multiview_admission(m,p)
    def test_paid_ambiguous_retry_refused(self):
        m=self.manifest();p=self.proof(m);p["noAutomaticPaidRetry"]=False
        with self.assertRaisesRegex(v2.Rejected,"PAID_ADMISSION_UNSAFE"):
            v2.verify_multiview_admission(m,p)
    def test_idle_gpu_cost_refused(self):
        m=self.manifest();p=self.proof(m);p["idleGpuCountBeforeRun"]=1
        with self.assertRaisesRegex(v2.Rejected,"PAID_ADMISSION_UNSAFE"):
            v2.verify_multiview_admission(m,p)
    def test_all_structural_evidence_permits_future_manual_admission(self):
        m=self.manifest();p=self.proof(m)
        self.assertTrue(v2.verify_multiview_admission(m,p))
if __name__=="__main__":unittest.main()
