"""Read-only diagnostic for an already-attempted H100 public publication.

No credentials, site mutation, supplier requests or paid provider inference.
Print only HTTP codes, media types, byte lengths and normalized public paths.
"""
from __future__ import annotations
import json
from pathlib import Path
import re
import urllib.request
import urllib.error

ROOT=Path(__file__).resolve().parents[2]
ORIGIN="https://worldifact.xodobrox.workers.dev"
MARKER=ROOT/"ops/RUNPOD_H100_PRINT_PUBLISH_20261017.json"

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        return None

opener=urllib.request.build_opener(NoRedirect())

def fetch(relative):
    assert relative.startswith("/") and re.fullmatch(r"[/A-Za-z0-9._-]{1,255}",relative), "INVALID_PATH"
    url=ORIGIN+relative
    request=urllib.request.Request(url,headers={"Cache-Control":"no-cache","User-Agent":"WORLDIFACT-public-release-diagnostic/1"},method="GET")
    try:
        with opener.open(request,timeout=20) as response:
            content=response.read(1024*1024+1) if not relative.endswith(".part-0000") else response.read(1024)
            result={"path":relative,"status":response.status,"mediaType":response.headers.get("content-type","").split(";")[0],
                "advertisedBytes":response.headers.get("content-length"),"sampledBytes":len(content),
                "redirected":response.geturl()!=url}
            if relative.endswith("manifest.json") and len(content)<1024*1024:
                try:
                    manifest=json.loads(content)
                    result.update({"manifestSchema":manifest.get("schemaVersion"),"gamePresent":bool(manifest.get("models",{}).get("game",{}).get("asset")),
                        "makeStatus":manifest.get("models",{}).get("make",{}).get("status"),
                        "views":len(manifest.get("renders",[]))})
                except (ValueError,TypeError):
                    result["manifestJson"]="INVALID"
            return result
    except urllib.error.HTTPError as err:
        return {"path":relative,"status":err.code,"error":"HTTP_ERROR","locationOriginOnly":False}
    except urllib.error.URLError as err:
        return {"path":relative,"status":None,"error":"NETWORK_UNAVAILABLE","reasonType":type(err.reason).__name__}
    except TimeoutError:
        return {"path":relative,"status":None,"error":"TIMEOUT"}

def main():
    marker=json.loads(MARKER.read_text())
    assert marker["qa"]["make"]["status"]=="REFUSED"
    glb=next(a for a in marker["assets"] if a["name"]=="outputs/game.glb")
    front=next(a for a in marker["assets"] if a["name"]=="outputs/pbr_front.png")
    root="/h100-print-experiment/"
    paths=["/","/models/",root,root+"index.html",root+"manifest.json",
        root+"experiment-viewer.js",root+"experiment-viewer.css",
        root+"assets/game-"+glb["sha256"]+".glb.part-0000",
        root+"assets/pbr_front-"+front["sha256"]+".png"]
    reports=[fetch(x) for x in paths]
    for report in reports:print(json.dumps(report,sort_keys=True))
    (ROOT/"h100-public-get-diagnostic.json").write_text(json.dumps({"source":"HTTP_GET_ONLY", "originalRun":39069183817,"reports":reports},indent=2)+"\n")

if __name__=="__main__":main()
