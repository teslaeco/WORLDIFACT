#!/usr/bin/env python3
"""WORLDIFACT V6 single-command Oracle Cloud Shell operator.

Verifies existing froge-blender VM, prepares separately stored 3D geometry
and real 8192px PBR material targets on a private Oracle mount (if available).
Does not impersonate an authenticated Runpod caller or run a wrong-model GPU
job. The H100 operator must use protected provider secrets and exact sources.
"""
from __future__ import annotations
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import subprocess
import sys

REGION = "eu-amsterdam-1"
REFERENCE = "WORLDIFACT_ULTRA_Rapper_References_20261019.zip"
SOURCE_SHA = "fb2a19cb749c21146af658746177fa9a893ea074ab978f5beb74b072fe4e4f52"

REMOTE = r'''
import hashlib,json,os,shutil,subprocess
from pathlib import Path

src_name="WORLDIFACT_ULTRA_Rapper_References_20261019.zip"
src_sha="fb2a19cb749c21146af658746177fa9a893ea074ab978f5beb74b072fe4e4f52"
roles=("stone","hoodie","cargo","cap","shoes","gold","eyes")
channels=("baseColor","normal","metallicRoughness")

def available(path):
    st=os.statvfs(path)
    return st.f_bavail*st.f_frsize

volume=Path("/var/oled")
prefer=volume.is_mount() and available(volume)>=6*1024**3
base=volume/"worldifact"/"experiments"/"rapper-v6" if prefer else Path.home()/".worldifact"/"experiments"/"rapper-v6"
if prefer:
    parent=volume/"worldifact"
    if not parent.exists():
        rc=subprocess.run(["sudo","-n","install","-d","-o","opc","-g","opc","-m","0700",str(parent)],
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode
        if rc:base=Path.home()/".worldifact"/"experiments"/"rapper-v6"

if base.exists() and (base.is_symlink() or base.stat().st_uid!=os.getuid()):
    raise RuntimeError("OWNER_OUTPUT_DIRECTORY_NOT_PRIVATE")
base.mkdir(parents=True,exist_ok=True,mode=0o700)
for name in ("source","geometry","exports","renders","receipts","qa","logs","scratch"):
    (base/name).mkdir(exist_ok=True,mode=0o700)
for role in roles:
    (base/"textures"/role).mkdir(parents=True,exist_ok=True,mode=0o700)

def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(1048576),b""):h.update(block)
    return h.hexdigest()

candidates=[
 Path.home()/src_name,Path.home()/"uploads"/src_name,
 Path.home()/".worldifact-rapper-private"/src_name,
 volume/"worldifact"/"experiments"/"rapper-v6"/"source"/src_name,
 base/"source"/src_name,
]
source=next((p for p in candidates if p.is_file() and not p.is_symlink()
    and p.stat().st_size<20*1024**2 and digest(p)==src_sha),None)

if source is not None:
    dst=base/"source"/src_name
    if not dst.exists():
        tmp=dst.with_suffix(".partial")
        if tmp.exists():raise RuntimeError("PARTIAL_REFERENCE_REQUIRES_REVIEW")
        with source.open("rb") as src,tmp.open("xb") as target:
            shutil.copyfileobj(src,target,1048576)
            target.flush();os.fsync(target.fileno())
        if digest(tmp)!=src_sha:
            tmp.unlink(missing_ok=True)
            raise RuntimeError("REFERENCE_COPY_SHA_MISMATCH")
        tmp.replace(dst)

plan={
 "schemaVersion":1,
 "job":"WORLDIFACT_RAPPER_V6_SEPARATED_GEOMETRY_PBR8K",
 "status":"PREPARED_AWAITING_PROTECTED_GPU" if source is not None
          else "PREPARED_AWAITING_PRIVATE_REFERENCE",
 "sourceArchive":src_name,"sourceSha256":src_sha,
 "modelGLB":"geometry/rapper_v6_geometry_uv.glb",
 "modelEmbedsTextureBytes":False,
 "textureMaps":{role:[f"textures/{role}/{channel}_8192.png" for channel in channels]
    for role in roles},
 "textureResolution":[8192,8192],
 "sharedAtlases":7,"pbrChannelSets":21,
 "separateMeshes":"head eyes/irises cap/brim hood/hoodie sleeves/hands cargo pockets shoes individual chain links watch",
 "exports":["exports/rapper_v6.gltf","exports/rapper_v6.bin",
            "exports/rapper_v6.blend","exports/rapper_v6.obj","exports/rapper_v6.fbx"],
 "qa":"4 real 360 degree model views + clay and PBR + source likeness review",
 "durableFinalStorage":"private Cloudflare R2 or verified Runpod network volume, not ephemeral Pod disk",
 "gpuBudgetUsdMax":6,
 "gpuAttempted":False,"hostedOnWorldifact":False,
}
manifest=base/"receipts"/"job_plan.json"
if manifest.exists():
    if manifest.is_symlink() or manifest.stat().st_uid!=os.getuid():
        raise RuntimeError("EXISTING_JOB_RECEIPT_OWNER_MISMATCH")
    previous=json.loads(manifest.read_text())
    if previous.get("job")!=plan["job"] or previous.get("sourceSha256")!=src_sha:
        raise RuntimeError("EXISTING_JOB_IDENTITY_CHANGED")
else:
    fd=os.open(manifest,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,"w") as f:
        json.dump(plan,f,indent=2);f.write("\n");f.flush();os.fsync(f.fileno())

try:
    result=subprocess.run(["findmnt","-rn","-o","TARGET,FSTYPE"],
       capture_output=True,text=True,timeout=10)
    network=[line for line in result.stdout.splitlines() if len(line.split())==2
             and line.split()[1] in ("nfs","nfs4","fuse.s3fs","fuse.rclone")]
except Exception:network=[]

print(json.dumps({
 "status":"SEPARATE_GEOMETRY_8K_PBR_JOB_PREPARED_NOT_GENERATED",
 "vm":"froge-blender","jobFolder":str(base),
 "rootFreeGiB":round(available("/")/1024**3,2),
 "oledFreeGiB":round(available(volume)/1024**3,2),
 "oledIsOracleMount":volume.is_mount(),
 "runpodNetworkVolumeVerified":False,
 "oracleNetworkMountCount":len(network),
 "referenceSha256VerifiedLocally":source is not None,
 "geometryFileSeparate":True,"planned8192pxPbrMaps":21,
 "gpuStarted":False,"needs":"PRIVATE_RAPPER_INPUT_AND_LICENSED_RUNPOD_EXECUTOR",
 "jobPlan":str(manifest),
},sort_keys=True))
'''

