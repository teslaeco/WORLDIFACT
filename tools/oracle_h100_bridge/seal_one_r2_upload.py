"""Generate ONE encrypted short-lived, create-only private R2 upload capability.

GitHub Production signs one fixed ZIP object for owner-controlled Cloud Shell.
No bytes are uploaded, no GPU/AI calls and no presigned URL reaches logs/artifacts.
The recipient's private key remains outside GitHub.
"""
from __future__ import annotations
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

BUCKET = "worldifact-artifacts"
ENDPOINT = "https://44c5391a2e203041d393e4be4e760fd1.r2.cloudflarestorage.com"
SHA256 = "4aeae715881d51b3df297a5e54b47aaa318b1ecc54bed986cd9322c08921965e"
SIZE = 10552952
NAME = "WORLDIFACT_H100_V2_THREE_REFERENCES_PRIVATE_ONLY.zip"
KEY = f"owner-sources/h100-v2/{SHA256}/{NAME}"
RSA_PUBLIC = Path("ops/RUNPOD_H100_GAME_READBACK_20261018.json")
RSA_FINGERPRINT = "91b76f804296320407cb3a0441edec17c19e7899b0cb7be933a35029c7bdb15d"
FORMAT = "WORLDIFACT_H100_V2_R2_CREATE_ONLY_V1"
TTL_SECONDS = 3600
OUTPUT = Path("h100-v2-r2-createonly-capability.sealed.json")


class Blocked(ValueError):
    pass


def require(test, code):
    if not test:
        raise Blocked(code)


def missing(client):
    try:
        client.head_object(Bucket=BUCKET, Key=KEY)
    except Exception as error:
        response = getattr(error, "response", {})
        if (type(response) is dict and
            response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 404 and
            response.get("Error", {}).get("Code") in ("404", "NotFound", "NoSuchKey")):
            return True
        raise Blocked("R2_OBJECT_STATE_UNCONFIRMED") from None
    return False


def client_from_production(env):
    require(env.get("ARTIFACT_BUCKET") == BUCKET
            and env.get("ARTIFACT_S3_ENDPOINT", "").rstrip("/") == ENDPOINT
            and env.get("ARTIFACT_REGION", "auto") == "auto",
            "WRONG_PRIVATE_STORAGE_SCOPE")
    require(all(type(env.get(n)) is str and len(env[n]) > 8
                for n in ("ARTIFACT_ACCESS_KEY_ID", "ARTIFACT_SECRET_ACCESS_KEY")),
            "R2_SECRET_UNAVAILABLE")
    import boto3
    from botocore.config import Config
    return boto3.client("s3", endpoint_url=ENDPOINT, region_name="auto",
        aws_access_key_id=env["ARTIFACT_ACCESS_KEY_ID"],
        aws_secret_access_key=env["ARTIFACT_SECRET_ACCESS_KEY"],
        config=Config(signature_version="s3v4",
                      s3={"addressing_style": "path"},
                      connect_timeout=10, read_timeout=15,
                      retries={"total_max_attempts": 1}))


def recipient():
    require(RSA_PUBLIC.is_file() and not RSA_PUBLIC.is_symlink()
            and RSA_PUBLIC.stat().st_size < 64 * 1024,
            "FIXED_OWNER_PUBLIC_KEY_MISSING")
    spec = json.loads(RSA_PUBLIC.read_text())
    require(type(spec) is dict and spec.get("sourceRunId") == 39069183817,
            "RECIPIENT_IDENTITY_CHANGED")
    pem = spec["recipientPublicKeyPem"].encode()
    key = serialization.load_pem_public_key(pem)
    require(isinstance(key, rsa.RSAPublicKey) and key.key_size == 3072,
            "RECIPIENT_KEY_INVALID")
    fingerprint = hashlib.sha256(key.public_bytes(
        serialization.Encoding.DER,
        serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()
    require(fingerprint == RSA_FINGERPRINT, "RECIPIENT_FINGERPRINT_CHANGED")
    return key


def sealed_packet(client, key, now):
    require(isinstance(now, datetime) and now.tzinfo and now.utcoffset() is not None,
            "TIMEZONE_REQUIRED")
    require(missing(client), "R2_SOURCE_ALREADY_EXISTS_VERIFY_FIRST")
    opts = dict(Bucket=BUCKET, Key=KEY, ContentType="application/zip",
                ContentLength=SIZE, IfNoneMatch="*",
                Metadata={"sha256": SHA256})
    try:
        url = client.generate_presigned_url("put_object", Params=opts,
                                           ExpiresIn=TTL_SECONDS, HttpMethod="PUT")
    except Exception:
        raise Blocked("PRESIGNED_CREATE_ONLY_UPLOAD_UNAVAILABLE") from None
    require(type(url) is str and url.startswith(ENDPOINT + "/")
            and "X-Amz-Signature=" in url and len(url) <= 5000,
            "UNEXPECTED_UPLOAD_ENDPOINT")
    payload = {
        "format": FORMAT, "sourceSha256": SHA256, "sourceBytes": SIZE,
        "sourceName": NAME, "destinationBucket": BUCKET,
        "destinationKey": KEY, "url": url, "expiresAt": (
            now + timedelta(seconds=TTL_SECONDS)).isoformat(),
        "method": "PUT",
        "headers": {
            "Content-Type": "application/zip",
            "Content-Length": str(SIZE),
            "If-None-Match": "*",
            "x-amz-meta-sha256": SHA256,
        }
    }
    aes = AESGCM.generate_key(bit_length=256)
    nonce = os.urandom(12)
    aad = (FORMAT + ":" + SHA256).encode()
    plaintext = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ciphertext = AESGCM(aes).encrypt(nonce, plaintext, aad)
    wrapped = key.encrypt(aes, padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),
                                             algorithm=hashes.SHA256(), label=aad))
    return {"format":FORMAT, "recipientSha256":RSA_FINGERPRINT,
            "nonce":nonce.hex(), "wrappedKey":wrapped.hex(),
            "ciphertext":ciphertext.hex(), "aad":aad.hex(),
            "containsPlaintextUrls":False}


def main():
    try:
        require(not OUTPUT.exists(), "OLD_CAPABILITY_OUTPUT_EXISTS")
        key = recipient()
        client = client_from_production(os.environ)
        envelope = sealed_packet(client, key, datetime.now(timezone.utc))
        fd = os.open(OUTPUT, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump(envelope, stream, separators=(",", ":"))
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        print(json.dumps({"state":"ENCRYPTED_CREATE_ONLY_CAPABILITY_READY",
                          "recipientSha256":RSA_FINGERPRINT,
                          "sourceSha256":SHA256,
                          "expirySeconds":TTL_SECONDS,
                          "newProviderCalls":0,"gpuCalls":0}))
        return 0
    except Blocked as e:
        print(json.dumps({"state":str(e),"gpuCalls":0}))
        return 2
    except Exception:
        print(json.dumps({"state":"CAPABILITY_PREPARATION_FAILED","gpuCalls":0}))
        return 2


if __name__=="__main__":
    sys.exit(main())
