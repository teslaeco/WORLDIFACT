"""One narrow public-key transfer recipient for owner Rapper private R2 upload.

The RSA-3072 private key is created only inside a protected Production runner,
stored create-only in *private* R2 and never returned by the workflow. The
PUBLIC key may safely be copied to a separate computer to encrypt a ZIP.
No GPU, no customer account/credit changes, no private input uploads here.
"""
from __future__ import annotations
import hashlib,json,os,re,sys
from pathlib import Path

SOURCE_SHA="fb2a19cb749c21146af658746177fa9a893ea074ab978f5beb74b072fe4e4f52"
SOURCE_BYTES=7956749
BUCKET="worldifact-artifacts"
PRIVATE_KEY_OBJECT=f"owner-sources/rapper-v6/{SOURCE_SHA}/relay/rsa3072.private.pem"
PUBLIC_OUTPUT=Path("private-relay-public-key.json")
FORMAT="WORLDIFACT-RAPPER-V6-ENCRYPTED-BLOB-RELAY-V1"

class Refused(ValueError):pass
def require(v,code):
    if not v:raise Refused(code)
def digest(v):return hashlib.sha256(v).hexdigest()

def head(client):
    try:return client.head_object(Bucket=BUCKET,Key=PRIVATE_KEY_OBJECT)
    except Exception as exc:
        d=getattr(exc,"response",None)
        status=d.get("ResponseMetadata",{}).get("HTTPStatusCode") if type(d) is dict else None
        code=d.get("Error",{}).get("Code") if type(d) is dict else None
        if status==404 and code in ("404","NotFound","NoSuchKey"):return None
        raise Refused("PRIVATE_KEY_STATE_UNKNOWN") from None

def read_private(client):
    try:
        result=client.get_object(Bucket=BUCKET,Key=PRIVATE_KEY_OBJECT)
        body=result["Body"]
        try:raw=body.read(16385)
        finally:body.close()
        require(256<=len(raw)<=16384,"PRIVATE_KEY_BYTES_INVALID")
        require(result.get("ContentLength")==len(raw),"PRIVATE_KEY_LENGTH_INVALID")
        return raw
    except Refused:raise
    except Exception:raise Refused("PRIVATE_KEY_READ_UNKNOWN") from None

def obtain_key(client):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    current=head(client)
    if current is None:
        private=rsa.generate_private_key(public_exponent=65537,key_size=3072)
        raw=private.private_bytes(serialization.Encoding.PEM,
              serialization.PrivateFormat.PKCS8,serialization.NoEncryption())
        try:
            client.put_object(Bucket=BUCKET,Key=PRIVATE_KEY_OBJECT,
               Body=raw,ContentType="application/x-pem-file",
               ContentLength=len(raw),IfNoneMatch="*",
               Metadata={"purpose":"worldifact-rapper-sealed-once"})
        except Exception:raise Refused("PRIVATE_KEY_CREATE_UNKNOWN_NO_RETRY") from None
        require(head(client) is not None,"PRIVATE_KEY_CREATE_NOT_CONFIRMED")
    raw=read_private(client)
    try:private=serialization.load_pem_private_key(raw,password=None)
    except Exception:raise Refused("PRIVATE_KEY_DECODE_FAILED") from None
    require(isinstance(private,rsa.RSAPrivateKey) and private.key_size==3072,
            "PRIVATE_RECIPIENT_ALGORITHM_CHANGED")
    return private

def public_proof(private):
    from cryptography.hazmat.primitives import serialization
    public=private.public_key()
    pem=public.public_bytes(serialization.Encoding.PEM,
                            serialization.PublicFormat.SubjectPublicKeyInfo)
    return {"format":FORMAT,"sourceSha256":SOURCE_SHA,"sourceBytes":SOURCE_BYTES,
      "publicKeyPem":pem.decode("ascii"),
      "publicKeySpkiSha256":digest(public.public_bytes(serialization.Encoding.DER,
                                          serialization.PublicFormat.SubjectPublicKeyInfo)),
      "privateKeyStoredInPrivateR2":True,
      "privateKeyOrCredentialIncluded":False,
      "paidGpuCalls":0}

def main():
    try:
        require(os.environ.get("GITHUB_REPOSITORY")=="teslaeco/WORLDIFACT"
          and os.environ.get("GITHUB_REF")=="refs/heads/main"
          and os.environ.get("GITHUB_RUN_ATTEMPT")=="1",
          "TRUSTED_PROTECTED_MAIN_ONLY")
        require(not PUBLIC_OUTPUT.exists(),"PUBLIC_OUTPUT_EXISTS")
        import boto3
        from botocore.config import Config
        endpoint=os.environ["ARTIFACT_S3_ENDPOINT"]
        require(re.fullmatch("https://[a-f0-9]{32}\\.r2\\.cloudflarestorage\\.com/?",endpoint)!=None
          and os.environ.get("ARTIFACT_BUCKET")==BUCKET,
          "STORAGE_SCOPE_CHANGED")
        client=boto3.client("s3",endpoint_url=endpoint,region_name="auto",
          aws_access_key_id=os.environ["ARTIFACT_ACCESS_KEY_ID"],
          aws_secret_access_key=os.environ["ARTIFACT_SECRET_ACCESS_KEY"],
          config=Config(signature_version="s3v4",
             s3={"addressing_style":"path"},
             retries={"total_max_attempts":1}))
        value=public_proof(obtain_key(client))
        with PUBLIC_OUTPUT.open("x") as stream:
            json.dump(value,stream,separators=(",",":"))
            stream.flush();os.fsync(stream.fileno())
        # Public PEM contains no secret; safe for the operator to encrypt locally.
        print(json.dumps(value,sort_keys=True))
    except Refused as exc:
        print(json.dumps({"state":"PUBLIC_RECIPIENT_NOT_READY",
          "reason":str(exc),"gpuCalls":0,"privateKeyPrinted":False}))
        raise SystemExit(2)
    except Exception:
        print(json.dumps({"state":"PUBLIC_RECIPIENT_NOT_CONFIRMED",
          "gpuCalls":0,"privateKeyPrinted":False}))
        raise SystemExit(2)
if __name__=="__main__":main()
