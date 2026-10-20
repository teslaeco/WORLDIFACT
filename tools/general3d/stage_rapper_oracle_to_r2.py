"""One fixed owner Rapper ZIP from authorized Oracle VM to private R2.

Protected GitHub Production secrets only; no GPU, OpenAI call or credits.
Exactly one source path, one R2 create-only key and full-byte SHA readback.
If existing or ambiguous PUT, NEVER repeat a cloud write blindly.
"""
from __future__ import annotations
import base64,hashlib,io,ipaddress,json,os,re,subprocess,sys,tempfile,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"tools"/"runpod_worker"))

SHA="fb2a19cb749c21146af658746177fa9a893ea074ab978f5beb74b072fe4e4f52"
BYTES=7956749
NAME="WORLDIFACT_ULTRA_Rapper_References_20261019.zip"
REMOTE="/var/oled/worldifact/experiments/rapper-v6/source/"+NAME
KEY=f"owner-sources/rapper-v6/{SHA}/{NAME}"
BUCKET="worldifact-artifacts"
PREFIX="WORLDIFACT_ULTRA_Rapper/"
IMAGES={
 "hero_front.png":"fa2f5636855bd4b2a8c16cb22e61ecafe4f7daa0f3e15ec9df206cc8fd9ed7d5",
 "multiview_design_sheet.png":"984e78667d9d5dbebed4765a75e42e3ff81327f53f1053f81a43685ae97b45ff",
 "front_view_uncalibrated.png":"60d3fb2a3fc8d59c47e49c7b8d5328ce27bf8ad0506da31583d719536a23d648",
 "three_quarter_view_uncalibrated.png":"9f9db64b54197ed932cc7226c2c91b89f50b89d9ff3948c8750e2610f97d2ec2",
 "side_view_uncalibrated.png":"19b00f482e4f55a1d0c2d2256c7563b9c516ccb2b73529a8339af5c25562446b",
 "back_view_uncalibrated.png":"f7cb422049962543e364c484b96cf1815bb3c49856cf857c6af6f22c3b582200",
}
EXTRAS={"reference_manifest.json","CODEX_TASK.md"}
class Blocked(ValueError):pass
def demand(ok,code):
 if not ok:raise Blocked(code)
def sha(value):return hashlib.sha256(value).hexdigest()

def verify_source(raw):
 demand(type(raw) is bytes and len(raw)==BYTES and sha(raw)==SHA,
        "OWNER_ORACLE_ZIP_SHA_SIZE_MISMATCH")
 try:
  with zipfile.ZipFile(io.BytesIO(raw)) as z:
   entries=z.infolist()
   names=[x.filename for x in entries]
   demand(len(names)==len(set(names)) and
          set(names)=={PREFIX+n for n in IMAGES}|{PREFIX+n for n in EXTRAS},
          "RAPPER_ZIP_NAMES_CHANGED")
   demand(not any(x.flag_bits&1 or x.file_size>14*1024*1024 or x.is_dir() for x in entries),
          "RAPPER_ARCHIVE_ENTRY_UNSAFE")
   demand(z.testzip() is None,"RAPPER_ZIP_CRC_FAILED")
   manifest=json.loads(z.read(PREFIX+"reference_manifest.json"))
   demand(manifest.get("project")=="WORLDIFACT ULTRA" and
          type(manifest.get("images")) is dict,"RAPPER_MANIFEST_UNTRUSTED")
   for name,hash_value in IMAGES.items():
    blob=z.read(PREFIX+name)
    demand(sha(blob)==hash_value and
           manifest["images"].get(name,{}).get("sha256")==hash_value,
           "RAPPER_ORIGINAL_VIEW_SHA_MISMATCH")
 except Blocked:raise
 except Exception:raise Blocked("RAPPER_REFERENCE_BUNDLE_INVALID") from None
 return {"zipSha256":SHA,"bytes":BYTES,"originalAndCropImages":len(IMAGES)}

def verify_ssh_settings(env):
 host=env.get("ORACLE_MAINTENANCE_HOST","")
 try:
  address=ipaddress.ip_address(host)
 except ValueError:raise Blocked("ORACLE_HOST_NOT_LITERAL_IPV4") from None
 demand(isinstance(address,ipaddress.IPv4Address) and address.is_global,
        "ORACLE_HOST_NOT_PUBLIC_IP")
 hosts=env.get("ORACLE_MAINTENANCE_KNOWN_HOSTS","")
 parts=hosts.strip().split(" ")
 demand(len(parts)==3 and parts[0]==host and
        parts[1] in ("ssh-ed25519","ecdsa-sha2-nistp256","ssh-rsa") and
        re.fullmatch(r"[A-Za-z0-9+/]+={0,2}",parts[2]) is not None,
        "SSH_KNOWN_HOST_NOT_PINNED")
 try:base64.b64decode(parts[2],validate=True)
 except Exception:raise Blocked("SSH_KNOWN_HOST_BAD_KEY") from None
 key=env.get("ORACLE_MAINTENANCE_SSH_KEY","").strip()
 demand(key.startswith("-----BEGIN OPENSSH PRIVATE KEY-----") and
        key.endswith("-----END OPENSSH PRIVATE KEY-----") and
        100<len(key)<32768,"OWNER_SSH_KEY_INVALID")
 return host,hosts.strip()+"\n",key+"\n"

