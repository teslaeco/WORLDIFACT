"""Reconcile old launcher receipt against actual Oracle VM facts, READ ONLY.

Run on the ORIGINAL owner's eu-amsterdam-1 Oracle Cloud Shell. It uses the
existing OCI delegated identity and strict-host-checked SSH. No API provider
writes, VM service restarts, model generation, account/point/DB mutations.
"""
from __future__ import annotations
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys

REGION = "eu-amsterdam-1"
RELEASE = "7f357323fafb362bd72cf05799a4bba8f5100d52"
REVIEWED_SERVER = "c3e6b1e2894515ceabb4ec6570b8e68a5398664743212a36ba16a77be8200150"
SOURCE_ARCHIVE = "WORLDIFACT_H100_V2_THREE_REFERENCES_PRIVATE_ONLY.zip"
SOURCE_SHA = "4aeae715881d51b3df297a5e54b47aaa318b1ecc54bed986cd9322c08921965e"
REMOTE = r'''
import hashlib,json,os,shutil,sqlite3,stat,subprocess,time
from pathlib import Path
root=Path.home()/'froge-connector'
expected='c3e6b1e2894515ceabb4ec6570b8e68a5398664743212a36ba16a77be8200150'
result={'mode':'READ_ONLY','gpuCalls':0,'paidProviderCalls':0,'serviceRestarts':0,
        'databaseWrites':0,'sourceUploadCalls':0,'worldifactRootFound':root.is_dir(),
        'sourceHash':'UNKNOWN','sourceIdentity':'UNKNOWN','runtimeReceipt':'UNKNOWN',
        'activationAttempt':'UNKNOWN','worker':'UNKNOWN','tunnel':'UNKNOWN',
        'sqlite':'UNKNOWN','activeJobs':None,'privateReference':'UNKNOWN','freeGiB':None}
def sha(path,maximum):
 if path.is_symlink() or not path.is_file() or path.stat().st_size>maximum:
  return None
 h=hashlib.sha256()
 with path.open('rb') as f:
  while True:
   chunk=f.read(1048576)
   if not chunk: break
   h.update(chunk)
 return h.hexdigest()
def active(unit):
 try:
  x=subprocess.run(['systemctl','--user','is-active',unit],
   capture_output=True,text=True,timeout=9)
  return x.stdout.strip() if x.stdout.strip() in (
   'active','inactive','failed','activating','deactivating') else 'UNKNOWN'
 except Exception:return 'UNKNOWN'
result['worker']=active('froge-worker.service')
result['tunnel']=active('froge-tunnel.service')
try:
 u=shutil.disk_usage(root)
 result['freeGiB']=round(u.free/1073741824,2)
except Exception:pass
try:
 s=sha(root/'server.py',4194304)
 if s:
  result['sourceHash']=s
  result['sourceIdentity']='REVIEWED_DURABLE' if s==expected else 'OTHER_VERSION_PRESERVE'
except Exception:pass
try:
 marker=root/'.worldifact-durable-admission-runtime.json'
 if marker.is_file() and not marker.is_symlink() and marker.stat().st_size<=16384:
  data=json.loads(marker.read_bytes())
  result['runtimeReceipt']='DURABLE_RECEIPT_PRESENT' if isinstance(data,dict) and data.get('revision')=='oracle-durable-admission-v1' else 'DIFFERENT_RECEIPT'
 else:result['runtimeReceipt']='MISSING'
except Exception:result['runtimeReceipt']='UNREADABLE'
try:
 receipt=Path.home()/'.local/state/worldifact-admission-activation'/'7f357323fafb362bd72cf05799a4bba8f5100d52'/'result.json'
 if receipt.is_file() and not receipt.is_symlink() and receipt.stat().st_size<32768:
  data=json.loads(receipt.read_bytes())
  if data.get('phase')=='WORLDIFACT_DURABLE_ADMISSION_VERIFIED' and data.get('activation_committed') is True:
   result['activationAttempt']='COMMITTED_REPORTED'
  elif data.get('refusal_code')=='launcher_unconfirmed':
   result['activationAttempt']='LAUNCHER_UNCONFIRMED'
  else: result['activationAttempt']='OTHER_TERMINAL_RESULT'
 else:result['activationAttempt']='NO_RECEIPT'
except Exception:result['activationAttempt']='UNREADABLE'
try:
 path=root/'state/jobs.sqlite'
 if path.is_file() and not path.is_symlink():
  db=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=3)
  try:
   db.execute('PRAGMA query_only=ON')
   deadline=time.monotonic()+9
   db.set_progress_handler(lambda:int(time.monotonic()>deadline),1000)
   report=db.execute('PRAGMA quick_check(1)').fetchone()[0]
   rows=db.execute("SELECT state,COUNT(*) FROM jobs GROUP BY state").fetchall()
   allowed={'succeeded','failed','cancelled','queued','generating','retrying','building'}
   result['activeJobs']=sum(int(n) for s,n in rows if s not in ('succeeded','failed','cancelled'))
   result['sqlite']='PASS' if report=='ok' and all(s in allowed for s,n in rows) else 'REVIEW'
  finally:db.close()
except Exception:result['sqlite']='INCOMPLETE'
try:
 source=Path.home()/'.worldifact-h100-v2-private'/'WORLDIFACT_H100_V2_THREE_REFERENCES_PRIVATE_ONLY.zip'
 checked=sha(source,12582912)
 result['privateReference']='HASH_VERIFIED' if checked=='4aeae715881d51b3df297a5e54b47aaa318b1ecc54bed986cd9322c08921965e' else 'MISSING_OR_CHANGED'
except Exception:result['privateReference']='UNAVAILABLE'
result['safeToAttemptProductionUpdate']=False
result['reason']='INDEPENDENT_REVIEW_AND_VERSION_CONFLICT_RECONCILIATION_REQUIRED'
print(json.dumps(result,sort_keys=True))
'''

