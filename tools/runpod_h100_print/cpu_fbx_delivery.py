"""Recover genuine old H100 GAME on CPU and seal a separately converted FBX.

No RunPod API, Astra, provider POST, R2 PUT or customer data mutation.
Original source GLB remains byte immutable in private R2. This conversion is
DIGITAL GAME only; 8K full PBR fidelity remains in the source GLB/PNG.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from tools.runpod_h100_print.readback_game import (
    seal_one,SOURCE_RUN,SOURCE_COMMIT,SCOPE,JOB_ID,BUCKET)
from tools.runpod_h100_print.transfer import configured_client

EXPECTED="6b1a00fd87b189850d3f2e208ce946703a94087edac6a4bc98c50512fafce3a7"
BYTES=159786744
MAX_FBX=320*1024*1024
RECIPIENT=ROOT/"ops/RUNPOD_H100_GAME_READBACK_20261018.json"
SAFE=re.compile("[A-Z0-9_]{1,100}")


class Refused(ValueError):
    pass

def require(cond,code):
    if not cond:raise Refused(code)

def file_sha(path):
    with path.open("rb") as src:return hashlib.file_digest(src,"sha256").hexdigest()

def prepare(directory):
    require(not directory.exists(),"PREPARED_PATH_ALREADY_EXISTS")
    directory.mkdir(parents=True,mode=0o700)
    output=directory/"game.glb"
    client=configured_client(os.environ)
    key=f"jobs/{SCOPE}/{JOB_ID}/outputs/game.glb"
    try:response=client.get_object(Bucket=BUCKET,Key=key)
    except Exception:raise Refused("ORIGINAL_GAME_GET_UNAVAILABLE") from None
    body=response.get("Body")
    require(body is not None,"ORIGINAL_GAME_BODY_MISSING")
    try:
        require(response.get("ContentLength")==BYTES
                and response.get("Metadata",{}).get("sha256")==EXPECTED,
                "ORIGINAL_GAME_METADATA_CHANGED")
        size=0;h=hashlib.sha256()
        with output.open("xb") as dst:
            while size<BYTES:
                data=body.read(min(1024*1024,BYTES-size))
                require(bool(data),"ORIGINAL_GAME_EARLY_EOF")
                size+=len(data);h.update(data);dst.write(data)
            require(not body.read(1),"ORIGINAL_GAME_LONGER_THAN_EXPECTED")
        require(size==BYTES and h.hexdigest()==EXPECTED
                and output.open("rb").read(4)==b"glTF",
                "ORIGINAL_GAME_BYTES_CHANGED")
    except BaseException:
        output.unlink(missing_ok=True)
        raise
    finally:body.close()
    print(json.dumps({"result":"EXACT_OLD_GAME_INPUT_VERIFIED","sourceBytes":BYTES,
                      "newAIorGpuRequests":0}))

class LocalRead:
    def __init__(self,path,sha):self.path=path;self.sha=sha
    def get_object(self,*,Bucket,Key):
        require(Bucket==BUCKET and Key.endswith("/outputs/game.fbx"),"LOCAL_READ_SCOPE_INVALID")
        return {"Body":self.path.open("rb"),"ContentLength":self.path.stat().st_size,
                "Metadata":{"sha256":self.sha}}

def seal(directory,out):
    require(not out.exists(),"SEALED_OUTPUT_ALREADY_EXISTS")
    input_glb=directory/"game.glb"
    source=directory/"game.fbx"
    proof=directory/"fbx-qa.json"
    require(input_glb.is_file() and input_glb.stat().st_size==BYTES
            and file_sha(input_glb)==EXPECTED,"ORIGINAL_GAME_CHANGED_BEFORE_EXPORT")
    require(source.is_file() and not source.is_symlink() and 100000<=source.stat().st_size<=MAX_FBX
            and source.open("rb").read(23).startswith(b"Kaydara FBX Binary"),
            "FBX_FORMAT_OR_SIZE_INVALID")
    require(proof.is_file() and not proof.is_symlink() and 0<proof.stat().st_size<16384,
            "FBX_QA_MISSING")
    report=json.loads(proof.read_bytes())
    require(report.get("format")=="FBX" and report.get("sourceSha256")==EXPECTED
            and report.get("sourceTriangles")==925468
            and report.get("outputReimported") is True
            and report.get("triangleCountAfterImport",0)>=925468
            and report.get("maxBoundsDeviationMeters",9)<.0002
            and report.get("formatNotManufacturingApproved") is True,
            "FBX_REIMPORT_QA_INVALID")
    expected_rec=json.loads(RECIPIENT.read_bytes())
    require(expected_rec.get("sourceRunId")==SOURCE_RUN
            and expected_rec.get("sourceCommit")==SOURCE_COMMIT,"OWNER_RECIPIENT_CHANGED")
    key=serialization.load_pem_public_key(expected_rec["recipientPublicKeyPem"].encode())
    require(isinstance(key,rsa.RSAPublicKey) and key.key_size>=3072,"PUBLIC_KEY_INVALID")
    pub=key.public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
    fingerprint=hashlib.sha256(pub).hexdigest()
    sha=file_sha(source)
    out.mkdir(parents=True,mode=0o700)
    receipt=seal_one(LocalRead(source,sha),{"file":"outputs/game.fbx",
                         "bytes":source.stat().st_size,"sha256":sha},key,fingerprint,out)
    (out/"manifest.json").write_text(json.dumps({
        "format":"WORLDIFACT_H100_GAME_FBX_CPU_DERIVATIVE",
        "sourceRunId":SOURCE_RUN,"sourceCommit":SOURCE_COMMIT,
        "sourceGameSha256":EXPECTED,"recipientSha256":fingerprint,
        "files":[receipt],"fbxGeometryQA":report,"originalGLBChanged":False,
        "fullPBRTextureInOriginalGLB":True,
        "fBXTextureCompatibility": "LIMITED_EXTERNAL_MAP_SUPPORT",
        "newPaidAIorGPURequests":0,"printReady":False,"supplierAccepted":False
    },sort_keys=True,indent=2)+"\n")
    print(json.dumps({"result":"CPU_FBX_ENCRYPTED_QA_PASSED",
                      "sourceSha256":EXPECTED,"fbxBytes":source.stat().st_size,
                      "fbxSha256":sha,"noPaidGeneration":True}))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("command",choices=["prepare","seal"])
    p.add_argument("--work",type=Path,required=True)
    p.add_argument("--sealed",type=Path)
    a=p.parse_args()
    try:
        if a.command=="prepare":prepare(a.work)
        else:
            require(a.sealed is not None,"SEALED_OUTPUT_REQUIRED")
            seal(a.work,a.sealed)
    except Exception as e:
        code=str(e) if isinstance(e,Refused) and SAFE.fullmatch(str(e)) else "H100_CPU_FBX_STAGE_FAILED"
        print(code,file=sys.stderr)
        raise SystemExit(1) from None
