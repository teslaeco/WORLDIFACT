"""LOCAL ONLY: prepare three owner graphics for a *future* true multiview H100 job.

Never uploads, calls Astra, changes a RunPod endpoint, or logs source pixels.
The four-view owner PNG is canonical geometry input. Cinematic and presentation
images are guidance, not extra independent camera observations.
"""
from __future__ import annotations
import argparse, hashlib, io, json, zipfile
from pathlib import Path
from PIL import Image

SOURCES = {
    "orthographic": ("ef78fd74dc8a0974afe280bf89194afbe21694a040363e08596296ee008e9dbe",3201424,(1448,1086)),
    "cinematic": ("657011c6c2a330c88b6155a953c4b901981faed6c0f2f241885cc6739ac33c58",2354436,(1122,1402)),
    "turnaround": ("6f207ba5cbd3d18c851a102a55864b34489b5809ee6a05a875885c937a180436",2561739,(1672,941)),
}
PANELS = {
    "front":(0,0,465,1086),
    "right_exposed_profile":(465,0,709,1086),
    "left_armored_profile":(709,0,949,1086),
    "back":(949,0,1448,1086)
}
class Rejected(ValueError):pass
def require(ok,reason):
    if not ok:raise Rejected(reason)
def sha(raw):return hashlib.sha256(raw).hexdigest()

def check_image(path,role):
    require(role in SOURCES,"INVALID_REFERENCE_ROLE")
    p=Path(path)
    require(p.is_file() and not p.is_symlink() and 1000<=p.stat().st_size<8*1024**2,
            "REFERENCE_FILE_INVALID")
    raw=p.read_bytes();digest,nbytes,size=SOURCES[role]
    require(len(raw)==nbytes and sha(raw)==digest,"REFERENCE_BYTES_CHANGED")
    with Image.open(io.BytesIO(raw)) as image:
        require(image.format=="PNG" and image.size==size,"REFERENCE_FORMAT_CHANGED")
        image.verify()
    with Image.open(io.BytesIO(raw)) as image:
        if role=="orthographic":
            require(image.mode=="RGBA" and image.getchannel("A").getextrema()==(255,255),
                    "FOREGROUND_MASK_NOT_PROVEN")
    return raw

def bundle(reference,cinematic,turnaround,destination):
    dest=Path(destination)
    require(not dest.exists(),"DESTINATION_ALREADY_EXISTS")
    src={role:check_image(path,role) for role,path in
         (("orthographic",reference),("cinematic",cinematic),("turnaround",turnaround))}
    files={"sources/"+key+".png":value for key,value in src.items()}
    with Image.open(io.BytesIO(src["orthographic"])) as img:
        for name,rectangle in PANELS.items():
            with io.BytesIO() as buf:
                img.crop(rectangle).save(buf,format="PNG",compress_level=6)
                files["views/"+name+".png"]=buf.getvalue()
    manifest={
        "schemaVersion":1,"subject":"ONE_ROBOT_THREE_REFERENCE_IMAGES",
        "canonicalSha256":SOURCES["orthographic"][0],
        "roleTruth":{"orthographic":"GEOMETRY_AUTHORITY","cinematic":"MATERIAL_GUIDANCE_ONLY",
                     "turnaround":"RENDERED_COMPARISON_NOT_CALIBRATED_CAMERA"},
        "views":{name:{"rectanglePx":list(box),"calibration":"NOT_VERIFIED",
                       "segmentation":"NOT_VERIFIED"} for name,box in PANELS.items()},
        "assets":[{"name":name,"bytes":len(body),"sha256":sha(body)}
                  for name,body in sorted(files.items())],
        "gate":{"sourceHash":"PASS","fourViewPixels":"PASS","masks":"BLOCKED",
                "R2PrivateSource":"BLOCKED","commercialWeights":"UNKNOWN",
                "actualMultiviewConditioning":"BLOCKED","paidDispatch":"BLOCKED"},
        "game":"NOT_GENERATED","make":"NOT_GENERATED",
        "note":"Private package. Do not commit images or tokens to public GitHub."
    }
    with zipfile.ZipFile(dest,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name,body in sorted(files.items()):z.writestr(name,body)
        z.writestr("manifest.json",json.dumps(manifest,sort_keys=True,indent=2)+"\n")
    with zipfile.ZipFile(dest) as z:
        require(set(z.namelist())==set(files)|{"manifest.json"},"BAD_ZIP_MEMBERS")
        for item in manifest["assets"]:
            require(sha(z.read(item["name"]))==item["sha256"],"PACKAGE_READBACK_FAILED")
    return manifest

def verify_multiview_admission(manifest,proof):
    """Fail-closed proof contract, *not* an inference or RunPod dispatcher."""
    require(type(manifest) is dict and manifest.get("canonicalSha256")==SOURCES["orthographic"][0],
            "CANONICAL_SOURCE_CHANGED")
    require(type(proof) is dict,"MISSING_ENGINE_PROOF")
    require(proof.get("licensedForCommercialUse") is True,"ENGINE_LICENSE_UNVERIFIED")
    require(proof.get("conditioningMode")=="TRUE_MULTIVIEW_4","FRONTAL_ONLY_PIPELINE_REJECTED")
    view_hashes={a["name"]:a["sha256"] for a in manifest["assets"]
                 if a["name"].startswith("views/")}
    require(len(view_hashes)==4 and proof.get("consumedViewHashes")==view_hashes,
            "FOUR_VIEW_CONSUMPTION_NOT_PROVEN")
    require(proof.get("backgroundMasksVerified") is True and
            proof.get("cameraCorrespondenceReviewed") is True,"MASKS_OR_CAMERAS_UNVERIFIED")
    require(proof.get("ownerR2SourceReadback") is True,"SOURCE_NOT_DURABLE")
    require(proof.get("noAutomaticPaidRetry") is True and
            proof.get("idleGpuCountBeforeRun")==0,"PAID_ADMISSION_UNSAFE")
    return True

def main():
    a=argparse.ArgumentParser()
    a.add_argument("--orthographic",type=Path,required=True)
    a.add_argument("--cinematic",type=Path,required=True)
    a.add_argument("--turnaround",type=Path,required=True)
    a.add_argument("--output",type=Path,required=True)
    v=a.parse_args()
    m=bundle(v.orthographic,v.cinematic,v.turnaround,v.output)
    print(json.dumps({"result":"PRIVATE_REFERENCES_VERIFIED","assets":len(m["assets"]),
                      "paidCalls":0,"modelCreated":False,"next":"PRIVATE_TRANSFER_AND_TRUE_MULTIVIEW_ENGINE"}))
if __name__=="__main__":main()