def run(args,env=None):
    full=os.environ.copy()
    full.update(env or {})
    result=subprocess.run(args,capture_output=True,text=True,env=full,timeout=80)
    if result.returncode:raise RuntimeError("COMMAND_FAILED_"+str(args[0]))
    return result.stdout.strip()

def oci_one(args,query):
    result=run(["oci","--region",REGION]+args+["--query",query,"--raw-output"],
        {"OCI_CLI_AUTH":"instance_obo_user","OCI_CLI_CONFIG_FILE":"/etc/oci/config"})
    if not result or "\n" in result or result in ("None","null"):
        raise RuntimeError("EXACTLY_ONE_OCI_RESULT_REQUIRED")
    return result

def main():
    if not Path("/etc/oci/config").is_file():
        raise RuntimeError("ORIGINAL_OCI_CLOUD_SHELL_REQUIRED")
    instance=oci_one(["search","resource","structured-search","--query-text",
       "query instance resources where displayName = 'froge-blender' && lifeCycleState = 'RUNNING'"],
       "data.items[0].identifier")
    if not instance.startswith("ocid1.instance."):
        raise RuntimeError("WRONG_OCI_VM")
    ip=oci_one(["compute","instance","list-vnics","--instance-id",instance],
       'data[0]."public-ip"')
    if not ipaddress.ip_address(ip).is_global:
        raise RuntimeError("UNSAFE_VM_NETWORK_ADDRESS")
    key=Path.home()/"ssh-key-2026-09-06.key"
    if not key.is_file() or key.is_symlink():
        raise RuntimeError("OWNER_SSH_KEY_UNAVAILABLE_DO_NOT_SEND_KEY")
    ssh=["ssh","-T","-i",str(key),"-o","IdentitiesOnly=yes",
         "-o","BatchMode=yes","-o","StrictHostKeyChecking=yes",
         "-o","ConnectTimeout=18","opc@"+ip,"python3","-"]
    result=subprocess.run(ssh,input=REMOTE,text=True,capture_output=True,timeout=120)
    if result.returncode:raise RuntimeError("SSH_OR_PRIVATE_STORAGE_PREPARATION_FAILED")
    print(json.dumps(json.loads(result.stdout.strip()),indent=2,ensure_ascii=False))

if __name__=="__main__":
    try:main()
    except Exception as exc:
        print(json.dumps({"status":"BLOCKED_NOT_CHARGED","reason":str(exc),
                          "gpuStarted":False},ensure_ascii=False))
        sys.exit(2)
