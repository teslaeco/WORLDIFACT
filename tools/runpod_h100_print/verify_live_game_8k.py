"""Verify actual public H100 8K GAME and eight render bytes without credentials.

This read-only script never deploys, writes R2, orders prints, or creates AI/GPU work.
It verifies that the full published asset byte streams match their SHA-256 manifest.
"""
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.request

ORIGIN = "https://worldifact.xodobrox.workers.dev"
PREFIX = "/h100-print-experiment/"
EXPECTED_GAME = "6b1a00fd87b189850d3f2e208ce946703a94087edac6a4bc98c50512fafce3a7"
EXPECTED_BYTES = 159786744
SHA = re.compile(r"[0-9a-f]{64}")
ASSET_PATH = re.compile(r"assets/(?:game|pbr_(?:front|side|back|three_quarter)|clay_(?:front|side|back|three_quarter))-[a-f0-9]{64}\.(?:png|glb)(?:\.part-[0-9]{4})?")
MIB = 1024 * 1024

def require(condition, code):
    if not condition:
        raise ValueError(code)

def get(relative, limit, expected_sha=None, expected_bytes=None, into=None):
    if relative != "" and not (relative in ("manifest.json","experiment-viewer.js","experiment-viewer.css") or ASSET_PATH.fullmatch(relative)):
        raise ValueError("UNEXPECTED_LIVE_ASSET_PATH")
    url = ORIGIN + PREFIX + relative
    start = time.monotonic()
    req = urllib.request.Request(url,headers={"Cache-Control":"no-cache","Accept-Encoding":"identity","User-Agent":"WORLDIFACT-Verification/1.0"})
    sha = hashlib.sha256()
    count = 0
    with urllib.request.urlopen(req,timeout=45) as response:
        require(response.status == 200 and response.geturl() == url, "LIVE_HTTP_OR_REDIRECT_CHANGED")
        require(response.headers.get("Content-Encoding") in (None,"identity"),"LIVE_ASSET_ENCODING_CHANGED")
        while True:
            chunk = response.read(min(MIB, limit - count + 1))
            if not chunk:
                break
            count += len(chunk)
            require(count <= limit, "LIVE_ASSET_TOO_LARGE")
            sha.update(chunk)
            if into is not None: into.extend(chunk)
    if expected_bytes is not None: require(count == expected_bytes,"LIVE_ASSET_SIZE_MISMATCH")
    if expected_sha is not None: require(sha.hexdigest() == expected_sha,"LIVE_ASSET_SHA_MISMATCH")
    print(json.dumps({"path":relative or "(index/)","bytes":count,"sha256":sha.hexdigest(),"verified":True,
                      "elapsedMs":int((time.monotonic()-start)*1000)}))
    return count,sha.hexdigest()

def part_asset(asset):
    require(isinstance(asset,dict),"ASSET_NOT_AN_OBJECT")
    require(type(asset.get("bytes")) is int and 1000 <= asset["bytes"] <= 300*MIB, "ASSET_LENGTH_INVALID")
    require(isinstance(asset.get("sha256"),str) and SHA.fullmatch(asset["sha256"]),"ASSET_SHA_INVALID")
    entries=asset.get("parts",[asset])
    require(type(entries) is list and 1 <= len(entries) <= 16,"ASSET_PART_COUNT_INVALID")
    total=0
    sha=hashlib.sha256()
    paths=[]
    for e in entries:
        name=e.get("path")
        require(isinstance(name,str) and ASSET_PATH.fullmatch(name),"ASSET_PATH_INVALID")
        require(type(e.get("bytes")) is int and 0<e["bytes"]<=20*MIB,"ASSET_PART_SIZE_INVALID")
        require(isinstance(e.get("sha256"),str) and SHA.fullmatch(e["sha256"]),"ASSET_PART_SHA_INVALID")
        require(name not in paths,"DUPLICATE_ASSET_PATH")
        paths.append(name)
        count=0
        url=ORIGIN+PREFIX+name
        request=urllib.request.Request(url,headers={"Cache-Control":"no-cache","Accept-Encoding":"identity","User-Agent":"WORLDIFACT-Verification/1.0"})
        part_sha=hashlib.sha256()
        with urllib.request.urlopen(request,timeout=45) as response:
            require(response.status==200 and response.geturl()==url,"ASSET_HTTP_OR_REDIRECT_CHANGED")
            require(response.headers.get("Content-Encoding") in (None,"identity"),"ASSET_ENCODING_CHANGED")
            while True:
                chunk=response.read(min(MIB,e["bytes"]-count+1))
                if not chunk:break
                count+=len(chunk)
                require(count<=e["bytes"],"ASSET_PART_LENGTH_EXCEEDED")
                sha.update(chunk)
                part_sha.update(chunk)
        require(count==e["bytes"],"ASSET_PART_LENGTH_MISMATCH")
        require(part_sha.hexdigest()==e["sha256"],"ASSET_PART_HASH_MISMATCH")
        total+=count
        print(json.dumps({"path":name,"bytes":count,"partHashVerified":True}))
    require(total==asset["bytes"] and sha.hexdigest()==asset["sha256"],"FULL_MODEL_HASH_CHANGED")
    return len(paths),total

def main():
    get("",1*MIB)
    for path in ("experiment-viewer.js","experiment-viewer.css"):
        get(path,200000)
    buf=bytearray()
    get("manifest.json",65536,into=buf)
    manifest=json.loads(buf)
    require(manifest.get("id")=="h100-print-20261017-v1", "EXPERIMENT_ID_CHANGED")
    require(manifest.get("models",{}).get("make",{}).get("status")=="REFUSED","MAKE_MUST_BE_REFUSED")
    require(all(x is False for x in manifest.get("approvals",{}).values()),"FALSE_PHYSICAL_APPROVAL_REQUIRED")
    game=manifest["models"]["game"]
    require(game.get("asset",{}).get("sha256")==EXPECTED_GAME and game["asset"].get("bytes")==EXPECTED_BYTES,
            "EXPECTED_8K_GAME_CHANGED")
    require(game.get("texture",{}).get("width")==8192 and game.get("texture",{}).get("height")==8192
            and game.get("texture",{}).get("sizeVerified") is True,"NATIVE_8K_ATLAS_NOT_VERIFIED")
    count=0
    parts,bytes_done=part_asset(game["asset"])
    count+=1
    views=manifest.get("renders")
    require(isinstance(views,list) and len(views)==4,"FOUR_RENDER_VIEWS_REQUIRED")
    for view in views:
        for style in ("pbr","clay"):
            a=view.get(style)
            require(type(a) is dict and a.get("bytes",0)<=16*MIB,"RENDER_INVALID")
            part_asset(a)
            count+=1
    require(count==9 and parts==8 and bytes_done==EXPECTED_BYTES,"PUBLIC_GAME_INCOMPLETE")
    print(json.dumps({"result":"H100_PUBLIC_8K_GAME_FULL_HASH_VERIFIED","assets":count,"gameParts":parts,
                      "gameBytes":bytes_done,"make":"REFUSED","supplierAccepted":False,"paidGeneration":0}))

if __name__=="__main__":
    try:main()
    except Exception as e:
        code=str(e) if isinstance(e,ValueError) and re.fullmatch(r"[A-Z0-9_]{1,100}",str(e)) else type(e).__name__
        print("PUBLIC_8K_VERIFICATION_FAILED:",code,file=sys.stderr)
        raise SystemExit(1)
