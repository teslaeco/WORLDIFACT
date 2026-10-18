"""Offline tests for strict H100 all-or-nothing durable checkpoint closeout."""
import hashlib
import json
import unittest
from tools.runpod_h100_print import persistence_gate as g

SCOPE="a"*64
JOB="12345678-1234-4123-8123-123456789abc"
FINGERPRINT="b"*64
REVISION="astra-runpod-blender-h100-print-v2"
PREFIX=f"jobs/{SCOPE}/{JOB}/"


def fixture(exported=False):
    files=g.BASE | (g.MAKE if exported else set())
    artifacts=[{"key":PREFIX+name,"bytes":64,"sha256":hashlib.sha256(name.encode()).hexdigest(),
                "mime":g.MIMES[name]} for name in sorted(files)]
    return {"revision":REVISION,"jobId":JOB,"fingerprint":FINGERPRINT,
            "state":"REVIEW_REQUIRED","inferenceAttempts":1,
            "referenceSha256":g.V2_OWNER_REFERENCE_SHA,"automaticRetryAllowed":False,
            "visualAccepted":False,"supplierAccepted":False,"printReady":False,
            "makeStatus":"REVIEW_REQUIRED" if exported else "REFUSED",
            "makeArtifactsExported":exported,"artifacts":artifacts}


class FakeClient:
    def __init__(self,by_key):self.objects=by_key
    def head_object(self,*,Bucket,Key):
        if Key not in self.objects:raise LookupError()
        item=self.objects[Key]
        return {"ContentLength":item["bytes"],"ContentType":item["mime"],
                "Metadata":{"sha256":item["sha256"]}}


class Store:
    def __init__(self,receipt):
        self.bucket="private-tests"
        self.client=FakeClient({x["key"]:x for x in receipt["artifacts"]})
        self.proofs={}
        for item in receipt["artifacts"]:
            name=item["key"][len(PREFIX):]
            self.proofs[PREFIX+"checkpoints/"+name+".json"]=json.dumps({
                "revision":REVISION,"jobId":JOB,"fingerprint":FINGERPRINT,
                "state":"ARTIFACT_DURABLE","artifact":item
            }).encode()
    def read(self,key,maximum):
        return self.proofs.get(key)


class H100Gate(unittest.TestCase):
    def call(self,r,store=None):
        return g.verify_remote(store or Store(r),r,SCOPE,JOB,FINGERPRINT,REVISION)
    def test_complete_game_only(self):
        r=fixture()
        self.assertEqual(self.call(r)["objects"],18)
        self.assertEqual(self.call(r)["makeStatus"],"REFUSED")
    def test_old_job_identity_rejected_even_if_has_new_source_hash(self):
        with self.assertRaisesRegex(g.CloseoutRejected,"NEW_V2_IDENTITY_REQUIRED"):
            g.inspect_result(fixture(),g.V1_SCOPE,g.V1_JOB_ID,FINGERPRINT,REVISION)

    def test_old_v1_revision_rejected(self):
        with self.assertRaisesRegex(g.CloseoutRejected,"NEW_V2_IDENTITY_REQUIRED"):
            g.inspect_result(fixture(),SCOPE,JOB,FINGERPRINT,g.V1_REVISION)

    def test_missing_or_mutated_reference_rejected(self):
        for invalid in (None,g.V1_SCOPE,"c"*64):
            record=fixture()
            if invalid is None:record.pop("referenceSha256")
            else:record["referenceSha256"]=invalid
            with self.subTest(invalid=invalid),self.assertRaisesRegex(
                    g.CloseoutRejected,"RESULT_MISSING_OR_FAILED"):
                self.call(record)

    def test_missing_or_nonboolean_no_retry_refused(self):
        for invalid in (None,True,1,"false","0"):
            record=fixture()
            if invalid is None:record.pop("automaticRetryAllowed")
            else:record["automaticRetryAllowed"]=invalid
            with self.subTest(invalid=invalid),self.assertRaisesRegex(
                    g.CloseoutRejected,"RESULT_MISSING_OR_FAILED"):
                self.call(record)

    def test_complete_make(self):
        self.assertEqual(self.call(fixture(True))["objects"],22)
    def test_missing_source_blend(self):
        r=fixture()
        r["artifacts"]=[x for x in r["artifacts"] if x["key"]!=PREFIX+"outputs/source.blend"]
        with self.assertRaisesRegex(g.CloseoutRejected,"INCOMPLETE_ARTIFACT_SET"):self.call(r)
    def test_bad_sha(self):
        r=fixture();r["artifacts"][0]["sha256"]="not-a-hash"
        with self.assertRaisesRegex(g.CloseoutRejected,"INVALID_ARTIFACT_METADATA"):self.call(r)
    def test_incomplete_make_group(self):
        r=fixture(True);r["artifacts"].pop()
        with self.assertRaisesRegex(g.CloseoutRejected,"INCOMPLETE_ARTIFACT_SET"):self.call(r)
    def test_different_job(self):
        r=fixture();r["artifacts"][0]["key"]="jobs/"+("f"*64)+"/"+JOB+"/outputs/game.glb"
        with self.assertRaisesRegex(g.CloseoutRejected,"ARTIFACT_SCOPE_CHANGED"):self.call(r)
    def test_unverified_remote(self):
        r=fixture();store=Store(r);key=r["artifacts"][0]["key"]
        store.client.objects[key]={**store.client.objects[key],"bytes":63}
        with self.assertRaisesRegex(g.CloseoutRejected,"REMOTE_OBJECT_NOT_DURABLE"):self.call(r,store)
    def test_missing_checkpoint(self):
        r=fixture();store=Store(r)
        store.proofs.pop(next(iter(store.proofs)))
        with self.assertRaisesRegex(g.CloseoutRejected,"MISSING_CHECKPOINT_RECEIPT"):self.call(r,store)
    def test_tampered_checkpoint(self):
        r=fixture();store=Store(r);key=next(iter(store.proofs))
        record=json.loads(store.proofs[key]);record["fingerprint"]="c"*64
        store.proofs[key]=json.dumps(record).encode()
        with self.assertRaisesRegex(g.CloseoutRejected,"CHECKPOINT_IDENTITY_OR_HASH_CHANGED"):self.call(r,store)
    def test_bad_print_approval(self):
        r=fixture();r["printReady"]=True
        with self.assertRaisesRegex(g.CloseoutRejected,"FALSE_MANUFACTURING_OR_VISUAL_APPROVAL"):self.call(r)
    def test_failed_result(self):
        r=fixture();r["state"]="FAILED_RECONCILE"
        with self.assertRaisesRegex(g.CloseoutRejected,"RESULT_MISSING_OR_FAILED"):self.call(r)
    def test_exact_names(self):
        r=fixture()
        r["artifacts"][0]["key"]=PREFIX+"outputs/not-my-model.obj"
        with self.assertRaisesRegex(g.CloseoutRejected,"DUPLICATE_OR_UNKNOWN_ARTIFACT"):self.call(r)


if __name__=="__main__":unittest.main()
