"""New preview must never select an earlier job or grant manufacturing approval."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from tools.runpod_h100_print import publish_front_print as publish


class FrontPublication(unittest.TestCase):
    def test_old_model_is_rejected_before_storage_access(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker=Path(tmp)/'marker.json'
            marker.write_text(json.dumps({'jobId':'44de88be-b2a4-4ff7-8d59-4eb0af9496da'}))
            with patch.object(publish,'MARKER',marker),patch.object(publish.S3Store,'from_env') as storage:
                with self.assertRaises(AssertionError):publish.package(Path(tmp)/'output')
                storage.assert_not_called()

    def test_unrelated_scope_is_rejected_before_storage_access(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker=Path(tmp)/'marker.json'
            marker.write_text(json.dumps({'jobId':'d64ab0c5-d386-4ac4-8171-18d5b4d13d48','scope':'0'*64}))
            with patch.object(publish,'MARKER',marker),patch.object(publish.S3Store,'from_env') as storage:
                with self.assertRaises(AssertionError):publish.package(Path(tmp)/'output')
                storage.assert_not_called()

    def test_refused_make_has_no_download_or_approval(self):
        marker={'id':'robot-front-print-v2','display':{'title':'New reconstruction','summary':'Review required','notes':[]},
                'publicationReview':{'reviewedAt':'2026-10-18T21:00:00Z'},
                'qa':{'game':{},'make':{'status':'REFUSED'}}}
        assets={name:{} for name in publish.prior.PUBLIC_BASE}
        m=publish.manifest(marker,assets)
        self.assertEqual(m['id'],'robot-front-print-v2')
        self.assertTrue(all(v is False for v in m['approvals'].values()))
        self.assertIsNone(m['models']['make']['asset'])
        self.assertIsNone(m['models']['make']['downloads'])


if __name__=='__main__':unittest.main()
