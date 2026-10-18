"""No-credential GET-only diagnostic for published H100 experiment.

Never log response content or any secret. A failed public GET is not retried
as a deployment or paid inference. This is a bounded read-only probe.
"""
import hashlib
import json
from pathlib import PurePosixPath
import time
import urllib.error
import urllib.request

ORIGIN = "https://worldifact.xodobrox.workers.dev"
PREFIX = "/h100-print-experiment/"
FILES = ["", "index.html", "manifest.json", "experiment-viewer.js", "experiment-viewer.css"]
TIMEOUT = 20
MAX_PROBE = 65536


def fetch(path, max_bytes=MAX_PROBE, headers=None):
    url = ORIGIN + PREFIX + path
    start = time.monotonic()
    request = urllib.request.Request(url, headers={"User-Agent": "WORLDIFACT-Verification/1.0",
                                                    "Accept-Encoding": "identity", **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            result = {
                "path": path or "(index/)",
                "status": response.status,
                "redirected": response.geturl() != url,
                "contentType": response.headers.get("Content-Type", "")[:80],
                "contentLengthHeader": response.headers.get("Content-Length", "")[:30],
                "contentEncoding": response.headers.get("Content-Encoding", "")[:30],
                "contentRange": response.headers.get("Content-Range", "")[:90],
                "elapsedMs": int((time.monotonic() - start) * 1000)
            }
            data = response.read(max_bytes + 1)
            result["readBytes"] = len(data)
            result["truncatedProbe"] = len(data) > max_bytes
            if not result["truncatedProbe"]:
                result["sha256Read"] = hashlib.sha256(data).hexdigest()
            return result, data if not result["truncatedProbe"] else None
    except urllib.error.HTTPError as e:
        return {"path":path,"httpError":e.code,"elapsedMs":int((time.monotonic()-start)*1000)}, None
    except Exception as e:
        return {"path":path,"errorType":type(e).__name__,"elapsedMs":int((time.monotonic()-start)*1000)}, None


def main():
    records=[]
    for path in FILES:
        info,data=fetch(path)
        records.append(info)
        if path=="manifest.json" and data:
            try:
                manifest=json.loads(data)
                entries=[]
                for obj in (manifest.get("models",{}).get("game",{}).get("asset"),):
                    if obj: entries.extend(obj.get("parts",[obj]))
                for render in manifest.get("renders",[]):
                    for style in ("pbr","clay"):
                        r=render.get(style)
                        if r: entries.extend(r.get("parts",[r]))
                paths=[]
                for part in entries:
                    p=part.get("path","")
                    if isinstance(p,str) and p.startswith("assets/") and all(x not in p for x in ("..","?","#")):
                        paths.append(p)
                for path in paths[:40]:
                    i,_=fetch(path,1024,{"Range":"bytes=0-1023"})
                    records.append(i)
                records.append({"manifestGameParts":len(entries),
                                "testedPartPaths":len(paths[:40]),
                                "manifestMakeStatus":manifest.get("models",{}).get("make",{}).get("status","MISSING")})
            except Exception as e:
                records.append({"manifestParseError":type(e).__name__})
    print(json.dumps({"probe":"H100_PUBLISHED_GET_READONLY","records":records},ensure_ascii=False))
    errors=[r for r in records if r.get("httpError") or r.get("errorType") or r.get("redirected")
            or (r.get("status") not in (200,206) and "status" in r)]
    if errors:
        raise SystemExit("LIVE_ASSET_GET_FAILED")
    if not any(x.get("manifestGameParts",0)>0 for x in records):
        raise SystemExit("LIVE_MANIFEST_MISSING")
if __name__=="__main__":
    main()
