"""Self-hosted four-image GPU geometry prototype: MapAnything Apache -> Open3D.

This uses our GPU, our checkpoints, our four owner inputs and no hosted 3D API.
It creates a COLORED GEOMETRY CANDIDATE, not a validated PBR/8K/MAKE asset.
No network download-on-request. Production container and checkpoint SHA must be
reviewed separately before a billed Runpod launch.
"""
from __future__ import annotations
import hashlib
import io
import json
import math
import os
import re
import tempfile
from pathlib import Path
from source_contract import VIEWS, MODEL, SourceReceipt, Refused, require

BUNDLE_PROOF = ".worldifact-checkpoint.json"
SHA = re.compile(r"[a-f0-9]{64}")
REVISION = re.compile(r"[a-f0-9]{40}")
MAX_SAMPLES_PER_VIEW = 30000


def require_checkpoint(local_dir: Path):
    """Fail closed: only locally pre-staged Apache checkpoint, immutable hashes."""
    require(local_dir.is_dir() and not local_dir.is_symlink(), "LOCAL_MODEL_BUNDLE_REQUIRED")
    try:
        data = json.loads((local_dir / BUNDLE_PROOF).read_text(encoding="utf-8"))
        require(data.get("model") == MODEL and data.get("license") == "Apache-2.0",
                "COMMERCIAL_MODEL_IDENTITY_UNVERIFIED")
        require(REVISION.fullmatch(data.get("revision", "")) is not None,
                "PINNED_MODEL_REVISION_REQUIRED")
        files = data.get("files")
        require(type(files) is dict and 1 <= len(files) <= 1000, "MODEL_FILE_HASH_LIST_REQUIRED")
        for rel, expected in files.items():
            require(isinstance(rel,str) and rel and not rel.startswith("/")
                    and all(x not in ("",".","..") for x in Path(rel).parts)
                    and re.fullmatch(r"[A-Za-z0-9_.\-/]+",rel)
                    and isinstance(expected,str) and SHA.fullmatch(expected),
                    "MODEL_FILE_PROOF_INVALID")
            path = local_dir / rel
            require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(local_dir.resolve()),
                    "MODEL_PATH_ESCAPE")
            digest = hashlib.sha256()
            with path.open("rb") as f:
                for chunk in iter(lambda:f.read(1024 * 1024),b""):
                    digest.update(chunk)
            require(digest.hexdigest() == expected, "MODEL_CHECKPOINT_HASH_MISMATCH")
        return {"model":MODEL,"license":"Apache-2.0","revision":data["revision"]}
    except (OSError, ValueError, TypeError):
        raise Refused("MODEL_BUNDLE_UNVERIFIED") from None


