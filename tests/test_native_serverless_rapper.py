"""Native GPU admission: contract tests without actual GPU, cost or external network."""
from __future__ import annotations
import importlib.util,hashlib,os,sys,tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"/"native_multiview"))
sys.path.insert(0,str(ROOT/"tools"/"runpod_worker"))
from source_contract import SourceReceipt, ImageRecord
SPEC=importlib.util.spec_from_file_location("worldifact_gpu_serverless",ROOT/"tools"/"native_multiview"/"serverless_entry.py")
m=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)
ID="12345678-1234-4234-8234-123456789abc"

def job():
    return {"operation":"WORLDIFACT_NATIVE_RAPPER_4VIEWS_V1","operationId":ID,
        "sourceSha256":m.SOURCE_SHA,"maskSha256":m.MASK_SHA,"maxModeledGpuUsd":6}

class FakeStore:
    def __init__(self):
        self.data={}
        self.claim_calls=0
        self.files=[]
    def read(self,key,limit):
        if key.endswith(m.SOURCE_NAME):return b"source"
        if key.endswith(m.MASK_NAME):return b"masks"
        return self.data.get(key)
    def create_json(self,key,value):
        self.claim_calls+=1
        if key in self.data:return False
        self.data[key]=value
        return True
    def put_file(self,key,path,mime):
        self.files.append((key,path.name,mime))
        return {"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}

class NativeTests(unittest.TestCase):
    def test_fixed_scope_refuses_unapproved_inputs(self):
        m.accept(job())
        for patchdata in ({"sourceSha256":"f"*64},{"maskSha256":"e"*64},
                          {"maxModeledGpuUsd":7},{"operationId":"not-a-uuid"},
                          {"operation":"other"},{"someInjectedKey":"http://evil.example"}):
            with self.assertRaises(m.Abort):
                m.accept({**job(),**patchdata})
    def test_without_license_and_enable_no_r2_or_gpu(self):
        st=FakeStore()
        with patch.dict(os.environ,{"WORLDIFACT_NATIVE_H100_ENABLE":"DISABLED",
                                    "WORLDIFACT_GPU_LICENSES_APPROVED":"false"}):
            with self.assertRaisesRegex(m.Abort,"PAID_GPU_JOB_NOT_ENABLED"):
                m.run_once(job(),st)
        self.assertEqual(st.claim_calls,0)
    def test_missing_source_prevents_claim_or_weight_download(self):
        st=FakeStore()
        with patch.dict(os.environ,{"WORLDIFACT_NATIVE_H100_ENABLE":"OWNER_EXPLICIT_ENABLE",
                                    "WORLDIFACT_GPU_LICENSES_APPROVED":"true"}),\
             patch.object(m,"verified_blob",side_effect=m.Abort("PRIVATE_SOURCE_MISSING_OR_HASH_MISMATCH")):
            with self.assertRaisesRegex(m.Abort,"PRIVATE_SOURCE_MISSING_OR_HASH_MISMATCH"):
                m.run_once(job(),st,model_stage=lambda p:self.fail("GPU/weights should not run"))
        self.assertEqual(st.claim_calls,0)
        self.assertFalse(st.files)
    def test_approved_native_candidate_uploaded_only_after_validated_4views(self):
        store=FakeStore()
        class Source:
            views=[type("V",(),{"name":n+".png","pixels":b"png", "view":n}) for n in ("front","three_quarter","right","back")]
        def exporter(source,masks,result,out):
            self.assertEqual(result,"mocked-predictions")
            out.mkdir()
            for filename in ("candidate_game_geometry.glb","multiview_points.ply","receipt.json"):
                (out/filename).write_bytes((filename*12).encode())
            return {"geometry":"GAME_CANDIDATE_NEEDS_VISUAL_QA",
                    "make":"NOT_VALIDATED_NOT_PRINT_READY","pbr":"NOT_GENERATED"}
        with patch.dict(os.environ,{"WORLDIFACT_NATIVE_H100_ENABLE":"OWNER_EXPLICIT_ENABLE",
                                    "WORLDIFACT_GPU_LICENSES_APPROVED":"true"}),\
             patch.object(m,"verified_blob",side_effect=[b"source",b"masks",b"source",b"masks"]),\
             patch.object(m,"prepare_archive",return_value=Source()),\
             patch.object(m,"prepare_mask_bundle",return_value=("mask-a","mask-b","mask-c","mask-d")),\
             patch.object(m,"create_geometry_candidate",side_effect=exporter):
            got=m.run_once(job(),store,
                           model_stage=lambda p:None,
                           inference=lambda paths,model:("mocked-predictions" if len(paths)==4 else self.fail("bad input")))
            self.assertEqual(got["viewCount"],4)
            self.assertEqual(got["status"],"NATIVE_GPU_GEOMETRY_CANDIDATE_PERSISTED")
            self.assertEqual(got["pbr8K"],"NOT_GENERATED")
            self.assertFalse(got["visualAccepted"])
            self.assertEqual(len(store.files),3)
            self.assertEqual(store.claim_calls,1)
            with self.assertRaisesRegex(m.Abort,"GPU_DISPATCH_ALREADY_CLAIMED_NO_RETRY"):
                m.run_once(job(),store,model_stage=lambda p:self.fail("duplicate job"))
    def test_handler_never_fakes_gpu_success(self):
        with patch.object(m.S3Store,"from_env",return_value=FakeStore()),\
             patch.dict(os.environ,{"WORLDIFACT_NATIVE_H100_ENABLE":"DISABLED"}):
            result=m.handler({"input":job()})
            self.assertEqual(result["status"],"NO_GO")
            self.assertFalse(result["modelGenerated"])
            self.assertTrue(result["noRetry"])
            self.assertEqual(m.handler({"input":{"operation":"fake"}})["status"],"NO_GO")

if __name__=="__main__":
    unittest.main()
