"""Owner-bound, fail-closed native MapAnything Apache Runpod Serverless worker.

Never accept arbitrary external URLs or user-selected weights. Never claim
print-ready or 8K from a geometry candidate. The GitHub operator is responsible
for endpoint resource price, min=0, max=1 and targeted cleanup.
"""
from __future__ import annotations
import hashlib,json,os,re,tempfile
from pathlib import Path

from source_contract import MODEL,prepare_archive,prepare_mask_bundle
from native_h100_mapanything import require_checkpoint,actual_local_gpu_infer,create_geometry_candidate
from storage import S3Store

SOURCE_SHA="80571d593471f06e52635f544b280c2a63e9c490213c2473050fa89742e15e42"
SOURCE_NAME="WORLDIFACT_RAPPER_4VIEWS_PRIVATE_READY_20261020.zip"
SOURCE_SIZE=5_190_569
MASK_SHA="fc2e5fcdd1af20439d2be6b5a72633c3669d13a4a916abc8a3fa7f498d9fc610"
MASK_NAME="WORLDIFACT_RAPPER_FOUR_MASKS_AI_QA_REVIEWED_20261020.zip"
MASK_SIZE=24_614
SOURCE_PREFIX="owner-sources/rapper-multiview/"+SOURCE_SHA+"/"
PINNED_APACHE_WEIGHTS_SHA="fa06c0fdccefc5048e072c85935d5789b1e36b307f3859033c17f9dcb9fd5201"
UUID=re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")

class Abort(RuntimeError):pass
def require(cond,msg):
    if not cond:raise Abort(msg)
def sha(data):return hashlib.sha256(data).hexdigest()

def verified_blob(store,key,expected,limit):
    raw=store.read(key,limit)
    require(raw is not None and len(raw)==limit and sha(raw)==expected,"PRIVATE_SOURCE_MISSING_OR_HASH_MISMATCH")
    return raw

def prepare_local_checkpoint(folder):
    """Immutable Apache 2.0 public model only; 4.91GB transfer on cold GPU."""
    from huggingface_hub import HfApi,snapshot_download
    folder=Path(folder)
    require(MODEL=="facebook/map-anything-apache","UNAPPROVED_MODEL_ID")
    info=HfApi().model_info(MODEL,files_metadata=False)
    revision=getattr(info,"sha","")
    require(re.fullmatch(r"[a-f0-9]{40}",revision) is not None,"UPSTREAM_MODEL_REVISION_UNKNOWN")
    folder.mkdir(parents=True,exist_ok=False)
    snapshot_download(repo_id=MODEL,revision=revision,local_dir=str(folder),
                      allow_patterns=["config.json","model.safetensors"],max_workers=2)
    files={}
    for name in ("config.json","model.safetensors"):
        obj=folder/name
        require(obj.is_file() and not obj.is_symlink(),"UPSTREAM_CHECKPOINT_FILES_MISSING")
        digest=hashlib.sha256()
        with obj.open("rb") as f:
            for block in iter(lambda:f.read(1024*1024),b""):digest.update(block)
        files[name]=digest.hexdigest()
    require(files["model.safetensors"]==PINNED_APACHE_WEIGHTS_SHA,"APACHE_WEIGHTS_HASH_MISMATCH")
    metadata={"model":MODEL,"license":"Apache-2.0","revision":revision,"files":files,
              "source":"HF_OFFICIAL_APACHE_COMMERCIAL"}
    (folder/".worldifact-checkpoint.json").write_text(json.dumps(metadata))
    return require_checkpoint(folder)

def accept(input):
    require(type(input) is dict and
            set(input)=={"operation","operationId","sourceSha256","maskSha256","maxModeledGpuUsd"},
            "UNEXPECTED_GPU_JOB_INPUT")
    require(input["operation"]=="WORLDIFACT_NATIVE_RAPPER_4VIEWS_V1" and
            isinstance(input["operationId"],str) and UUID.fullmatch(input["operationId"]) is not None
            and input["sourceSha256"]==SOURCE_SHA and input["maskSha256"]==MASK_SHA
            and type(input["maxModeledGpuUsd"]) in (int,float) and
            0 < input["maxModeledGpuUsd"] <= 6,
            "GPU_OWNER_SCOPE_INVALID")
    return input