class Refused(ValueError): pass
def require(ok,reason):
    if not ok: raise Refused(reason)

def call(args, env=None, payload=None, timeout=75):
    try:
        v=subprocess.run(args,input=payload,capture_output=True,env=env,timeout=timeout)
    except (OSError,subprocess.TimeoutExpired):
        raise Refused("READONLY_CHECK_UNCONFIRMED") from None
    require(v.returncode==0 and 0<len(v.stdout)<=32000,"READONLY_CHECK_FAILED")
    return v.stdout

def one(args,env):
    v=json.loads(call(["oci","--region",REGION]+args,env=env).decode())
    require(type(v) is list and len(v)==1 and type(v[0]) is str,"EXPECTED_ONE_ORACLE_RESOURCE")
    return v[0]

def main():
    key=Path.home()/"ssh-key-2026-09-06.key"
    require(key.is_file() and not key.is_symlink(),"ORIGINAL_SSH_KEY_MISSING")
    require(Path("/etc/oci/config").is_file(),"NOT_ORIGINAL_ORACLE_CLOUD_SHELL")
    env=os.environ.copy()
    env.update(OCI_CLI_CONFIG_FILE="/etc/oci/config",
               OCI_CLI_AUTH="instance_obo_user",OCI_CLI_PROFILE=REGION)
    instance=one(["search","resource","structured-search","--query-text",
        "query instance resources where displayName = 'froge-blender' && lifeCycleState = 'RUNNING'",
        "--query","data.items[].identifier","--output","json"],env)
    require(re.fullmatch(r"ocid1\.instance\.[A-Za-z0-9._-]+",instance),"VM_ID_CHANGED")
    ip=one(["compute","instance","list-vnics","--instance-id",instance,"--all",
            "--query",'data[]."public-ip"',"--output","json"],env)
    require(ipaddress.ip_address(ip).is_global,"UNSAFE_VM_ADDRESS")
    ssh=["ssh","-F","/dev/null","-T","-i",str(key),"-o","IdentitiesOnly=yes",
         "-o","StrictHostKeyChecking=yes","-o","BatchMode=yes",
         "-o","ConnectTimeout=20","-o","ServerAliveInterval=10",
         "-o","ServerAliveCountMax=2","opc@"+ip,"python3 -B -"]
    summary=json.loads(call(ssh,payload=REMOTE.encode(),timeout=110).decode())
    require(summary.get("mode")=="READ_ONLY" and summary.get("gpuCalls")==0
            and summary.get("paidProviderCalls")==0
            and summary.get("databaseWrites")==0 and summary.get("serviceRestarts")==0,
            "UNEXPECTED_VM_RESPONSE")
    print(json.dumps(summary,sort_keys=True,indent=2))
    print("WORLDIFACT_ORACLE_AUDIT_DONE_NO_WRITES")
if __name__=="__main__":
    try:main()
    except Exception as ex:
        code=str(ex)
        if not isinstance(ex,Refused) or not re.fullmatch("[A-Z0-9_]{1,80}",code):
            code="READONLY_STATUS_UNCONFIRMED"
        print("STOP: "+code+"; no retry or restart",file=sys.stderr)
        raise SystemExit(1)
