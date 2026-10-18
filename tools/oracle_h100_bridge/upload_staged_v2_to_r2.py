"""Run on OWNER Oracle Cloud Shell: stream already-staged V2 source to one R2 URL.

The one-time URL is supplied privately in WF_R2_UPLOAD_URL_B64; this script is
source-pinned public code and does not embed an R2 secret or user imagery.
No GPU, Astra, Oracle server mutation, SQLite or app operation.
"""
from __future__ import annotations
import base64
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import io

REGION = "eu-amsterdam-1"
BUCKET = "worldifact-artifacts"
ENDPOINT = "44c5391a2e203041d393e4be4e760fd1.r2.cloudflarestorage.com"
SHA256 = "4aeae715881d51b3df297a5e54b47aaa318b1ecc54bed986cd9322c08921965e"
SIZE = 10552952
NAME = "WORLDIFACT_H100_V2_THREE_REFERENCES_PRIVATE_ONLY.zip"
KEY = f"owner-sources/h100-v2/{SHA256}/{NAME}"
PRIVATE_SOURCE = f"/home/opc/.worldifact-h100-v2-private/{NAME}"
EXPECTED_ASSETS = {
    "source/orthographic.png": "ef78fd74dc8a0974afe280bf89194afbe21694a040363e08596296ee008e9dbe",
    "source/cinematic.png": "657011c6c2a330c88b6155a953c4b901981faed6c0f2f241885cc6739ac33c58",
    "source/turnaround.png": "6f207ba5cbd3d18c851a102a55864b34489b5809ee6a05a875885c937a180436",
    "views/front.png": "11e3a26a5813a69cd4ff24a54c110c250df74263ef9dca0cf83802c94ec326e5",
    "views/left_armored_profile.png": "029117ac8e6368da7a2bcf1bf169945661df3cc30dba0d303c1d232a344b9ac1",
    "views/rear.png": "715ecc0d516ce9b4e7a7018b5c06964422589d8e0b0d15bf5773d317cfd12dad",
    "views/right_exposed_profile.png": "0612666be4dc8a8ce89f652e4325e6f9a0af2d63c2534a2fe5ea57024b0dcb78",
}


class Refuse(ValueError):
    pass


def require(ok,reason):
    if not ok:
        raise Refuse(reason)


def fixed_capability(encoded):
    require(type(encoded) is str and 150 < len(encoded) <= 12000
            and re.fullmatch(r"[A-Za-z0-9_=/+\-]+", encoded),
            "SIGNED_URL_NOT_SUPPLIED")
    try:
        url = base64.b64decode(encoded, validate=True).decode("utf-8")
        x = urllib.parse.urlsplit(url)
        query = urllib.parse.parse_qs(x.query, strict_parsing=True)
    except (ValueError,UnicodeDecodeError):
        raise Refuse("BAD_SHORT_LIVED_CAPABILITY") from None
    require(x.scheme=="https" and x.hostname==ENDPOINT and
            not x.port and x.username is None and x.password is None
            and urllib.parse.unquote(x.path)==f"/{BUCKET}/{KEY}" and not x.fragment,
            "UPLOAD_DESTINATION_UNAPPROVED")
    try:
        ttl=int(query["X-Amz-Expires"][0])
    except (KeyError,ValueError,TypeError,IndexError):
        raise Refuse("CAPABILITY_EXPIRY_NOT_VERIFIED") from None
    require(0<ttl<=3600 and "X-Amz-Signature" in query and
            query.get("X-Amz-Algorithm")==["AWS4-HMAC-SHA256"] and
            query.get("X-Amz-SignedHeaders"),
            "CAPABILITY_SIGNATURE_UNEXPECTED")
    return url


def run(args, *, environment=None, timeout=95):
    try:
        p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                         stdin=subprocess.DEVNULL,env=environment,timeout=timeout)
    except (OSError,subprocess.TimeoutExpired):
        raise Refuse("ORACLE_SOURCE_READ_UNCONFIRMED") from None
    require(p.returncode==0 and len(p.stdout)<=SIZE+65536,
            "ORACLE_SOURCE_READ_FAILED")
    return p.stdout


