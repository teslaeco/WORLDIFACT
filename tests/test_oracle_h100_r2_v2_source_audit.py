"""Mocked read-only R2 source verification with no secrets or network."""
import hashlib
import unittest
from unittest.mock import patch
from tools.oracle_h100_bridge import r2_v2_source_audit as a


class S3Missing(Exception):
    response = {"ResponseMetadata": {"HTTPStatusCode": 404},
                "Error": {"Code": "NoSuchKey"}}


class S3Forbidden(Exception):
    response = {"ResponseMetadata": {"HTTPStatusCode": 403},
                "Error": {"Code": "AccessDenied"}}


class Body:
    def __init__(self, contents):
        self.contents, self.offset, self.closed = contents, 0, False

    def read(self, n):
        chunk = self.contents[self.offset:self.offset + n]
        self.offset += len(chunk)
        return chunk

    def close(self):
        self.closed = True


class FakeS3:
    def __init__(self, payload=None, meta=None):
        self.payload = payload
        self.meta = meta or {"sha256": a.SHA256}
        self.body = None
        self.calls = []

    def head_object(self, **kw):
        self.calls.append(("head", kw))
        if self.payload is None:
            raise S3Missing()
        return {"ContentLength": len(self.payload), "Metadata": self.meta}

    def get_object(self, **kw):
        self.calls.append(("get", kw))
        if self.payload is None:
            raise S3Missing()
        self.body = Body(self.payload)
        return {"ContentLength": len(self.payload),
                "Metadata": self.meta, "Body": self.body}


class AuditTests(unittest.TestCase):
    def test_fixed_private_scope(self):
        self.assertEqual(a.SIZE, 10552952)
        self.assertTrue(a.KEY.startswith("owner-sources/h100-v2/" + a.SHA256))
        self.assertEqual(len(a.SHA256), 64)

    def test_missing_source_is_not_paid_dispatch(self):
        result = a.full_verify(FakeS3())
        self.assertEqual(result["state"], "MISSING_PRIVATE_SOURCE")
        self.assertEqual(result["gpuCalls"], 0)

    def test_error_403_does_not_mean_missing(self):
        with patch.object(FakeS3, "head_object", side_effect=S3Forbidden()):
            with self.assertRaisesRegex(a.Reject, "PRIVATE_R2_HEAD_UNCONFIRMED"):
                a.full_verify(FakeS3())

    def test_digest_has_to_be_of_all_bytes(self):
        # Fixture of the same *size* as the real archive, not the real source.
        fake = FakeS3(b"b" * a.SIZE)
        with self.assertRaisesRegex(a.Reject, "PRIVATE_R2_FULL_CONTENT_HASH_MISMATCH"):
            a.full_verify(fake)
        self.assertTrue(fake.body.closed)

    def test_missing_metadata(self):
        fake = FakeS3(b"a" * a.SIZE, meta={"sha256": "wrong"})
        with self.assertRaisesRegex(a.Reject, "PRIVATE_R2_METADATA_MISMATCH"):
            a.full_verify(fake)
        self.assertEqual([x[0] for x in fake.calls], ["head"])

    def test_get_rechecks_metadata(self):
        fake = FakeS3(b"a" * a.SIZE)
        def changed(**kw):
            fake.calls.append(("get", kw))
            return {"ContentLength": a.SIZE, "Metadata": {"sha256": "wrong"},
                    "Body": Body(b"a" * a.SIZE)}
        fake.get_object = changed
        with self.assertRaisesRegex(a.Reject, "PRIVATE_R2_GET_METADATA_MISMATCH"):
            a.full_verify(fake)

    def test_live_validity_with_small_mocked_but_exact_sha(self):
        payload = b"small immutable mock content"
        fake = FakeS3(payload, {"sha256": hashlib.sha256(payload).hexdigest()})
        with patch.object(a, "SIZE", len(payload)), patch.object(
                a, "SHA256", hashlib.sha256(payload).hexdigest()):
            result = a.full_verify(fake)
        self.assertEqual(result["state"], "PRIVATE_SOURCE_FULL_BYTE_VERIFIED")
        self.assertEqual(result["bytesRead"], len(payload))
        self.assertTrue(fake.body.closed)

    def test_untrusted_bucket_config_rejected(self):
        with self.assertRaisesRegex(a.Reject, "WRONG_PRIVATE_R2_CONFIGURATION"):
            a.configured_client({"ARTIFACT_BUCKET": "not-approved"})

    def test_no_write_methods_called(self):
        payload = FakeS3()
        a.full_verify(payload)
        self.assertEqual([x[0] for x in payload.calls], ["head"])


if __name__ == "__main__":
    unittest.main()
