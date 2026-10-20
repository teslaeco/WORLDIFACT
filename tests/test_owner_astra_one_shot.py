"""No-network one-shot owner pilot tests. Never authorizes or charges provider calls."""
import importlib.util,json
from pathlib import Path
import unittest
from unittest.mock import patch

SOURCE=Path(__file__).resolve().parents[1]/"tools"/"owner_astra"/"one_shot_r2.py"
SPEC=importlib.util.spec_from_file_location("owner_astra_oneshot",SOURCE)
m=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)

UUID="23456789-1234-4234-8234-123456789abc"
def data():
    return {"schemaVersion":1,"operation":"OWNER_ASTRA_PLAN_ONCE",
        "operationId":UUID,"sourceSha256":m.SOURCE_SHA,
        "sourceMode":"TEXT_ONLY_NO_IMAGE_CLAIM","maxModeledAstraUsd":0.50,
        "maxGpuCreation":0,"allowRetries":False,"approvedByOwner":True}

class FakeStore:
    bucket="worldifact-artifacts"
    def __init__(self):
        self.contents={}
        self.writes=0
    def create_json(self,key,obj):
        if key in self.contents:return False
        self.contents[key]=json.dumps(obj,ensure_ascii=False,separators=(",",":")).encode()
        self.writes+=1
        return True
    def read(self,key,limit):
        return self.contents.get(key)

class Tests(unittest.TestCase):
    def test_claim_allows_only_one_paid_op(self):
        st=FakeStore()
        with self.assertRaisesRegex(ValueError,"ALREADY_CLAIMED_OR_UNCERTAIN_NO_RETRY"):
            m.admission(st,data())
            m.admission(st,data())
        self.assertEqual(st.writes,1)
        self.assertTrue(next(iter(st.contents)).endswith("paid-dispatch-claim.json"))
    def test_safe_readback_and_no_geometry_claim(self):
        st=FakeStore()
        info=data()
        m.admission(st,info)
        result={"agent":"WORLDIFACT_NATIVE_AGENT_P0","operationId":UUID,"mode":"live",
                "execution":{"gpuStarted":False},
                "provenance":{"geometry":"NOT_GENERATED"},
                "providerUsage":{"model":"gpt-6-astra","attemptReserved":True,
                                 "inputTokens":1200,"outputTokens":350,"responseId":"resp_test001"},
                "plan":{"steps":["Review input","Plan GAME and MAKE"]}}
        receipt=m.store_result(st,info,result)
        self.assertEqual(receipt["status"],"ASTRA_PLAN_PERSISTED")
        self.assertTrue(receipt["privateR2Stored"])
        self.assertFalse(receipt["actual3dModel"])
        self.assertEqual(st.writes,2)
    def test_no_false_gpu_success(self):
        st=FakeStore()
        result={"agent":"WORLDIFACT_NATIVE_AGENT_P0","operationId":UUID,"mode":"live",
                "execution":{"gpuStarted":True},"provenance":{"geometry":"NOT_GENERATED"}}
        with self.assertRaisesRegex(ValueError,"FALSE_GPU_CLAIM"):
            m.store_result(st,data(),result)
    def test_strict_protected_context(self):
        env={"GITHUB_REPOSITORY":"teslaeco/WORLDIFACT","GITHUB_EVENT_NAME":"push",
             "GITHUB_REF":"refs/heads/main","GITHUB_RUN_ATTEMPT":"1"}
        m.verify_context(env)
        for field,bad in [("GITHUB_RUN_ATTEMPT","2"),("GITHUB_REF","refs/heads/evil"),
                          ("GITHUB_EVENT_NAME","workflow_dispatch")]:
            with self.assertRaises(ValueError):
                m.verify_context({**env,field:bad})
    def test_marker_rejects_changed_provider_budget(self):
        marker=data()
        with patch.object(m,"MARKER") as p:
            p.read_text.return_value=json.dumps(marker)
            self.assertEqual(m.marker(),marker)
            marker["maxModeledAstraUsd"]=6.0
            p.read_text.return_value=json.dumps(marker)
            with self.assertRaisesRegex(ValueError,"UNREVIEWED_OWNER_MARKER"):
                m.marker()

if __name__=="__main__":unittest.main()
