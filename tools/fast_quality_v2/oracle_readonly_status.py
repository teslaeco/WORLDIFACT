"""Read-only Oracle source and worker identity; no secret output or service writes."""
from __future__ import annotations
import hashlib,json,os,sqlite3,subprocess
from pathlib import Path

KNOWN={
    "server.py":"4e40ac5e30b1dadd3c2b97c18d746a630122ccf3",
    "codex_runner.py":"55a4442f411a7e2c6060cca298a056004d30d9d4",
    "blender_mcp.py":"1fe58476bd1366c8c8106dc76439db1974fa51a4",
    "runtime/run.py":"48e4e456084b5bbd7e6b399f4210992d41bfdfe7",
}
def git_blob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
def service(name):
    try:
        value=subprocess.run(
            ["systemctl","--user","show",name,"--property=ActiveState","--value"],
            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            text=True,timeout=6,check=True).stdout.strip()
        return value if value in ("active","inactive","failed","activating","deactivating") else "UNKNOWN"
    except (OSError,subprocess.SubprocessError):return "UNKNOWN"


def admission_status(host, known, key):
    """Sanitized operator-credential preflight. Never report secret contents."""
    import ipaddress
    import re
    if not host:return "ORACLE_MAINTENANCE_HOST_MISSING"
    if not known:return "ORACLE_MAINTENANCE_KNOWN_HOSTS_MISSING"
    if not key:return "ORACLE_MAINTENANCE_SSH_KEY_MISSING"
    try:
        ip=ipaddress.ip_address(host)
    except (ValueError,TypeError):
        return "ORACLE_MAINTENANCE_HOST_NOT_IP"
    if ip.version != 4 or not ip.is_global:
        return "ORACLE_MAINTENANCE_HOST_NOT_GLOBAL_IPV4"
    if re.fullmatch(re.escape(str(ip))+r' (ssh-ed25519|ecdsa-sha2-nistp256|ssh-rsa) [A-Za-z0-9+/]+={0,2}\n?',known) is None:
        return "ORACLE_MAINTENANCE_HOST_KEY_FORMAT_INVALID"
    if not key.startswith('-----BEGIN OPENSSH PRIVATE KEY-----') or not key.rstrip().endswith('-----END OPENSSH PRIVATE KEY-----'):
        return "ORACLE_MAINTENANCE_KEY_FORMAT_INVALID"
    return "READY"

def snapshot(root):
    path=Path(root)
    status={"revision":"ORACLE_FAST_QUALITY_READ_ONLY","worker":service("froge-worker.service"),
            "tunnel":service("froge-tunnel.service"),"sourceIdentity":"UNKNOWN",
            "installedFastVariant":"UNKNOWN","pendingJobs":None,"readyToUpgrade":False,
            "gpuJobsCreated":0,"paidAstraCalls":0,"stateWrites":0,"serviceRestarts":0}
    hashes={}
    for name in KNOWN:
        item=path/name
        if not item.is_file() or item.is_symlink() or item.stat().st_size>1048576:
            status["sourceIdentity"]="MISSING_OR_UNSAFE";return status
        hashes[name]=git_blob(item.read_bytes())
    status["sourceIdentity"]="EXACT_V33" if hashes==KNOWN else "DIFFERENT_RELEASE_NEEDS_RECONCILIATION"
    marker=path/"fast_preview.py"
    if marker.is_file() and not marker.is_symlink() and marker.stat().st_size<=1048576:
        raw=marker.read_bytes()
        status["installedFastVariant"]="FAST_V1_PRESENT" if b"fast-draft-v1" in raw else ("FAST_V2_PRESENT" if b"fast-quality-v2" in raw else "UNKNOWN_FAST")
    elif marker.exists():status["installedFastVariant"]="UNSAFE_FAST_FILE"
    else:status["installedFastVariant"]="FAST_NOT_INSTALLED"
    db=path/"state/jobs.sqlite"
    if db.is_file() and not db.is_symlink():
        try:
            conn=sqlite3.connect("file:"+str(db)+"?mode=ro",uri=True,timeout=3)
            with conn:
                count=conn.execute("SELECT COUNT(*) FROM jobs WHERE state NOT IN ('succeeded','failed','cancelled')").fetchone()[0]
            conn.close()
            status["pendingJobs"]=count
        except (sqlite3.Error,OSError):pass
    status["readyToUpgrade"]=(status["sourceIdentity"]=="EXACT_V33"
        and status["installedFastVariant"]=="FAST_NOT_INSTALLED"
        and status["pendingJobs"]==0
        and status["worker"]==status["tunnel"]=="active")
    return status

if __name__=="__main__":
    print(json.dumps(snapshot(Path.home()/"froge-connector"),sort_keys=True))
