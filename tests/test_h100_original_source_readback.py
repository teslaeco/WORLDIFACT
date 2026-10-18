"""Offline exact, immutable H100 GLB/BLEND readback tests."""
import hashlib
import json
import unittest
from tools.runpod_h100_print import recover_original_sources as recovery, collect

PREFIX=f"jobs/{recovery.SCOPE}/{recovery.JOB_ID}/"


def valid_result():
    specs=[]
    for name in sorted(collect.BASE):
        mime=collect.ARTIFACT_TYPES[name]
        specs.append({"key":PREFIX+name,"bytes":120000 if name in recovery.SELECTION else 2000,
            "sha256":hashlib.sha256(name.encode()).hexdigest(),"mime":mime})
    return {"state":"REVIEW_REQUIRED","jobId":recovery.JOB_ID,"makeStatus":"REFUSED",
            "makeArtifactsExported":False,"inferenceAttempts":1,"artifacts":specs}


class Recovery(unittest.TestCase):
    def run_validate(self,result,patch_hash=True):
        raw=json.dumps(result).encode()
        original=recovery.PREVIOUS_FINAL_SHA
        try:
            if patch_hash:
                recovery.PREVIOUS_FINAL_SHA=hashlib.sha256(raw).hexdigest()
            return recovery.validate_result(raw)
        finally:
            recovery.PREVIOUS_FINAL_SHA=original

    def test_exact_two_sources_only(self):
        result=self.run_validate(valid_result())
        self.assertEqual([x["file"] for x in result],
                         ["outputs/source.blend","raw/original.glb"])
    def test_result_hash_change_refused(self):
        with self.assertRaisesRegex(recovery.RecoveryBlocked,"PREVIOUS_RESULT_HASH_CHANGED"):
            self.run_validate(valid_result(),patch_hash=False)
    def test_partial_worker_refused(self):
        r=valid_result();r["state"]="FAILED_RECONCILE"
        with self.assertRaisesRegex(recovery.RecoveryBlocked,"PREVIOUS_RESULT_IDENTITY_CHANGED"):
            self.run_validate(r)
    def test_missing_original_file_refused(self):
        r=valid_result();r["artifacts"]=[x for x in r["artifacts"] if not x["key"].endswith("source.blend")]
        with self.assertRaisesRegex(recovery.RecoveryBlocked,"ORIGINAL_ARTIFACTS_INCOMPLETE"):
            self.run_validate(r)
    def test_cross_job_refused(self):
        r=valid_result()
        next(x for x in r["artifacts"] if x["key"].endswith("source.blend"))["key"]="jobs/"+"c"*64+"/"+recovery.JOB_ID+"/outputs/source.blend"
        with self.assertRaises(Exception):
            self.run_validate(r)

if __name__=="__main__":unittest.main()