def convert_predictions(source: SourceReceipt, masks, predictions, *, min_points_per_view=256):
    """Require FOUR actually consumed camera-conditioned outputs, fuse only verified subject pixels."""
    import numpy as np
    from PIL import Image
    require(len(predictions) == len(source.views) == len(masks) == 4,
            "TRUE_FOUR_VIEW_GPU_OUTPUT_REQUIRED")
    all_points, all_colors, evidence = [], [], []
    for image, reviewed_mask, pred in zip(source.views, masks, predictions):
        require(image.view == reviewed_mask.view and type(pred) is dict,
                "VIEW_ORDER_CHANGED")
        def array(key):
            tensor = pred.get(key)
            if tensor is None:
                raise Refused("MISSING_GPU_OUTPUT_" + key.upper())
            if hasattr(tensor,"detach"):
                tensor = tensor.detach().float().cpu().numpy()
            value = np.asarray(tensor)
            if value.ndim >= 3 and value.shape[0] == 1:
                value = value[0]
            return value
        xyz = array("pts3d")
        confidence = array("conf")
        valid = array("mask")
        if valid.ndim == 3 and valid.shape[-1] == 1:
            valid = valid[:,:,0]
        if confidence.ndim == 3 and confidence.shape[-1] == 1:
            confidence = confidence[:,:,0]
        require(xyz.ndim == 3 and xyz.shape[-1] == 3 and
                confidence.shape == xyz.shape[:2] and valid.shape == xyz.shape[:2],
                "PREDICTED_POINTS_OR_MASK_SHAPE_INVALID")
        h,w = xyz.shape[:2]
        require(64 <= h <= 2048 and 64 <= w <= 2048,"GPU_OUTPUT_RESOLUTION_INVALID")
        with Image.open(io.BytesIO(reviewed_mask.pixels)) as seg:
            fg = np.asarray(seg.convert("L").resize((w,h),Image.Resampling.NEAREST)) >= 200
        with Image.open(io.BytesIO(image.pixels)) as ref:
            rgb = np.asarray(ref.convert("RGB").resize((w,h),Image.Resampling.BILINEAR))
        allowed = fg & (valid > 0) & np.isfinite(confidence) & np.isfinite(xyz).all(axis=2)
        require(int(allowed.sum()) >= min_points_per_view,"INSUFFICIENT_FOREGROUND_GEOMETRY_" + image.view.upper())
        quality = confidence[allowed]
        threshold = np.quantile(quality, .15)
        allowed &= (confidence >= threshold)
        coords = xyz[allowed].astype(np.float64)
        colors = (rgb[allowed].astype(np.float64)/255.0).clip(0,1)
        require(len(coords) >= min_points_per_view,"LOW_CONFIDENCE_VIEW_"+image.view.upper())
        if len(coords) > MAX_SAMPLES_PER_VIEW:
            # Deterministic bounded sampling; does not fabricate geometry.
            indices = np.linspace(0,len(coords)-1,MAX_SAMPLES_PER_VIEW,dtype=np.int64)
            coords,colors = coords[indices],colors[indices]
        all_points.append(coords)
        all_colors.append(colors)
        evidence.append({"view":image.view,"sourceSha256":image.sha256,
                         "maskSha256":reviewed_mask.sha256,
                         "acceptedPoints":int(len(coords))})
    points = np.concatenate(all_points,axis=0)
    colors = np.concatenate(all_colors,axis=0)
    span = np.ptp(points,axis=0)
    require(np.isfinite(points).all() and np.min(span) > 0.00001
            and max(span)/min(span) < 100,"MULTIVIEW_3D_EXTENT_DEGENERATE")
    return points,colors,evidence


def actual_local_gpu_infer(image_paths, model_dir: Path):
    """Load MapAnything's official *Apache* weights from local disk; no download."""
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    import torch
    from mapanything.models import MapAnything
    from mapanything.utils.image import load_images
    require(torch.cuda.is_available(), "NATIVE_CUDA_REQUIRED")
    capability = torch.cuda.get_device_capability(0)
    memory_gib = torch.cuda.get_device_properties(0).total_memory / (1024 ** 3)
    require(capability >= (8,0) and memory_gib >= 68,
            "NATIVE_A100_OR_H100_80GB_GPU_REQUIRED")
    model = MapAnything.from_pretrained(str(model_dir)).to("cuda")
    model.eval()
    views = load_images([str(x) for x in image_paths])
    require(len(views) == 4,"MAPANYTHING_PREPROCESS_DROPPED_VIEW")
    with torch.inference_mode():
        result = model.infer(views, memory_efficient_inference=True,
                             use_amp=True,amp_dtype="bf16",apply_mask=True,
                             mask_edges=True,apply_confidence_mask=True,
                             confidence_percentile=10,use_multiview_confidence=True)
    require(len(result) == 4,"MAPANYTHING_DID_NOT_CONSUME_FOUR_VIEWS")
    return result


