"""Receive one RSA-OAEP + AES-GCM sealed owner's four-view source bundle into private R2.

Encrypted archive is safe to commit. Decrypted user images exist only in ephemeral
runner memory and in existing private Cloudflare R2. No GPUs, OpenAI API, or public
images/URLs. Reject changed bytes, unknown source and repeated writes.
"""
from __future__ import annotations
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import zipfile

SOURCE_SHA="80571d593471f06e52635f544b280c2a63e9c490213c2473050fa89742e15e42"
SOURCE_SIZE=5_190_569
MASK_SHA="fc2e5fcdd1af20439d2be6b5a72633c3669d13a4a916abc8a3fa7f498d9fc610"
MASK_SIZE=24_614
BUNDLE_SHA="e7dd5ecd88773d624cbcb1a10be030ef82ccf696dd60359cc2e7b9b850f3bdc9"
BUNDLE_BYTES=5_216_291
SEALED_SHA="2e7240cf785aab2ffd8bc81d31fcc01d3e145036c038351a3c630266f9e3f5df"
PUBLIC_FINGERPRINT="b53f77da41507acff31f9456c0053b6226992d14d8549089256354af4c34788a"
CIPHER_SHA="51df10971dc9873c6362fd12675eee0dbf36f5455b197d7815f893448da03a6b"
SOURCE_NAME="WORLDIFACT_RAPPER_4VIEWS_PRIVATE_READY_20261020.zip"
MASK_NAME="WORLDIFACT_RAPPER_FOUR_MASKS_AI_QA_REVIEWED_20261020.zip"
SEALED=Path("ops/private-relay/WORLDIFACT_RAPPER_PRIVATE_R2_SEALED_TRANSFER_20261020.zip")
BUCKET="worldifact-artifacts"
PREFIX=f"owner-sources/rapper-multiview/{SOURCE_SHA}/"
PRIVATE_KEY=f"owner-sources/rapper-v6/fb2a19cb749c21146af658746177fa9a893ea074ab978f5beb74b072fe4e4f52/relay/rsa3072.private.pem"
AAD=b"WORLDIFACT-RAPPER-FOURVIEW-QA-20261020-PRIVATE-R2"
EXPECTED={
    SOURCE_NAME:{"bytes":SOURCE_SIZE,"sha256":SOURCE_SHA},
    MASK_NAME:{"bytes":MASK_SIZE,"sha256":MASK_SHA},
}
class InvalidTransfer(ValueError):
    pass

def require(value,reason):
    if not value:raise InvalidTransfer(reason)

def sha(value):
    return hashlib.sha256(value).hexdigest()

def verified_zip(raw, size_limit=8_000_000):
    require(isinstance(raw,bytes) and 200<len(raw)<=size_limit,"ARCHIVE_SIZE_INVALID")
    try:
        archive=zipfile.ZipFile(io.BytesIO(raw),"r")
        infos=archive.infolist()
        require(all(not i.is_dir() and not i.flag_bits&1 and
            not i.filename.startswith("/") and ".." not in i.filename.split("/")
            and i.file_size<=8_000_000 for i in infos),"UNSAFE_ARCHIVE_ENTRIES")
        require(len(infos)==len(set(i.filename for i in infos)),"DUPLICATE_ARCHIVE_ENTRIES")
        require(archive.testzip() is None,"ARCHIVE_CRC_FAILED")
        return archive
    except (OSError,zipfile.BadZipFile,zipfile.LargeZipFile,RuntimeError):
        raise InvalidTransfer("INVALID_ZIP_ARCHIVE") from None

def exact_sealed_package(raw):
    require(sha(raw)==SEALED_SHA and len(raw)<=5_300_000,"SEALED_SOURCE_CHANGED")
    with verified_zip(raw) as z:
        require(set(z.namelist())=={"manifest.json","ciphertext.bin"},
                "SEALED_ARCHIVE_SCOPE_CHANGED")
        manifest=json.loads(z.read("manifest.json"))
        require(type(manifest) is dict and manifest.get("format")=="WORLDIFACT-OWNER-RAPPER-FOURVIEW-R2-SEALED-V1"
                and manifest.get("publicKeySpkiSha256")==PUBLIC_FINGERPRINT
                and manifest.get("recipientPrivateKeyObject")==PRIVATE_KEY
                and manifest.get("ciphertextSha256")==CIPHER_SHA
                and manifest.get("plaintextZipSha256")==BUNDLE_SHA
                and manifest.get("plaintextZipBytes")==BUNDLE_BYTES
                and manifest.get("encryptedSource") is True
                and manifest.get("gpuCalls")==0,"SEALED_MANIFEST_CHANGED")
        cipher=z.read("ciphertext.bin")
        require(sha(cipher)==CIPHER_SHA and len(cipher)==BUNDLE_BYTES+16,
                "CIPHERTEXT_HASH_CHANGED")
        return manifest,cipher

