"""Read-only S3 inventory regressions; no credentials, network or customer objects."""
import importlib.util
import io
import os
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

script = Path(__file__).resolve().parents[1] / 'scripts/r2-inventory-readonly-20261022.py'
spec = importlib.util.spec_from_file_location('inventory', script)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)
CONF = {
    'ARTIFACT_S3_ENDPOINT': 'https://' + 'a'*32 + '.r2.cloudflarestorage.com',
    'ARTIFACT_BUCKET': 'worldifact-artifacts', 'ARTIFACT_REGION': 'auto',
    'ARTIFACT_ACCESS_KEY_ID': 'DUMMY_KEY', 'ARTIFACT_SECRET_ACCESS_KEY': 'DUMMY_SECRET'
}

class Fake:
    def __init__(self, responses):
        self.responses = responses
        self.requests = []
    def list_objects_v2(self, **args):
        self.requests.append(args)
        return self.responses.pop(0)

def obj(key, size):
    return {'Key':key, 'Size':size}

class Cases(unittest.TestCase):
    def test_inventory_uses_only_list_and_groups_no_customer_keys(self):
        f = Fake([{'IsTruncated':True,'NextContinuationToken':'t1',
                   'Contents':[obj('jobs/SECRET-UID/1/original.glb',149_081_120), obj('ops/health/a',200)]},
                  {'IsTruncated':False,'Contents':[obj('anything/else',23), obj('jobs/SECRET-UID/1/map.png',83_414_076)]}])
        report = audit.run(CONF, f)
        self.assertTrue(report['complete'])
        self.assertEqual(report['bytes'],149_081_120+83_414_076+223)
        self.assertEqual(report['groups']['models']['objects'],2)
        self.assertEqual(report['groups']['operations']['objects'],1)
        self.assertEqual(report['groups']['other']['objects'],1)
        self.assertEqual(report['customerObjectsChanged'],0)
        self.assertEqual(report['gpuCalls'],0)
        self.assertNotIn('SECRET-UID',str(report))
        self.assertEqual(f.requests[0],{'Bucket':'worldifact-artifacts','MaxKeys':500})
        self.assertEqual(f.requests[1]['ContinuationToken'],'t1')

    def test_partial_or_broken_pagination_never_claims_complete(self):
        f = Fake([{'IsTruncated':True,'Contents':[], 'NextContinuationToken':'same'},
                  {'IsTruncated':True,'Contents':[], 'NextContinuationToken':'same'}])
        with self.assertRaises(audit.Refusal):
            audit.run(CONF,f)
        for data in ({'IsTruncated':True,'Contents':[]},
                     {'IsTruncated':False,'Contents':[obj('A',-1)]},
                     {'IsTruncated':False,'Contents':[obj('A',True)]},
                     {'IsTruncated':False,'Contents':[obj('A',1),obj('A',1)]}):
            with self.subTest(data=data),self.assertRaises(audit.Refusal):
                audit.run(CONF,Fake([data]))

    def test_empty_bucket_is_zero_only_after_complete_success(self):
        report=audit.run(CONF,Fake([{'IsTruncated':False,'Contents':[]}]))
        self.assertEqual(report['objects'],0)
        self.assertTrue(report['verified'])

    def test_missing_env_and_wrong_bucket_refuse_before_api_call(self):
        for k,v in [('ARTIFACT_BUCKET','other'),('ARTIFACT_REGION','x'),
                    ('ARTIFACT_ACCESS_KEY_ID',''),('ARTIFACT_S3_ENDPOINT','http://wrong.host')]:
            f=Fake([])
            with self.assertRaises(audit.Refusal):
                audit.run({**CONF,k:v},f)
            self.assertEqual(f.requests,[])

    def test_error_does_not_echo_secrets_keys_or_storage_prefixes(self):
        bad={**CONF,'ARTIFACT_BUCKET':'other'}
        out=io.StringIO()
        with patch.dict(os.environ,bad,clear=True),redirect_stdout(out):
            self.assertEqual(audit.main(),2)
        for secret in (bad['ARTIFACT_S3_ENDPOINT'],bad['ARTIFACT_ACCESS_KEY_ID'],bad['ARTIFACT_SECRET_ACCESS_KEY']):
            self.assertNotIn(secret,out.getvalue())
        self.assertIn('"verified": false',out.getvalue())
if __name__=='__main__':
    unittest.main()