def create_geometry_candidate(source: SourceReceipt, masks, result, output_dir: Path):
    """Export 4-view fused PLY + mesh-preview GLB; mark NOT 8K / NOT PRINT READY."""
    import numpy as np
    import open3d as o3d
    import trimesh
    points,colors,views = convert_predictions(source,masks,result)
    require(not output_dir.exists(),"OUTPUT_DIRECTORY_ALREADY_EXISTS")
    output_dir.mkdir(parents=True)
    pc=o3d.geometry.PointCloud()
    pc.points=o3d.utility.Vector3dVector(points)
    pc.colors=o3d.utility.Vector3dVector(colors)
    pc,ids=pc.remove_statistical_outlier(nb_neighbors=16,std_ratio=2.0)
    require(len(pc.points)>1000,"MULTIVIEW_POINT_CLOUD_TOO_SPARSE")
    pc.estimate_normals(search_param=o3d.geometry.KDTreeSearchParamHybrid(
        radius=max(pc.get_max_bound()-pc.get_min_bound())*.025,max_nn=25))
    require(o3d.io.write_point_cloud(str(output_dir/"multiview_points.ply"),pc),
            "CANDIDATE_POINT_CLOUD_EXPORT_FAILED")
    pc.orient_normals_consistent_tangent_plane(15)
    mesh,density=o3d.geometry.TriangleMesh.create_from_point_cloud_poisson(
        pc,depth=8,scale=1.1,linear_fit=False)
    require(len(mesh.vertices)>1000 and len(mesh.triangles)>1000,
            "POISSON_CANDIDATE_EMPTY")
    vals=np.asarray(density)
    mesh.remove_vertices_by_mask(vals < np.quantile(vals,0.05))
    raw_mesh=trimesh.Trimesh(vertices=np.asarray(mesh.vertices),
                            faces=np.asarray(mesh.triangles),process=False)
    require(len(raw_mesh.faces)>1000,"CANDIDATE_MESH_EMPTY_AFTER_FILTER")
    glb=output_dir/"candidate_game_geometry.glb"
    raw_mesh.export(glb)
    artifacts={}
    for filename in ("multiview_points.ply","candidate_game_geometry.glb"):
        path=output_dir/filename
        artifacts[filename]={"bytes":path.stat().st_size,
                             "sha256":hashlib.sha256(path.read_bytes()).hexdigest()}
    report={"pipeline":"WORLDIFACT_NATIVE_H100_MAPANYTHING_APACHE_V0",
            "sourceSha256":source.archive_sha256,
            "model":MODEL,"viewCount":4,"viewEvidence":views,
            "totalPoints":int(len(pc.points)),
            "geometry":"GAME_CANDIDATE_NEEDS_VISUAL_QA",
            "textures8K":"NOT_BAKED",
            "pbr":"NOT_GENERATED",
            "make":"NOT_VALIDATED_NOT_PRINT_READY",
            "cloudStorage":"LOCAL_ONLY_NOT_PERSISTED",
            "artifacts":artifacts}
    (output_dir/"receipt.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    return report


def main():
    """Manual, explicitly gated native GPU prototype. NEVER invoked by web users."""
    import argparse
    from source_contract import prepare_archive,prepare_mask_bundle
    parser=argparse.ArgumentParser()
    parser.add_argument("--source-zip",required=True)
    parser.add_argument("--source-sha256",required=True)
    parser.add_argument("--mask-zip",required=True)
    parser.add_argument("--local-model-dir",required=True)
    parser.add_argument("--output-dir",required=True)
    args=parser.parse_args()
    require(os.environ.get("WORLDIFACT_NATIVE_H100_ENABLE")=="OWNER_EXPLICIT_ENABLE",
            "OWNER_GPU_APPROVAL_REQUIRED")
    source=prepare_archive(Path(args.source_zip).read_bytes(),expected_sha256=args.source_sha256)
    masks=prepare_mask_bundle(source,Path(args.mask_zip).read_bytes())
    model=Path(args.local_model_dir)
    require_checkpoint(model)
    with tempfile.TemporaryDirectory(prefix="worldifact-native-mv-") as temp:
        paths=[]
        for image in source.views:
            path=Path(temp)/image.name
            path.write_bytes(image.pixels)
            paths.append(path)
        result=actual_local_gpu_infer(paths,model)
        summary=create_geometry_candidate(source,masks,result,Path(args.output_dir))
        print(json.dumps({"status":summary["geometry"],"sourcesConsumed":4,
                          "pbr":summary["pbr"],"make":summary["make"]},sort_keys=True))


if __name__=="__main__":
    main()
