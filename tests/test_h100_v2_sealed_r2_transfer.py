"""Offline sealed R2 capability and Oracle staged source transport tests."""
from datetime import datetime, timezone
import base64
import json
import unittest
from unittest.mock import patch
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from tools.oracle_h100_bridge import seal_one_r2_upload as s
from tools.oracle_h100_bridge import upload_staged_v2_to_r2 as u


class NotFound(Exception):
    response={"ResponseMetadata":{"HTTPStatusCode":404},"Error":{"Code":"NoSuchKey"}}


class Forbidden(Exception):
    response={"ResponseMetadata":{"HTTPStatusCode":403},"Error":{"Code":"AccessDenied"}}


class StubS3:
    def __init__(self,exists=False,forbidden=False):
        self.exists,self.forbidden=exists,forbidden
        self.calls=[]

    def head_object(self,**kw):
        self.calls.append(("HEAD",kw))
        if self.forbidden:raise Forbidden()
        if not self.exists:raise NotFound()
        return {"ContentLength":s.SIZE}

    def generate_presigned_url(self,action,**kw):
        self.calls.append(("PRESIGN",action,kw))
        return (s.ENDPOINT+"/"+s.BUCKET+"/"+s.KEY+
                "?X-Amz-Signature=fixture&X-Amz-Algorithm=AWS4-HMAC-SHA256"
                "&X-Amz-Expires=3600&X-Amz-SignedHeaders=host")


class H100EncryptedCapabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.private=rsa.generate_private_key(public_exponent=65537,key_size=3072)

    def test_same_exact_zip_identity_for_signer_and_cloud_shell(self):
        self.assertEqual(s.SHA256,u.SHA256)
        self.assertEqual(s.SIZE,u.SIZE)
        self.assertEqual(s.KEY,u.KEY)

    def test_404_allows_capability_no_r2_write(self):
        x=StubS3()
        self.assertTrue(s.missing(x))
        self.assertEqual([a[0] for a in x.calls],["HEAD"])

    def test_403_refused(self):
        x=StubS3(forbidden=True)
        with self.assertRaisesRegex(s.Blocked,"R2_OBJECT_STATE_UNCONFIRMED"):
            s.sealed_packet(x,self.private.public_key(),datetime.now(timezone.utc))
        self.assertEqual(len(x.calls),1)

    def test_existing_source_not_overwritten(self):
        x=StubS3(exists=True)
        with self.assertRaisesRegex(s.Blocked,"R2_SOURCE_ALREADY_EXISTS"):
            s.sealed_packet(x,self.private.public_key(),datetime.now(timezone.utc))
        self.assertEqual(len(x.calls),1)

    def test_no_raw_capability_in_artifact_and_crypto_roundtrip(self):
        x=StubS3()
        packet=s.sealed_packet(x,self.private.public_key(),datetime.now(timezone.utc))
        text=json.dumps(packet)
        self.assertNotIn("X-Amz-Signature",text)
        self.assertNotIn(s.ENDPOINT,text)
        aad=bytes.fromhex(packet["aad"])
        secret=self.private.decrypt(bytes.fromhex(packet["wrappedKey"]),
                                    padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),
                                    algorithm=hashes.SHA256(),label=aad))
        plain=json.loads(AESGCM(secret).decrypt(bytes.fromhex(packet["nonce"]),
                    bytes.fromhex(packet["ciphertext"]),aad))
        self.assertEqual(plain["method"],"PUT")
        self.assertEqual(plain["headers"]["If-None-Match"],"*")
        self.assertEqual(plain["sourceSha256"],s.SHA256)
        self.assertEqual(x.calls[1][2]["Params"]["IfNoneMatch"],"*")
        self.assertEqual(x.calls[1][2]["Params"]["ContentLength"],s.SIZE)
        url64=base64.b64encode(plain["url"].encode()).decode()
        self.assertEqual(u.fixed_capability(url64),plain["url"])

    def test_no_rogue_destination(self):
        bad=("https://other.example.net/"+s.BUCKET+"/"+s.KEY+
            "?X-Amz-Signature=fixture&X-Amz-Expires=3600"
            "&X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-SignedHeaders=host")
        b64=base64.b64encode(bad.encode()).decode()
        with self.assertRaisesRegex(u.Refuse,"UPLOAD_DESTINATION_UNAPPROVED"):
            u.fixed_capability(b64)

    def test_expired_or_oversized_capability_refused(self):
        bad=(s.ENDPOINT+"/"+s.BUCKET+"/"+s.KEY+"?X-Amz-Signature=x"
             "&X-Amz-Expires=99999&X-Amz-Algorithm=AWS4-HMAC-SHA256"
             "&X-Amz-SignedHeaders=host")
        with self.assertRaisesRegex(u.Refuse,"CAPABILITY_SIGNATURE_UNEXPECTED"):
            u.fixed_capability(base64.b64encode(bad.encode()).decode())

    def test_no_automatic_second_network_upload(self):
        # A failed network response must be reported as unknown without retry.
        with patch.object(u.urllib.request,"build_opener",side_effect=OSError("private error")) as mocked:
            with self.assertRaisesRegex(u.Refuse,"R2_PUT_RESULT_UNKNOWN_NO_AUTOMATIC_RETRY"):
                u.upload_once("https://example.invalid/private",b"fixture")
            self.assertEqual(mocked.call_count,1)

    def test_remote_ssh_and_no_admin_restarts(self):
        import inspect
        code=inspect.getsource(u.resolve_vm)
        self.assertIn("StrictHostKeyChecking=yes",inspect.getsource(u.get_private_reference))
        self.assertNotIn("RUNPOD_API_KEY",inspect.getsource(u))
        self.assertNotIn("systemctl",inspect.getsource(u))
        self.assertIn("instance_obo_user",code)


if __name__=="__main__":
    unittest.main()
