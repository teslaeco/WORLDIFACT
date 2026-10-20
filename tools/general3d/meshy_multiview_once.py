"""One owner-scoped Meshy 7.1 4-view/8K task, R2 receipts and durable GAME outputs.

Manual GitHub Actions workflow_dispatch only. Exactly one paid POST; never
retry after ambiguous ACK. No Runpod GPU, no public assets, no customer billing,
no MAKE/printability claim. Source archive must already be privately staged.
"""
from __future__ import annotations
import argparse
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"tools"/"runpod_worker"))
from storage import S3Store, validate_glb
from multiview_provider_contract import PrivateImage,prepare_meshy,build_meshy_payload,MultiViewAdmissionError
from meshy_multiview_gateway import MeshyGateway,MeshyError

SHA=re.compile(r"[a-f0-9]{64}")
RUN_ID=re.compile(r"[0-9]{4,20}")
PREFIX="owner-sources/rapper-multiview/"
CONFIRMATION="ONE-MESHY-7.1-4VIEW-8K-MAX40CREDITS"
ARCHIVE_LIMIT=24_000_000
VIEW_NAMES=("front","three_quarter","right","back")
PBR_NAMES=("base_color","metallic","normal","roughness")


class Refused(RuntimeError):
    pass


def need(value,code):
    if not value:raise Refused(code)


def read_source_archive(store,key,expected_sha):
    need(isinstance(key,str) and key.startswith(PREFIX) and ".." not in key and len(key)<200 and key.endswith(".zip"),"PRIVATE_SOURCE_KEY_NOT_ALLOWLISTED")
    need(isinstance(expected_sha,str) and SHA.fullmatch(expected_sha),"EXPECTED_ARCHIVE_SHA_INVALID")
    raw=store.read(key,ARCHIVE_LIMIT)
    need(raw is not None and hashlib.sha256(raw).hexdigest()==expected_sha,"PRIVATE_ARCHIVE_FULL_BYTES_SHA_MISMATCH")
    return raw


def decode_four_views(raw):
    """Never accept invented camera poses, directory traversal, bombs or missing angles."""
    need(isinstance(raw,bytes) and len(raw)<=ARCHIVE_LIMIT,"INVALID_ARCHIVE")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            files=archive.infolist()
            need(len(files)<=8 and len(files)==len(set(f.filename for f in files)),"ARCHIVE_FILE_COUNT_OR_DUPLICATION")
            need(all("/" not in f.filename and "\\" not in f.filename and
                     not f.filename.startswith(".") and not f.is_dir() for f in files),"ARCHIVE_PATH_INVALID")
            need(sum(f.file_size for f in files)<45_000_000,"ARCHIVE_EXPANSION_LIMIT")
            need(archive.testzip() is None,"ARCHIVE_CRC_FAILED")
            manifest=json.loads(archive.read("manifest.json"))
            need(manifest.get("project")=="WORLDIFACT" and manifest.get("variant")=="RAPPER_MULTI_VIEW","ARCHIVE_MANIFEST_MISMATCH")
            records=manifest.get("views",[])
            need(type(records) is list and len(records)==4,"FOUR_VIEW_MANIFEST_REQUIRED")
            byrole={r["view"]:r for r in records if type(r) is dict and type(r.get("view")) is str}
            need(len(byrole)==4 and set(byrole)==set(VIEW_NAMES),"FOUR_UNIQUE_VIEW_ROLES_REQUIRED")
            result=[]
            for view in VIEW_NAMES:
                info=byrole[view];name=view+".png"
                need(info.get("name")==name and name in archive.namelist(),"ORIGINAL_CROP_NOT_FOUND")
                data=archive.read(name)
                need(info.get("sha256")==hashlib.sha256(data).hexdigest(),"REFERENCE_VIEW_FULL_HASH_MISMATCH")
                result.append(PrivateImage(data,"image/png",view))
            # image content/dimensions are verified by the shared Meshy contract
            return result
    except Refused:raise
    except (zipfile.BadZipFile,ValueError,KeyError,TypeError,RuntimeError):
        raise Refused("ARCHIVE_STRUCTURE_INVALID") from None


def accept_env(env):
    need(env.get("GITHUB_REPOSITORY")=="teslaeco/WORLDIFACT" and
         env.get("GITHUB_REF")=="refs/heads/main" and env.get("GITHUB_RUN_ATTEMPT")=="1",
         "TRUSTED_MAIN_ONLY")
    need(env.get("MESHY_CONFIRMATION")==CONFIRMATION,"EXPLICIT_FORTY_CREDIT_CONFIRMATION_REQUIRED")
    need(RUN_ID.fullmatch(env.get("GITHUB_RUN_ID","")) is not None,"RUN_ID_INVALID")
    need(SHA.fullmatch(env.get("MESHY_ARCHIVE_SHA256","")) is not None,"SOURCE_SHA_REQUIRED")
    need(env.get("MESHY_MAX_CREDITS")=="40","MAX_CREDITS_INVALID")
    need(len(env.get("MESHY_API_KEY",""))>=12,"MESHY_API_KEY_REQUIRED")
    return {"runId":env["GITHUB_RUN_ID"],"sha256":env["MESHY_ARCHIVE_SHA256"],
            "sourceKey":env.get("MESHY_ARCHIVE_KEY","")}


