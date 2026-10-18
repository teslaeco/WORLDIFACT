"""Read-only verification of the single owner H100 V2 source archive in R2.

No PutObject, ListBucket, delete, paid API calls or new GPU allocation.
Uses the existing GitHub Production S3 credentials only inside the runner.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys

BUCKET = "worldifact-artifacts"
ENDPOINT = "https://44c5391a2e203041d393e4be4e760fd1.r2.cloudflarestorage.com"
SHA256 = "4aeae715881d51b3df297a5e54b47aaa318b1ecc54bed986cd9322c08921965e"
SIZE = 10552952
NAME = "WORLDIFACT_H100_V2_THREE_REFERENCES_PRIVATE_ONLY.zip"
KEY = f"owner-sources/h100-v2/{SHA256}/{NAME}"
BLOCK = 1024 * 1024


class Reject(ValueError):
    pass


def require(ok, msg):
    if not ok:
        raise Reject(msg)


def classify_not_found(exc):
    """Only explicit 404 / NoSuchKey means missing; never turn 403 into missing."""
    response = getattr(exc, "response", None)
    if type(response) is not dict:
        return False
    error = response.get("Error", {})
    metadata = response.get("ResponseMetadata", {})
    return (metadata.get("HTTPStatusCode") == 404
            and error.get("Code") in ("404", "NoSuchKey", "NotFound"))


def configured_client(env):
    require(env.get("ARTIFACT_BUCKET") == BUCKET
            and env.get("ARTIFACT_S3_ENDPOINT", "").rstrip("/") == ENDPOINT
            and env.get("ARTIFACT_REGION", "auto") == "auto",
            "WRONG_PRIVATE_R2_CONFIGURATION")
    require(all(isinstance(env.get(x), str) and len(env[x]) > 8
                for x in ("ARTIFACT_ACCESS_KEY_ID", "ARTIFACT_SECRET_ACCESS_KEY")),
            "PRIVATE_R2_CREDENTIALS_NOT_AVAILABLE")
    import boto3
    from botocore.config import Config
    return boto3.client(
        "s3", endpoint_url=ENDPOINT, region_name="auto",
        aws_access_key_id=env["ARTIFACT_ACCESS_KEY_ID"],
        aws_secret_access_key=env["ARTIFACT_SECRET_ACCESS_KEY"],
        config=Config(signature_version="s3v4",
                      connect_timeout=8, read_timeout=25,
                      retries={"total_max_attempts": 1},
                      s3={"addressing_style": "path"}),
    )


def full_verify(client):
    try:
        head = client.head_object(Bucket=BUCKET, Key=KEY)
    except Exception as exc:
        if classify_not_found(exc):
            return {"state": "MISSING_PRIVATE_SOURCE", "sha256Expected": SHA256,
                    "expectedBytes": SIZE, "bytesRead": 0, "gpuCalls": 0}
        raise Reject("PRIVATE_R2_HEAD_UNCONFIRMED") from None

    require(head.get("ContentLength") == SIZE
            and head.get("Metadata", {}).get("sha256") == SHA256,
            "PRIVATE_R2_METADATA_MISMATCH")
    body = None
    try:
        response = client.get_object(Bucket=BUCKET, Key=KEY)
        require(response.get("ContentLength") == SIZE
                and response.get("Metadata", {}).get("sha256") == SHA256,
                "PRIVATE_R2_GET_METADATA_MISMATCH")
        body = response.get("Body")
        require(body is not None, "PRIVATE_R2_BODY_MISSING")
        digest = hashlib.sha256()
        read = 0
        while read < SIZE:
            chunk = body.read(min(BLOCK, SIZE - read))
            require(type(chunk) is bytes and chunk, "PRIVATE_R2_STREAM_TRUNCATED")
            read += len(chunk)
            digest.update(chunk)
        require(not body.read(1) and digest.hexdigest() == SHA256,
                "PRIVATE_R2_FULL_CONTENT_HASH_MISMATCH")
        return {"state": "PRIVATE_SOURCE_FULL_BYTE_VERIFIED",
                "sha256": SHA256, "bytesRead": read, "gpuCalls": 0,
                "newProviderCharges": False}
    except Reject:
        raise
    except Exception:
        raise Reject("PRIVATE_R2_GET_UNCONFIRMED") from None
    finally:
        if body is not None:
            body.close()


def main():
    try:
        client = configured_client(os.environ)
        result = full_verify(client)
        print(json.dumps(result, sort_keys=True))
        # Missing source is truthful outcome of a successful *read-only audit*,
        # not permission to dispatch GPU or to publish source bytes.
        return 0
    except Reject as exc:
        print(json.dumps({"state": str(exc), "gpuCalls": 0,
                          "sourceTransferConfirmed": False}))
        return 2
    except Exception:
        print(json.dumps({"state": "PRIVATE_SOURCE_AUDIT_UNKNOWN",
                          "gpuCalls": 0, "sourceTransferConfirmed": False}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