def decrypt_sealed(raw, private_key_pem):
    from cryptography.hazmat.primitives import hashes,serialization
    from cryptography.hazmat.primitives.asymmetric import padding,rsa
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    manifest,cipher=exact_sealed_package(raw)
    try:
        key=serialization.load_pem_private_key(private_key_pem,password=None)
        require(isinstance(key,rsa.RSAPrivateKey) and key.key_size==3072,"PRIVATE_KEY_KIND_CHANGED")
        fp=sha(key.public_key().public_bytes(
            serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo))
        require(fp==PUBLIC_FINGERPRINT,"PRIVATE_RECIPIENT_KEY_MISMATCH")
        require(base64.b64decode(manifest["authenticatedContext"],validate=True)==AAD,
                "AAD_CHANGED")
        nonce=base64.b64decode(manifest["nonce"],validate=True)
        require(len(nonce)==12,"NONCE_CHANGED")
        wrapped=base64.b64decode(manifest["wrappedKey"],validate=True)
        secret=key.decrypt(wrapped,padding.OAEP(
            mgf=padding.MGF1(algorithm=hashes.SHA256()),algorithm=hashes.SHA256(),label=AAD))
        require(len(secret)==32,"AES_KEY_CHANGED")
        decoded=AESGCM(secret).decrypt(nonce,cipher,AAD)
        require(len(decoded)==BUNDLE_BYTES and sha(decoded)==BUNDLE_SHA,
                "BUNDLE_SHA_MISMATCH")
        return decoded
    except InvalidTransfer:raise
    except Exception:raise InvalidTransfer("SEALED_DECRYPTION_FAILED") from None

def extract_verified_inputs(bundle):
    with verified_zip(bundle) as z:
        require(set(z.namelist())==set(EXPECTED)|{"transfer-manifest.json"},
                "TRANSFER_FILE_SCOPE_CHANGED")
        manifest=json.loads(z.read("transfer-manifest.json"))
        require(manifest.get("privacy")=="PRIVATE_R2_ONLY" and
                manifest.get("sourceKind")=="GENERATED_SYNTHETIC_UNCALIBRATED" and
                manifest.get("reviewType")=="AI_VISUAL_QA_NOT_VENDOR_APPROVAL" and
                manifest.get("files")==EXPECTED,"TRANSFER_RECEIPT_MISMATCH")
        items={name:z.read(name) for name in EXPECTED}
    for name,data in items.items():
        require(len(data)==EXPECTED[name]["bytes"] and sha(data)==EXPECTED[name]["sha256"],
                "SOURCE_OR_MASK_BYTES_CHANGED")
    with verified_zip(items[SOURCE_NAME]) as z:
        require({"front.png","three_quarter.png","right.png","back.png","manifest.json"} <= set(z.namelist()),
                "FOUR_VIEW_IMAGES_MISSING")
        source_manifest=json.loads(z.read("manifest.json"))
        require(source_manifest.get("variant")=="RAPPER_MULTI_VIEW" and
                source_manifest.get("project")=="WORLDIFACT" and
                len(source_manifest.get("views",[]))==4,"UNVERIFIED_FOUR_VIEW_PROVENANCE")
    with verified_zip(items[MASK_NAME]) as z:
        mask_manifest=json.loads(z.read("manifest.json"))
        require(mask_manifest.get("sourceSha256")==SOURCE_SHA and
                mask_manifest.get("reviewedForeground") is True and
                mask_manifest.get("manufacturingValidated") is False and
                mask_manifest.get("sourceKind")=="GENERATED_SYNTHETIC_UNCALIBRATED"
                and len(mask_manifest.get("masks",[]))==4,"MASKS_NOT_SOURCE_BOUND_OR_AI_REVIEWED")
    return items