def asset_candidates(result):
    model=result.get("model_urls")
    need(type(model) is dict and isinstance(model.get("glb"),str),"MESHY_GLB_NOT_RETURNED")
    textures=result.get("texture_urls")
    need(type(textures) is list and textures and type(textures[0]) is dict,"MESHY_PBR_NOT_RETURNED")
    mapping={"model.glb":model["glb"]}
    for fmt in ("fbx","obj","3mf"):
        if isinstance(model.get(fmt),str):mapping["model."+fmt]=model[fmt]
    for kind in PBR_NAMES:
        if isinstance(textures[0].get(kind),str):mapping["texture_"+kind+".png"]=textures[0][kind]
    return mapping


def persist_outputs(gateway,store,prefix,result):
    files=asset_candidates(result)
    receipts={}
    texture_sizes={}
    with tempfile.TemporaryDirectory(prefix="worldifact-meshy-") as directory:
        for filename,url in files.items():
            path=Path(directory)/filename
            gateway.download_to(url,path)
            if filename=="model.glb":validate_glb(path)
            if filename.endswith(".png"):
                from PIL import Image
                with Image.open(path) as im:
                    im.verify()
                with Image.open(path) as im:
                    texture_sizes[filename]=list(im.size)
            mime="image/png" if filename.endswith(".png") else "application/octet-stream"
            receipts[filename]=store.put_file(prefix+"assets/"+filename,path,mime)
    complete=(all(("texture_"+kind+".png") in receipts for kind in PBR_NAMES) and
              texture_sizes.get("texture_base_color.png")==[8192,8192])
    return {"files":receipts,"texturePixels":texture_sizes,
            "status":"GAME_OUTPUT_RECORDED_NEEDS_VISUAL_QA" if complete else "GAME_ASSET_QA_INCOMPLETE",
            "makeStatus":"NOT_VALIDATED_NOT_PRINT_READY",
            "publicModelUrl":None}


def run_once(store,gateway,identity,*,clock=time.monotonic,sleep=time.sleep,max_poll_seconds=1200):
    archive=read_source_archive(store,identity["sourceKey"],identity["sha256"])
    images=decode_four_views(archive)
    prepared=prepare_meshy(images)
    need(prepared.credits_estimate==40 and len(images)==4,"MULTIVIEW_COST_OR_REFERENCE_COUNT_CHANGED")
    need(gateway.balance()>=40,"INSUFFICIENT_PROVIDER_CREDITS_NO_SPEND")
    key="owner-jobs/meshy71/"+identity["sha256"]+"/"
    # Claim is global per exact private source SHA. It is written BEFORE paid API POST.
    claim={"state":"PAID_SUBMISSION_CLAIMED","runId":identity["runId"],
           "sourceSha256":identity["sha256"],"maxProviderCredits":40,
           "paidRetriesAllowed":0,"publicAssets":False}
    need(store.create_json(key+"one-shot-claim.json",claim),"PAID_ATTEMPT_EXISTS_RECONCILE_NO_RETRY")
    task_id=gateway.submit_once(build_meshy_payload(prepared,images))
    need(store.create_json(key+"task-receipt.json",{"id":task_id,"stage":"PROVIDER_ACCEPTED",
        "geometry":"Ultra 2k","textures":"8k","makeStatus":"NOT_VALIDATED"}),
        "PROVIDER_ACK_PERSISTENCE_UNKNOWN_NO_RETRY")
    stop=clock()+max_poll_seconds
    while clock()<stop:
        task=gateway.task(task_id)
        status=task["status"]
        if status=="SUCCEEDED":
            charged=task.get("consumed_credits")
            need(type(charged) is int and charged<=40,"PROVIDER_CREDIT_COST_DIFFERS_REVIEW")
            payload=persist_outputs(gateway,store,key,task)
            manifest={"provider":"Meshy","model":"meshy-7.1","taskId":task_id,
                      "creditsCharged":charged,"sourceSha256":identity["sha256"],**payload}
            need(store.create_json(key+"game-manifest.json",manifest),"GAME_MANIFEST_ALREADY_EXISTS_RECONCILE")
            return manifest
        if status in ("FAILED","CANCELED"):
            store.create_json(key+"terminal-state.json",{"taskId":task_id,"status":status,
               "creditsReported":task.get("consumed_credits"),"paidRetry":False})
            raise Refused("PROVIDER_TERMINAL_FAILURE_NO_AUTO_PAID_RETRY")
        sleep(10)
    store.create_json(key+"poll-timeout.json",{"taskId":task_id,"status":"UNKNOWN_GET_ONLY_RECOVERY",
                                             "paidRetriesAllowed":0})
    raise Refused("PROVIDER_STILL_RUNNING_NO_NEW_PAID_POST")


def main():
    try:
        identity=accept_env(os.environ)
        result=run_once(S3Store.from_env(),MeshyGateway(os.environ["MESHY_API_KEY"]),identity)
        print(json.dumps({"status":result["status"],"makeStatus":result["makeStatus"],
                          "artifacts":len(result["files"]),"creditsCharged":result["creditsCharged"],
                          "job":"COMPLETED_NO_RUNPOD_GPU"},sort_keys=True))
    except (Refused,MeshyError,MultiViewAdmissionError) as exc:
        print(json.dumps({"status":"BLOCKED_OR_REQUIRES_RECONCILIATION",
                          "reason":str(exc)[:100],"noAutomaticPaidRetry":True},sort_keys=True))
        raise SystemExit(2)


if __name__=="__main__":
    main()
