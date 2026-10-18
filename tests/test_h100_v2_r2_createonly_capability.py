"""Offline-only tests of one-hour encrypted create-only owner R2 capability."""
from datetime import datetime, timezone
import json
import unittest
from unittest.mock import patch
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from tools.oracle_h100_bridge import seal_one_r2_upload as s


class NotFound(Exception):
    response = {"ResponseMetadata": {"HTTPStatusCode": 404},
                "Error": {"Code": "NoSuchKey"}}


class Forbidden(Exception):
    response = {"ResponseMetadata": {"HTTPStatusCode": 403},
                "Error": {"Code": "AccessDenied"}}


class StubS3:
    def __init__(self, present=False, denied=False):
        self.calls = []
        self.present = present
        self.denied = denied

    def head_object(self, **kwargs):
        self.calls.append(("HEAD", kwargs))
        if self.denied:
            raise Forbidden()
        if not self.present:
            raise NotFound()
        return {"ContentLength": s.SIZE}

    def generate_presigned_url(self, action, **kwargs):
        self.calls.append(("PRESIGN", action, kwargs))
        return s.ENDPOINT + "/" + s.BUCKET + "/" + s.KEY + "?X-Amz-Signature=not-real"


class H100SealedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.private = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        cls.public = cls.private.public_key()

    def test_only_single_owner_object(self):
        self.assertEqual(s.SIZE, 10552952)
        self.assertTrue(s.KEY.endswith(s.NAME))
        self.assertIn(s.SHA256, s.KEY)

    def test_readonly_404_preflight(self):
        x = StubS3()
        self.assertTrue(s.missing(x))
        self.assertEqual([c[0] for c in x.calls], ["HEAD"])

    def test_403_stops_no_presign(self):
        with self.assertRaisesRegex(s.Blocked, "R2_OBJECT_STATE_UNCONFIRMED"):
            s.sealed_packet(StubS3(denied=True), self.public,
                            datetime.now(timezone.utc))

    def test_existing_object_stops_no_presign(self):
        with self.assertRaisesRegex(s.Blocked, "R2_SOURCE_ALREADY_EXISTS_VERIFY_FIRST"):
            s.sealed_packet(StubS3(present=True), self.public,
                            datetime.now(timezone.utc))

    def test_no_storage_without_approved_fixed_endpoint(self):
        with self.assertRaisesRegex(s.Blocked, "WRONG_PRIVATE_STORAGE_SCOPE"):
            s.client_from_production({"ARTIFACT_BUCKET": "rogue"})

    def test_approved_headers_and_authenticated_packet_roundtrip(self):
        x = StubS3()
        output = s.sealed_packet(x, self.public, datetime.now(timezone.utc))
        self.assertTrue(output["containsPlaintextUrls"] is False)
        self.assertEqual([c[0] for c in x.calls], ["HEAD", "PRESIGN"])
        self.assertEqual(x.calls[1][2]["Params"]["IfNoneMatch"], "*")
        self.assertEqual(x.calls[1][2]["Params"]["ContentLength"], s.SIZE)
        self.assertEqual(x.calls[1][2]["ExpiresIn"], s.TTL_SECONDS)
        self.assertEqual(x.calls[1][2]["Params"]["Metadata"]["sha256"], s.SHA256)
        packet = json.dumps(output)
        self.assertNotIn("X-Amz-Signature", packet)
        self.assertNotIn("not-real", packet)
        aad = bytes.fromhex(output["aad"])
        secret = self.private.decrypt(bytes.fromhex(output["wrappedKey"]), padding.OAEP(
            mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=aad))
        payload = json.loads(AESGCM(secret).decrypt(
            bytes.fromhex(output["nonce"]), bytes.fromhex(output["ciphertext"]), aad))
        self.assertEqual(payload["sourceSha256"], s.SHA256)
        self.assertEqual(payload["sourceBytes"], s.SIZE)
        self.assertEqual(payload["headers"]["If-None-Match"], "*")
        self.assertTrue(payload["url"].startswith(s.ENDPOINT))

    def test_recipient_public_key_already_in_repo(self):
        key = s.recipient()
        self.assertIsInstance(key, rsa.RSAPublicKey)
        self.assertEqual(key.key_size, 3072)


if __name__ == "__main__":
    unittest.main()