def read_object(client,key,expected_size, *, max_only=False):
    from botocore.exceptions import ClientError
    try:
        v=client.get_object(Bucket=BUCKET,Key=key)
    except ClientError as e:
        error=e.response.get("Error",{})
        if e.response.get("ResponseMetadata",{}).get("HTTPStatusCode")==404 and error.get("Code") in ("NoSuchKey","404","NotFound"):
            return None
        raise InvalidTransfer("R2_READ_STATE_UNKNOWN") from None
    body=v["Body"]
    try:
        content_length=v.get("ContentLength")
        require(type(content_length) is int and (1 <= content_length <= expected_size if max_only else content_length == expected_size),
                "R2_OBJECT_SIZE_MISMATCH")
        data=body.read(expected_size+1)
        require(len(data)==content_length,"R2_OBJECT_BYTES_MISMATCH")
        return data
    finally:body.close()

def transfer(client, items):
    results={}
    for filename in (SOURCE_NAME,MASK_NAME):
        key=PREFIX+filename
        content=items[filename]
        expected=EXPECTED[filename]
        present=read_object(client,key,expected["bytes"])
        if present is not None:
            require(sha(present)==expected["sha256"],"PRIVATE_R2_IMMUTABLE_CONFLICT")
            results[filename]={"status":"EXISTING_FULL_SHA_VERIFIED","r2Writes":0}
            continue
        try:
            client.put_object(Bucket=BUCKET,Key=key,Body=content,ContentType="application/zip",
                ContentLength=len(content),Metadata={"sha256":expected["sha256"]},
                IfNoneMatch="*")
        except Exception:
            raise InvalidTransfer("R2_CREATE_UNKNOWN_NO_AUTOMATIC_RETRY") from None
        verify=read_object(client,key,expected["bytes"])
        require(verify is not None and sha(verify)==expected["sha256"],
                "R2_FULL_BYTE_READBACK_FAILED")
        results[filename]={"status":"PRIVATE_R2_CREATE_FULL_SHA_VERIFIED","r2Writes":1}
    return results

def main():
    from botocore.config import Config
    import boto3
    require(os.environ.get("GITHUB_REPOSITORY")=="teslaeco/WORLDIFACT" and
            os.environ.get("GITHUB_EVENT_NAME")=="push" and
            os.environ.get("GITHUB_REF")=="refs/heads/main" and
            os.environ.get("GITHUB_RUN_ATTEMPT")=="1","PRODUCTION_FIRST_ATTEMPT_ONLY")
    require(os.environ.get("ARTIFACT_BUCKET")==BUCKET,"WRONG_R2_BUCKET")
    endpoint=os.environ.get("ARTIFACT_S3_ENDPOINT","")
    require(re.fullmatch(r"https://[a-f0-9]{32}\.r2\.cloudflarestorage\.com/?",endpoint) is not None,
            "R2_ENDPOINT_SCOPE_CHANGED")
    client=boto3.client("s3",endpoint_url=endpoint,region_name="auto",
        aws_access_key_id=os.environ["ARTIFACT_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["ARTIFACT_SECRET_ACCESS_KEY"],
        config=Config(retries={"total_max_attempts":1},s3={"addressing_style":"path"}))
    private=read_object(client,PRIVATE_KEY,16384,max_only=True)
    require(private is not None,"PRIVATE_R2_RELAY_KEY_UNAVAILABLE")
    raw=SEALED.read_bytes()
    items=extract_verified_inputs(decrypt_sealed(raw,private))
    receipt=transfer(client,items)
    print(json.dumps({"status":"PRIVATE_R2_FOUR_VIEW_AND_AI_MASKS_VERIFIED",
        "sourceSha256":SOURCE_SHA,"sourceBytes":SOURCE_SIZE,
        "maskSha256":MASK_SHA,"maskBytes":MASK_SIZE,
        "maskReview":"AI_QA_ONLY_NOT_PRINT_APPROVAL","sourceKind":"GENERATED_SYNTHETIC_UNCALIBRATED",
        "r2Writes":sum(v["r2Writes"] for v in receipt.values()),
        "gpuStarted":False,"astraProviderCalls":0,"runpodPost":0,
        "noPrivateDataPrinted":True},sort_keys=True))

if __name__=="__main__":
    try:main()
    except InvalidTransfer as exc:
        print(json.dumps({"status":"NO_GO","reason":str(exc),"noAutomaticWritesRetry":True,
                          "gpuStarted":False,"paidProviderCalls":0}))
        raise SystemExit(2)
    except Exception:
        print(json.dumps({"status":"UNKNOWN_STOP","noAutomaticWritesRetry":True,
                          "gpuStarted":False,"paidProviderCalls":0}))
        raise SystemExit(2)
