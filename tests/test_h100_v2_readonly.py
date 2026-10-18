"""Offline H100 V2 preflight secret-name/source and GET-only regressions."""
import json
from pathlib import Path
import unittest
from tools.runpod_h100_print import preflight_v2_readonly as p

ROOT=Path(__file__).resolve().parents[1]
MARKER=json.loads((ROOT/"ops/H100_ROBOT_V2_OWNER_REFERENCE_20261018.json").read_text())
ENV={name:"TEST_NOT_REAL_SECRET" for name in (*p.SECRETS,*p.VARS)}

class API:
    def __init__(self,endpoints=None,pods=None,volumes=None,health=None):
        self.calls=[];self.endpoints=endpoints or [];self.pods=pods or [];self.volumes=volumes or []
        self.health=health or {"jobs":{"inQueue":0,"inProgress":0}}
    def request(self,origin,method,path):
        self.calls.append(method)
        assert method=="GET"
        if path=="/v2/serverless":return {"endpoints":self.endpoints,"pagination":{"hasNextPage":False}}
        if path=="/v2/pods":return {"pods":self.pods,"pagination":{"hasNextPage":False}}
        if path=="/v2/network-volumes":return {"networkVolumes":self.volumes,"pagination":{"hasNextPage":False}}
        if path.endswith("/health"):return self.health
        return {"gpus":[{"pool":"ADA_80_PRO","memory":80,"name":"NVIDIA H100 80GB"}]}
class Store:
    def __init__(self,sha=p.GAME_SHA):self.sha=sha;self.keys=[]
    def head_object(self,*,Bucket,Key):
        self.keys.append(Key)
        return {"ContentLength":p.GAME_BYTES,"Metadata":{"sha256":self.sha}}

class Audit(unittest.TestCase):
    def test_reference_is_new_and_blocked(self):p.check_input(MARKER)
    def test_previous_image_cannot_pass_as_new(self):
        m=json.loads(json.dumps(MARKER))
        m["reference"]["sha256"]=m["baseline"]["originalInputSha256"]
        with self.assertRaisesRegex(p.ReadOnlyPreflightError,"OWNER_NEW_SOURCE_NOT_ADMITTED"):p.check_input(m)
    def test_unverified_upload_cannot_pass(self):
        m=json.loads(json.dumps(MARKER));m["reference"]["sourceImageUploadedToR2"]=True
        with self.assertRaisesRegex(p.ReadOnlyPreflightError,"OWNER_NEW_SOURCE_NOT_ADMITTED"):p.check_input(m)
    def test_missing_secret(self):
        env=dict(ENV);env.pop("RUNPOD_API_KEY")
        with self.assertRaisesRegex(p.ReadOnlyPreflightError,"MISSING_RUNPOD_OR_R2_SECRET"):p.check_presence(env)
    def test_readonly_gets_and_previous_game_verified(self):
        api=API();store=Store()
        result=p.evidence(ENV,api,store)
        self.assertEqual(api.calls,["GET"]*7)
        self.assertEqual(result["podCount"],0)
        self.assertTrue(result["oldGameExactPrivateHeadVerified"])
        self.assertFalse(result["h100V2ReadyToDispatch"])
    def test_existing_billed_pod_blocks_production_preflight(self):
        with self.assertRaisesRegex(Exception,"PODS_OR_NETWORK_VOLUMES_REQUIRE_REVIEW"):
            p.evidence(ENV,API(pods=[{"id":"hidden"}]),Store())

    def test_existing_network_volume_blocks_preflight(self):
        with self.assertRaisesRegex(Exception,"PODS_OR_NETWORK_VOLUMES_REQUIRE_REVIEW"):
            p.evidence(ENV,API(volumes=[{"id":"hidden"}]),Store())

    def test_nonzero_minimum_worker_blocks_preflight(self):
        with self.assertRaisesRegex(Exception,"ALWAYS_ON_ENDPOINT_REQUIRES_REVIEW"):
            p.evidence(ENV,API(endpoints=[{"workers":{"min":1}}]),Store())

    def test_busy_previous_endpoint_blocks_preflight(self):
        from tools.runpod_owner_v3.execute import PREVIOUS_ENDPOINT
        endpoint={"id":PREVIOUS_ENDPOINT,"name":"WORLDIFACT-3D-FLEX","workers":{"min":0}}
        with self.assertRaisesRegex(Exception,"PREVIOUS_ENDPOINT_BUSY_OR_UNKNOWN"):
            p.evidence(ENV,API(endpoints=[endpoint],
                        health={"jobs":{"inQueue":0,"inProgress":1}}),Store())

    def test_storage_hash_refusal(self):
        with self.assertRaisesRegex(p.ReadOnlyPreflightError,"OLD_GAME_PRIVATE_STORAGE_CHANGED"):
            p.evidence(ENV,API(),Store("a"*64))
if __name__=="__main__":unittest.main()