def run_once(input,store,model_stage=prepare_local_checkpoint,inference=actual_local_gpu_infer):
    data=accept(input)
    require(os.environ.get("WORLDIFACT_NATIVE_H100_ENABLE")=="OWNER_EXPLICIT_ENABLE",
            "PAID_GPU_JOB_NOT_ENABLED")
    require(os.environ.get("WORLDIFACT_GPU_LICENSES_APPROVED")=="true",
            "COMMERCIAL_DEPENDENCY_LICENSE_NOT_APPROVED")
    operation=data["operationId"]
    prefix="jobs/owner-native-rapper-v1/"+operation+"/"
    claim={"operation":"OWNER_RAPPER_NATIVE_GPU_ONE_SHOT","sourceSha256":SOURCE_SHA,
           "maskSha256":MASK_SHA,"maxModeledGpuUsd":data["maxModeledGpuUsd"],"noPaidRetry":True}
    # Rejection for missing/invalid source must occur BEFORE irreversible GPU job claim.
    original=verified_blob(store,SOURCE_PREFIX+SOURCE_NAME,SOURCE_SHA,SOURCE_SIZE)
    masked=verified_blob(store,SOURCE_PREFIX+MASK_NAME,MASK_SHA,MASK_SIZE)
    source=prepare_archive(original,expected_sha256=SOURCE_SHA)
    masks=prepare_mask_bundle(source,masked)
    if not store.create_json(prefix+"gpu-claim.json",claim):raise Abort("GPU_DISPATCH_ALREADY_CLAIMED_NO_RETRY")
    with tempfile.TemporaryDirectory(prefix="worldifact-rapper-native-") as root:
        folder=Path(root)
        model=folder/"model"
        model_stage(model)
        sources=folder/"sources";sources.mkdir()
        image_paths=[]
        for view in source.views:
            p=sources/view.name
            p.write_bytes(view.pixels)
            image_paths.append(p)
        predictions=inference(image_paths,model)
        output=folder/"results"
        report=create_geometry_candidate(source,masks,predictions,output)
        require(report["geometry"]=="GAME_CANDIDATE_NEEDS_VISUAL_QA" and
                report["make"]=="NOT_VALIDATED_NOT_PRINT_READY" and
                report["pbr"]=="NOT_GENERATED","UNEXPECTED_OUTPUT_CLAIMS")
        files=("candidate_game_geometry.glb","multiview_points.ply","receipt.json")
        for filename in files:
            p=output/filename
            require(p.is_file() and p.stat().st_size>100,"OUTPUT_MISSING")
            store.put_file(prefix+"outputs/"+filename,p,
                           "model/gltf-binary" if filename.endswith(".glb") else
                           "application/json" if filename.endswith(".json") else "application/octet-stream")
        return {"status":"NATIVE_GPU_GEOMETRY_CANDIDATE_PERSISTED",
                "operationId":operation,"sourceSha256":SOURCE_SHA,
                "artifacts":list(files),"gpuModel":MODEL,
                "viewCount":4,"pbr8K":"NOT_GENERATED",
                "make":"NOT_VALIDATED_NOT_PRINT_READY","visualAccepted":False}

def handler(job):
    try:
        value=job.get("input") if type(job) is dict else None
        require(value is not None,"MISSING_JOB_INPUT")
        return run_once(value,S3Store.from_env())
    except Abort as err:
        return {"status":"NO_GO","reason":str(err) if re.fullmatch(r"[A-Z0-9_]{4,120}",str(err)) else "EXECUTION_BLOCKED",
                "noRetry":True,"modelGenerated":False}
    except Exception:
        return {"status":"UNKNOWN_OR_FAILED_NO_AUTOMATIC_RETRY",
                "noRetry":True,"modelGenerated":False}

if __name__=="__main__":
    import runpod
    runpod.serverless.start({"handler":handler})