def resolve_vm():
    require(Path("/etc/oci/config").is_file(),"NOT_ORIGINAL_OCI_CLOUD_SHELL")
    key=Path.home()/"ssh-key-2026-09-06.key"
    require(key.is_file() and not key.is_symlink(),"ORIGINAL_SSH_KEY_MISSING")
    env=os.environ.copy()
    env.update(OCI_CLI_AUTH="instance_obo_user",OCI_CLI_PROFILE=REGION,
               OCI_CLI_CONFIG_FILE="/etc/oci/config")
    def one(args):
        try:
            value=json.loads(run(["oci","--region",REGION]+args,
                                 environment=env).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise Refuse("OCI_IDENTITY_UNCONFIRMED") from None
        require(type(value) is list and len(value)==1 and type(value[0]) is str,
                "NOT_EXACTLY_ONE_RUNNING_VM")
        return value[0]
    instance=one(["search","resource","structured-search","--query-text",
                  "query instance resources where displayName = 'froge-blender' && lifeCycleState = 'RUNNING'",
                  "--query","data.items[].identifier","--output","json"])
    require(instance.startswith("ocid1.instance.") and not any(c.isspace() for c in instance),
            "WRONG_VM_IDENTITY")
    ip=one(["compute","instance","list-vnics","--instance-id",instance,"--all",
            "--query",'data[?"is-primary" == `true`]."public-ip"', "--output","json"])
    require(ipaddress.ip_address(ip).is_global,"VM_IP_UNSAFE")
    return ip,key


def get_private_reference():
    ip,key=resolve_vm()
    # One fixed existing private file, read only, using the author's strict SSH host trust.
    ssh=["ssh","-F","/dev/null","-T","-i",str(key),
         "-o","IdentitiesOnly=yes","-o","StrictHostKeyChecking=yes",
         "-o","BatchMode=yes","-o","ConnectTimeout=20","opc@"+ip,
         "cat "+PRIVATE_SOURCE]
    raw=run(ssh,timeout=130)
    require(len(raw)==SIZE and hashlib.sha256(raw).hexdigest()==SHA256,
            "STAGED_PRIVATE_SOURCE_CHANGED")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names=set(archive.namelist())
        require(names==set(EXPECTED_ASSETS)|{"manifest.json"},
                "V2_ZIP_FILES_CHANGED")
        for name,digest in EXPECTED_ASSETS.items():
            require(hashlib.sha256(archive.read(name)).hexdigest()==digest,
                    "V2_SOURCE_CONTENT_CHANGED")
    return raw


def upload_once(url,raw):
    headers={"Content-Type":"application/zip",
             "Content-Length":str(SIZE),"If-None-Match":"*",
             "x-amz-meta-sha256":SHA256}
    request=urllib.request.Request(url,data=raw,headers=headers,method="PUT")
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,request,fp,code,msg,headers,newurl):
            return None
    try:
        with urllib.request.build_opener(NoRedirect()).open(request,timeout=110) as response:
            require(response.status in (200,201) and response.geturl()==url,
                    "R2_PUT_UNEXPECTED_REDIRECT_OR_STATUS")
    except urllib.error.HTTPError:
        raise Refuse("R2_PUT_REJECTED_CHECK_REMOTE_BEFORE_RETRY") from None
    except Refuse:
        raise
    except Exception:
        raise Refuse("R2_PUT_RESULT_UNKNOWN_NO_AUTOMATIC_RETRY") from None
    return {"status":"R2_PUT_ACCEPTED_AWAIT_INDEPENDENT_FULL_HASH",
            "bytes":len(raw),"sha256":SHA256,"gpuCalls":0,
            "userAccountMutations":0,"automaticRetry":False}


def main():
    try:
        url=fixed_capability(os.environ.get("WF_R2_UPLOAD_URL_B64",""))
        raw=get_private_reference()
        print(json.dumps(upload_once(url,raw),sort_keys=True))
        return 0
    except Refuse as exc:
        print(json.dumps({"status":str(exc),"gpuCalls":0,"automaticRetry":False}))
        return 2
    except Exception:
        print(json.dumps({"status":"TRANSFER_UNCONFIRMED_NO_AUTOMATIC_RETRY",
                          "gpuCalls":0,"automaticRetry":False}))
        return 2


if __name__=="__main__":
    sys.exit(main())
