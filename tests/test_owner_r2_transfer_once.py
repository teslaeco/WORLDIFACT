"""Safe source staging smoke tests. No private source images in public Git."""
from __future__ import annotations
import importlib.util
import hashlib
from pathlib import Path
from unittest.mock import patch
import unittest

SRC=Path(__file__).resolve().parents[1]/"tools"/"native_multiview"/"owner_r2_transfer_once.py"
SPEC=importlib.util.spec_from_file_location("owner_relay",SRC)
m=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)

class FakeS3:
    def __init__(self,owner):
        self.owner=owner
        self.writes=0
    def put_object(self,*,Bucket,Key,Body,ContentLength,ContentType,Metadata,IfNoneMatch):
        assert Bucket=="worldifact-artifacts"
        assert IfNoneMatch=="*"
        assert Key not in self.owner.objects
        assert ContentLength==len(Body)
        assert Metadata["sha256"]==m.digest(Body)
        self.owner.objects[Key]=Body
        self.writes+=1

class Store:
    bucket="worldifact-artifacts"
    def __init__(self):
        self.objects={}
        self.client=FakeS3(self)
    def read(self,key,limit):
        raw=self.objects.get(key)
        if raw is not None and len(raw)>limit:raise ValueError("TOO_BIG")
        return raw

class Tests(unittest.TestCase):
    def test_transfer_rejects_wrong_hash_before_zip_decoder(self):
        with self.assertRaisesRegex(m.Rejected,"TRANSFER_SHA_OR_SIZE_CHANGED"):
            m.verify_bundle(b"not a private owner package")
    def test_two_object_write_once_and_readback(self):
        store=Store()
        raw=b"source-transfer-fixture"
        files={m.SOURCE_NAME:b"source-stable",m.MASK_NAME:b"mask-stable"}
        store.objects[m.NAME]=raw
        with patch.object(m,"SHA",hashlib.sha256(raw).hexdigest()),\
             patch.object(m,"BYTES",len(raw)),\
             patch.object(m,"verify_bundle",return_value=files):
            receipt=m.relay(store)
            self.assertEqual(receipt["status"],"OWNER_RAPPER_FOUR_VIEW_AND_REVIEWED_MASKS_R2_VERIFIED")
            self.assertEqual(store.client.writes,2)
            self.assertFalse(receipt["modelGenerated"])
            second=m.relay(store)
            self.assertEqual(second["r2Writes"],0)
            self.assertEqual(store.client.writes,2)
    def test_existing_conflicting_source_refused_without_overwrite(self):
        store=Store()
        store.objects[m.PREFIX+"name.zip"]=b"wrong"
        with self.assertRaisesRegex(m.Rejected,"IMMUTABLE_OBJECT_CONFLICT"):
            m.put_once(store,m.PREFIX+"name.zip",b"right")
        self.assertEqual(store.client.writes,0)
    def test_missing_input_never_writes(self):
        with self.assertRaisesRegex(m.Rejected,"OWNER_TRANSFER_NOT_UPLOADED"):
            m.relay(Store())
    def test_readback_digest_checked(self):
        store=Store()
        store.objects["x"]=b"corrupted"
        with self.assertRaisesRegex(m.Rejected,"PRIVATE_R2_SHA_CHANGED"):
            m.read_exact(store,"x",9,hashlib.sha256(b"different").hexdigest(),"MISSING")
    def test_run_scope_no_pr_replay_or_retry(self):
        store=Store()
        env={"GITHUB_REPOSITORY":"teslaeco/WORLDIFACT",
             "GITHUB_REF":"refs/heads/main","GITHUB_EVENT_NAME":"push","GITHUB_RUN_ATTEMPT":"1"}
        with patch.object(m,"relay",return_value={"status":"MOCK_NO_WRITE"}) as relay:
            self.assertEqual(m.run(env,store)["status"],"MOCK_NO_WRITE")
            relay.assert_called_once()
        for delta in ({"GITHUB_RUN_ATTEMPT":"2"},{"GITHUB_REF":"refs/pull/1"},
                      {"GITHUB_EVENT_NAME":"workflow_dispatch"}):
            with self.assertRaisesRegex(m.Rejected,"PRODUCTION_FIRST_ATTEMPT_ONLY"):
                m.run({**env,**delta},store)

if __name__=="__main__":unittest.main()
