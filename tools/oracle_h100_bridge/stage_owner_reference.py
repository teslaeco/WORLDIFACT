"""Upload verified private owner H100 source from ORIGINAL Oracle Cloud Shell to owner VM.

NO provider requests, no R2 writes, no app restart, no model generated.
Run only after using Cloud Shell Menu > Upload to upload the ZIP.
"""
import hashlib, ipaddress, json, os, pathlib, re, shlex, subprocess, sys

REGION="eu-amsterdam-1"
NAME="WORLDIFACT_H100_V2_THREE_REFERENCES_PRIVATE_ONLY.zip"
EXPECTED_SHA="4aeae715881d51b3df297a5e54b47aaa318b1ecc54bed986cd9322c08921965e"
EXPECTED_BYTES=10552952
REMOTE=r"""
import hashlib,json,os,pathlib,stat,sys,uuid
root=pathlib.Path.home()/'.worldifact-h100-v2-private'
name='WORLDIFACT_H100_V2_THREE_REFERENCES_PRIVATE_ONLY.zip'
expected='4aeae715881d51b3df297a5e54b47aaa318b1ecc54bed986cd9322c08921965e'
bytes_expected=10552952
try:
 data=sys.stdin.buffer.read(bytes_expected+1)
 assert len(data)==bytes_expected and hashlib.sha256(data).hexdigest()==expected
 assert not root.is_symlink()
 if root.exists():
  s=root.stat()
  assert root.is_dir() and s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o700
 else: root.mkdir(mode=0o700)
 dest=root/name
 if dest.exists() or dest.is_symlink():
  assert dest.is_file() and not dest.is_symlink()
  with dest.open('rb') as inp: assert hashlib.file_digest(inp,'sha256').hexdigest()==expected
  status='ALREADY_PRESENT_VERIFIED'
 else:
  tmp=root/('.upload-'+uuid.uuid4().hex)
  try:
   fd=os.open(tmp,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
   with os.fdopen(fd,'wb') as stream:
    stream.write(data);stream.flush();os.fsync(stream.fileno())
   os.link(tmp,dest,follow_symlinks=False)
   d=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
   try:os.fsync(d)
   finally:os.close(d)
  finally:tmp.unlink(missing_ok=True)
  status='STAGED_PRIVATE_VM'
 print(json.dumps({'status':status,'sha256':expected,'bytes':bytes_expected,
                   'R2Transfer':False,'GPUCalls':0,'PaidAstraCalls':0}))
except Exception:
 print(json.dumps({'status':'SOURCE_STAGE_NOT_CONFIRMED','GPUCalls':0}))
 sys.exit(1)
"""
def require(ok,code):
 if not ok:raise ValueError(code)

def run(args,env=None,payload=None,timeout=65):
 try:p=subprocess.run(args,input=payload,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=env,timeout=timeout)
 except Exception:raise ValueError("COMMAND_UNKNOWN_NO_RETRY") from None
 require(p.returncode==0 and len(p.stdout)<32768,"COMMAND_FAILED_NO_RETRY")
 return p.stdout

def main():
 path=pathlib.Path(NAME)
 require(path.is_file() and not path.is_symlink() and path.stat().st_size==EXPECTED_BYTES,"UPLOAD_REFERENCE_ZIP_FIRST")
 raw=path.read_bytes()
 require(hashlib.sha256(raw).hexdigest()==EXPECTED_SHA,"WRONG_REFERENCE_ZIP")
 from zipfile import ZipFile
 import io
 with ZipFile(io.BytesIO(raw)) as z:
  expected={'source/cinematic.png','source/orthographic.png','source/turnaround.png',
            'views/front.png','views/left_armored_profile.png','views/rear.png',
            'views/right_exposed_profile.png','manifest.json'}
  require(set(z.namelist())==expected and z.testzip() is None,"ZIP_CONTENT_INVALID")
  m=json.loads(z.read('manifest.json'))
  refs={entry['name']:entry['sha256'] for entry in m['assets']}
  require(all(hashlib.sha256(z.read(name)).hexdigest()==sha for name,sha in refs.items()),
          "ZIP_ASSET_HASH_CHANGED")
 require(pathlib.Path('/etc/oci/config').is_file(),"NOT_EXPECTED_ORACLE_CLOUD_SHELL")
 key=pathlib.Path.home()/'ssh-key-2026-09-06.key'
 require(key.is_file() and not key.is_symlink(),"OWNER_SSH_KEY_MISSING")
 env=os.environ.copy()
 env.update(OCI_CLI_CONFIG_FILE='/etc/oci/config',OCI_CLI_AUTH='instance_obo_user',OCI_CLI_PROFILE=REGION)
 def lookup(args):
  result=json.loads(run(['oci','--region',REGION]+args,env=env).decode())
  require(type(result) is list and len(result)==1 and type(result[0]) is str,"EXPECTED_ONE_RUNNING_VM")
  return result[0]
 instance=lookup(['search','resource','structured-search','--query-text',
      "query instance resources where displayName = 'froge-blender' && lifeCycleState = 'RUNNING'",
      '--query','data.items[].identifier','--output','json'])
 require(instance.startswith('ocid1.instance.'),"WRONG_VM")
 ip=lookup(['compute','instance','list-vnics','--instance-id',instance,'--all',
            '--query','data[]."public-ip"','--output','json'])
 require(ipaddress.ip_address(ip).is_global,"VM_ADDRESS_INVALID")
 cmd=['ssh','-F','/dev/null','-T','-i',str(key),'-o','IdentitiesOnly=yes',
      '-o','StrictHostKeyChecking=yes','-o','BatchMode=yes','-o','ConnectTimeout=20',
      'opc@'+ip,'python3 -B -c '+shlex.quote(REMOTE)]
 result=json.loads(run(cmd,payload=raw,timeout=125))
 require(result.get('status') in ('STAGED_PRIVATE_VM','ALREADY_PRESENT_VERIFIED')
         and result.get('sha256')==EXPECTED_SHA and result.get('bytes')==EXPECTED_BYTES,
         "REMOTE_STORE_NOT_CONFIRMED")
 print(json.dumps(result,sort_keys=True))
 print("PRIVATE_ORACLE_REFERENCE_STAGED; NO H100 DISPATCH OR R2 UPLOAD")
if __name__=='__main__':
 try:main()
 except Exception as error:
  value=str(error)
  if not re.fullmatch(r'[A-Z0-9_]{1,80}',value):value='PRIVATE_STAGE_UNCONFIRMED'
  print("STOP: "+value+"; NO AUTOMATIC RETRY",file=sys.stderr)
  raise SystemExit(1)
