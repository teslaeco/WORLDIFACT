"""Offline one-shot Meshy/R2 security tests. No real API, GPU, or purchases."""
import hashlib
import io
import json
import pathlib
import sys
import unittest
import zipfile
from PIL import Image

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"tools"/"general3d"))
from meshy_multiview_once import (
    VIEW_NAMES, PREFIX, CONFIRMATION, Refused, accept_env, decode_four_views,
    read_source_archive, run_once,
)
from meshy_multiview_gateway import MeshyGateway,MeshyError
from multiview_provider_contract import build_meshy_payload,prepare_meshy


def archive_bytes():
    rows=[]
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w") as archive:
        for i,role in enumerate(VIEW_NAMES):
            p=io.BytesIO()
            Image.new("RGB",(256,256),(10+i*30,50,200-i*30)).save(p,"PNG")
            raw=p.getvalue()
            name=role+".png"
            archive.writestr(name,raw)
            rows.append({"view":role,"name":name,"sha256":hashlib.sha256(raw).hexdigest()})
        archive.writestr("manifest.json",json.dumps({
            "project":"WORLDIFACT","variant":"RAPPER_MULTI_VIEW","views":rows}))
    return buf.getvalue()


class Store:
    def __init__(self,raw):
        self.raw=raw
        self.records={}
        self.claims={}
    def read(self,key,limit):
        return self.raw if key.startswith(PREFIX) and len(self.raw)<=limit else None
    def create_json(self,key,value):
        if key in self.records:return False
        self.records[key]=value
        return True


class Gateway:
    def __init__(self):
        self.submissions=0
        self.balances=0
    def balance(self):
        self.balances+=1
        return 40
    def submit_once(self,payload):
        assert payload["texture_resolution"]=="8k"
        self.submissions+=1
        return "018a210d-8ba4-705c-b111-1f1776f7f578"
    def task(self,task_id):
        return {"id":task_id,"status":"FAILED","consumed_credits":0}


class MeshyRunTests(unittest.TestCase):
    def test_exact_archive_reconstructs_four_real_view_data_uris(self):
        raw=archive_bytes()
        store=Store(raw)
        identity={"sourceKey":PREFIX+"demo.zip","sha256":hashlib.sha256(raw).hexdigest(),"runId":"123456789"}
        self.assertEqual(read_source_archive(store,identity["sourceKey"],identity["sha256"]),raw)
        images=decode_four_views(raw)
        self.assertEqual([x.view for x in images],list(VIEW_NAMES))
        self.assertTrue(all(u.startswith("data:image/png;base64,") for u in
                            build_meshy_payload(prepare_meshy(images),images)["image_urls"]))

    def test_manifest_tamper_rejected(self):
        raw=archive_bytes()
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            manifest=json.loads(z.read("manifest.json"))
        manifest["views"][0]["sha256"]="0"*64
        out=io.BytesIO()
        with zipfile.ZipFile(out,"w") as new:
            with zipfile.ZipFile(io.BytesIO(raw)) as original:
                for name in original.namelist():
                    new.writestr(name,json.dumps(manifest) if name=="manifest.json" else original.read(name))
        with self.assertRaises(Refused):decode_four_views(out.getvalue())

    def test_no_paid_retry_when_provider_reports_failed(self):
        raw=archive_bytes();store=Store(raw);gateway=Gateway()
        identity={"sourceKey":PREFIX+"demo.zip","sha256":hashlib.sha256(raw).hexdigest(),"runId":"123456789"}
        with self.assertRaisesRegex(Refused,"PROVIDER_TERMINAL_FAILURE"):
            run_once(store,gateway,identity,clock=lambda:0,sleep=lambda t:None)
        self.assertEqual(gateway.submissions,1)
        with self.assertRaisesRegex(Refused,"PAID_ATTEMPT_EXISTS"):
            run_once(store,Gateway(),identity,clock=lambda:0,sleep=lambda t:None)
        self.assertIn("one-shot-claim.json",next(iter(store.records)))

    def test_env_requires_explicit_40_credit_consent_and_main(self):
        env={"GITHUB_REPOSITORY":"teslaeco/WORLDIFACT","GITHUB_REF":"refs/heads/main",
             "GITHUB_RUN_ATTEMPT":"1","GITHUB_RUN_ID":"123456789",
             "MESHY_CONFIRMATION":CONFIRMATION,"MESHY_MAX_CREDITS":"40",
             "MESHY_ARCHIVE_SHA256":"1"*64,"MESHY_ARCHIVE_KEY":PREFIX+"demo.zip",
             "MESHY_API_KEY":"secretforTESTING"}
        self.assertEqual(accept_env(env)["runId"],"123456789")
        env["GITHUB_REF"]="refs/heads/untrusted"
        with self.assertRaises(Refused):accept_env(env)

    def test_gateway_blocks_untrusted_urls_and_empty_key(self):
        with self.assertRaises(MeshyError):MeshyGateway("")
        g=MeshyGateway("testkey000000")
        for url in ("https://evil.example/anything","http://assets.meshy.ai/foo",
                    "https://assets.meshy.ai.evil.example/model.glb"):
            with self.assertRaisesRegex(MeshyError,"UNTRUSTED_ASSET_HOST"):
                g.download_to(url,pathlib.Path("/tmp/should-never-exist.glb"))


if __name__=="__main__":unittest.main()
