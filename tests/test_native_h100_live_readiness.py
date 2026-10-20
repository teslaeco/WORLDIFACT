"""Read-only native Runpod + R2 gate tests. No provider credentials/network/GPU."""
import io
import json
import pathlib
import sys
import unittest
import zipfile
from unittest.mock import patch

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"tools"/"native_multiview"))
from live_readiness_readonly import (
    SOURCE_SHA, MASK_SHA, SOURCE_KEY, MASK_KEY, classify_input,
    gpu_readiness, read_exact, examine, ReadinessError,
)


def make_archive(mask=False,reviewed=False):
    content=io.BytesIO()
    views=["front","three_quarter","right","back"]
    with zipfile.ZipFile(content,"w") as z:
        if not mask:
            for name in views:
                z.writestr(name+".png",b"mock_"+name.encode())
            z.writestr("manifest.json",json.dumps({
                "project":"WORLDIFACT","variant":"RAPPER_MULTI_VIEW",
                "views":[{"view":x} for x in views]}))
        else:
            for name in views:
                z.writestr(name+"_mask.png",b"mock_"+name.encode())
            z.writestr("manifest.json",json.dumps({
                "sourceSha256":SOURCE_SHA,"masks":[{"view":x} for x in views],
                "reviewedForeground":reviewed}))
    return content.getvalue()


class FakeProvider:
    def __init__(self,rate=4.79,pods=None,min_workers=0):
        self.calls=[]
        self.rate=rate
        self.pods=pods if pods is not None else []
        self.min_workers=min_workers
    def request(self,origin,method,path,body=None):
        assert method=="GET" and body is None
        self.calls.append((method,path))
        if path=="/v2/serverless":
            return {"endpoints":[{"workers":{"min":self.min_workers}}],
                    "pagination":{"hasNextPage":False}}
        if path=="/v2/pods":
            return {"pods":self.pods,"pagination":{"hasNextPage":False}}
        if path.startswith("/v2/catalog/gpus?"):
            return {"gpus":[{"pool":"ADA_80_PRO","memory":80,
                             "name":"NVIDIA H100 80GB",
                             "price":{"serverless":self.rate},
                             "availability":"MEDIUM"}]}
        raise AssertionError("Unexpected provider endpoint")


class FakeStore:
    def __init__(self):
        self.client=self
        self.bucket="private-only"
        self.calls=[]
    def get_object(self,**kwargs):
        self.calls.append(kwargs)
        raise FileNotFoundError("test fixture missing")


class NativePreflightTests(unittest.TestCase):
    def test_missing_r2_not_allowed_to_spend(self):
        env={"GITHUB_REPOSITORY":"teslaeco/WORLDIFACT",
             "GITHUB_REF":"refs/heads/main","GITHUB_RUN_ATTEMPT":"1"}
        source=make_archive()
        p=FakeProvider()
        with patch("live_readiness_readonly.read_exact",side_effect=lambda store,key,*args:None):
            result=examine(FakeStore(),p,env)
        self.assertEqual(result["status"],"NO_GO")
        self.assertIn("PRIVATE_R2_FOUR_VIEW_MISSING",result["reasons"])
        self.assertEqual(result["gpuCreation"],0)
        self.assertEqual(result["providerPost"],0)
        self.assertTrue(all(x[0]=="GET" for x in p.calls))

    def test_draft_masks_never_approved(self):
        source=make_archive()
        result=classify_input(source,make_archive(mask=True,reviewed=False))
        self.assertEqual(result["source"],"HASH_VERIFIED_FOUR_VIEW")
        self.assertEqual(result["mask"],"HASH_VERIFIED_DRAFT")
        self.assertFalse(result["reviewed"])

    def test_review_flag_cannot_replace_missing_mask_files(self):
        source=make_archive()
        complete=make_archive(mask=True,reviewed=True)
        with zipfile.ZipFile(io.BytesIO(complete)) as z:
            content=io.BytesIO()
            with zipfile.ZipFile(content,"w") as out:
                for name in z.namelist():
                    if name != "back_mask.png":
                        out.writestr(name,z.read(name))
        with self.assertRaises(ReadinessError):
            classify_input(source,content.getvalue())

    def test_review_flag_cannot_replace_correct_view_manifest(self):
        source=make_archive()
        content=io.BytesIO()
        with zipfile.ZipFile(content,"w") as z:
            for view in ("front","three_quarter","right","back"):
                z.writestr(view+"_mask.png",b"fixture")
            z.writestr("manifest.json",json.dumps({
                "sourceSha256":SOURCE_SHA,"reviewedForeground":True,
                "masks":[{"view":"front"}]*4}))
        with self.assertRaises(ReadinessError):
            classify_input(source,content.getvalue())

    def test_runpod_live_pricing_math_and_no_pods(self):
        p=FakeProvider()
        result=gpu_readiness(p)
        self.assertEqual(result["h100"],"PRICED")
        self.assertEqual(result["rateUsdPerHour"],4.79)
        self.assertLess(result["modeled40MinUsd"],6)
        self.assertTrue(all(method=="GET" for method,_ in p.calls))

    def test_existing_pod_blocks(self):
        with self.assertRaises(ReadinessError):
            gpu_readiness(FakeProvider(pods=[{"id":"existing-owner-pod"}]))

    def test_always_on_worker_blocks(self):
        with self.assertRaises(ReadinessError):
            gpu_readiness(FakeProvider(min_workers=1))

    def test_unavailable_or_unpriced_h100_blocks(self):
        self.assertEqual(gpu_readiness(FakeProvider(rate=10))["h100"],
                         "NOT_AVAILABLE_OR_UNPRICED")

    def test_missing_trusted_main_blocks_before_secrets(self):
        env={"GITHUB_REPOSITORY":"teslaeco/WORLDIFACT",
             "GITHUB_REF":"refs/heads/fake","GITHUB_RUN_ATTEMPT":"1"}
        p=FakeProvider()
        with self.assertRaises(ReadinessError):
            examine(FakeStore(),p,env)
        self.assertEqual(p.calls,[])

    def test_malformed_zip_rejected(self):
        with self.assertRaises(ReadinessError):
            classify_input(b"notzip",None)


if __name__=="__main__":
    unittest.main()