def read_exact_oracle(env):
 host,hosts,key=verify_ssh_settings(env)
 with tempfile.TemporaryDirectory(prefix="worldifact-rapper-ssh-") as t:
  d=Path(t);identity=d/"identity";known=d/"known_hosts"
  fd=os.open(identity,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
  with os.fdopen(fd,"w") as f:f.write(key)
  known.write_text(hosts,encoding="ascii")
  known.chmod(0o600)
  args=["ssh","-F","/dev/null","-T","-n","-p","22","-l","opc","-i",str(identity),
        "-o","IdentitiesOnly=yes","-o","IdentityAgent=none",
        "-o","StrictHostKeyChecking=yes","-o","UserKnownHostsFile="+str(known),
        "-o","GlobalKnownHostsFile=/dev/null","-o","BatchMode=yes",
        "-o","PreferredAuthentications=publickey","-o","PasswordAuthentication=no",
        "-o","KbdInteractiveAuthentication=no","-o","ForwardAgent=no",
        "-o","ForwardX11=no","-o","ClearAllForwardings=yes",
        "-o","PermitLocalCommand=no","-o","ProxyCommand=none",
        "-o","ProxyJump=none","-o","ConnectTimeout=12",
        "-o","ConnectionAttempts=1","-o","LogLevel=QUIET","--",host,"cat",REMOTE]
  try:
   response=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
       stderr=subprocess.DEVNULL,timeout=80,check=False)
  except Exception:raise Blocked("ORACLE_READ_AUTH_OR_CONNECT_FAILED") from None
  demand(response.returncode==0 and len(response.stdout)<=BYTES,
         "ORACLE_PRIVATE_READ_REFUSED_OR_INCOMPLETE")
  return response.stdout

def remote_object(client):
 try:return client.head_object(Bucket=BUCKET,Key=KEY)
 except Exception as error:
  value=getattr(error,"response",None)
  status=value.get("ResponseMetadata",{}).get("HTTPStatusCode") if type(value) is dict else None
  code=value.get("Error",{}).get("Code") if type(value) is dict else None
  if status==404 and code in ("404","NotFound","NoSuchKey"):return None
  raise Blocked("R2_EXACT_OBJECT_HEAD_UNKNOWN") from None

def verify_remote(client):
 try:
  head=client.head_object(Bucket=BUCKET,Key=KEY)
  demand(head.get("ContentLength")==BYTES,"R2_BYTES_MISMATCH")
  item=client.get_object(Bucket=BUCKET,Key=KEY)
  body=item["Body"];h=hashlib.sha256();size=0
  try:
   while True:
    chunk=body.read(1048576)
    if not chunk:break
    size+=len(chunk);demand(size<=BYTES,"R2_OVERSIZED")
    h.update(chunk)
  finally:body.close()
  demand(size==BYTES and h.hexdigest()==SHA,"R2_COMPLETE_SHA_MISMATCH")
 except Blocked:raise
 except Exception:raise Blocked("R2_PRIVATE_FULL_BYTE_READBACK_FAILED") from None
 return {"status":"FULL_SHA256_VERIFIED","sourceSha256":SHA,"bytes":BYTES}

def run(env,store,read_oracle=read_exact_oracle):
 demand(env.get("GITHUB_REPOSITORY")=="teslaeco/WORLDIFACT" and
        env.get("GITHUB_REF")=="refs/heads/main" and
        env.get("GITHUB_RUN_ATTEMPT")=="1","PRODUCTION_MAIN_FIRST_ATTEMPT_REQUIRED")
 demand(store.bucket==BUCKET,"WRONG_PRIVATE_R2_BUCKET")
 client=store.client
 if remote_object(client) is not None:
  receipt=verify_remote(client)
  receipt.update(state="OWNER_RAPPER_SOURCE_ALREADY_VERIFIED",r2Writes=0)
  return receipt
 raw=read_oracle(env)
 verify_source(raw)
 try:
  client.put_object(Bucket=BUCKET,Key=KEY,Body=raw,
    ContentType="application/zip",ContentLength=BYTES,
    Metadata={"sha256":SHA},IfNoneMatch="*")
 except Exception:
  raise Blocked("R2_PUT_UNKNOWN_NO_RETRY_READBACK_FIRST") from None
 receipt=verify_remote(client)
 receipt.update(state="OWNER_RAPPER_SOURCE_DURABLE_R2",
                r2Writes=1)
 return receipt

def main():
 try:
  from tools.runpod_worker.storage import S3Store
  result=run(os.environ,S3Store.from_env())
  result.update(paidGpuCalls=0,providerCalls=0,autoRetry=False)
  print(json.dumps(result,sort_keys=True))
 except Blocked as error:
  print(json.dumps({"state":"OWNER_RAPPER_SOURCE_TRANSFER_BLOCKED",
                    "reason":str(error),"paidGpuCalls":0,
                    "autoRetry":False},sort_keys=True))
  raise SystemExit(2)
 except Exception:
  print(json.dumps({"state":"OWNER_RAPPER_SOURCE_TRANSFER_UNCONFIRMED",
                    "paidGpuCalls":0,"autoRetry":False}))
  raise SystemExit(2)

if __name__=="__main__":main()
