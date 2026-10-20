"""Prepare an isolated FAST Quality V2 source candidate from pinned Oracle FAST V1.

No production writes, secret access, network calls, GPU or model charges. Existing
FAST V1 source is immutable, because frozen Oracle recovery manifests depend on it.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/"tools"/"fast_preview"
FAST_BLOB="b350089e795e18d4b2e105cbd18a0a8f976ffa5c"
APPLY_BLOB="825f6877710169ae26f1a39ce3933232a1b3a574"
LIMIT=128*1024*1024


class UpgradeRefused(ValueError):
    pass


def git_blob(data:bytes)->str:
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()


def replacement(text,old,new):
    if text.count(old)!=1:
        raise UpgradeRefused("PINNED_V1_PATCH_CONTEXT_CHANGED")
    return text.replace(old,new)


def upgrade_source(legacy_fast:str,legacy_patch:str)->tuple[str,str]:
    fast=legacy_fast
    patch=legacy_patch
    fast=replacement(fast,"MAX_TRIANGLES = 300000",
        "# V2: no arbitrary triangle count. Trust renderer shape/resource validation.")
    fast=replacement(fast,"MAX_BYTES = 12 * 1024 * 1024",
        "MAX_BYTES = 128 * 1024 * 1024  # bounded transport, not a face target")
    fast=replacement(fast,
        "'Target at most 100000 triangles, simple UV/PBR materials and maps up to 2048 pixels. '",
        "'Choose true mesh resolution from geometric detail and silhouette, not a fixed 100k triangle target. '\n        'Keep folds, seams, gaps and layer separation as actual geometry where required. '\n        'Use source-supported UV/PBR resolutions; do not invent 8K detail by upscaling small images. '")
    fast=replacement(fast,
        "if type(count) is not int or not 1 <= count <= MAX_TRIANGLES or current['identity'][0] > MAX_BYTES:",
        "if type(count) is not int or count < 1 or current['identity'][0] > MAX_BYTES:")
    fast=replacement(fast,
        "    if len(scene.get('parts', [])) > 48 or len(scene.get('materials', [])) > 8:\n        raise ValueError('FAST draft needs a compact single-object scene.')",
        "    # Trusted Blender base scene/resource validator retains all safety checks.\n    # V2 does not reject valid geometry solely for having many parts/materials.")
    patch=replacement(patch,
        "if heads or not 1 <= triangles <= 300000 or len(objects) > 128:",
        "if heads or triangles < 1:")
    patch=replacement(patch,
        "        for image in bpy.data.images:\\n            width,height=image.size\\n            if width > 2048 or height > 2048:\\n                factor=2048/max(width,height)\\n                image.scale(max(1,round(width*factor)),max(1,round(height*factor)))\\n        bpy.context.scene['material_max_edge']=min(bpy.context.scene.get('material_max_edge',2048),2048)\\n",
        "        # No automatic 2K downscale. Respect source-aware PBR output limits.\\n")
    # Isolated policy version. Existing V1 remains untouched and unchanged in Oracle.
    fast=replacement(fast,"PROFILE = 'fast-draft-v1'","PROFILE = 'fast-quality-v2'")
    fast=replacement(fast,"FLAG = 'FROGE_FAST_DRAFT_V1'","FLAG = 'FROGE_FAST_QUALITY_V2'")
    fast=replacement(fast,"'This profile is for one simple object, NOT people, portraits, photo reconstruction or a full world. '",
        "'This preview profile is text-only; photographic character reconstruction still requires image-conditioned QUALITY GPU. '")
    fast=replacement(fast,"'FAST DRAFT: visual review and optional interchange exports were deferred.'",
        "'FAST QUALITY V2: visual review and interchange exports remain deferred.'")
    patch=replacement(patch,"report['fast_profile']='fast-draft-v1'",
        "report['fast_profile']='fast-quality-v2'")
    for title,data in (("fast_preview.py",fast),("apply.py",patch)):
        compile(data,title,"exec")
    return fast,patch


def stage(destination:Path):
    destination=Path(destination).resolve()
    if destination.exists() or SOURCE == destination or SOURCE in destination.parents:
        raise UpgradeRefused("ISOLATED_OUTPUT_REQUIRED")
    fast_raw=(SOURCE/"fast_preview.py").read_bytes()
    patch_raw=(SOURCE/"apply.py").read_bytes()
    if git_blob(fast_raw)!=FAST_BLOB or git_blob(patch_raw)!=APPLY_BLOB:
        raise UpgradeRefused("PINNED_V1_BYTES_CHANGED")
    fast,patch=upgrade_source(fast_raw.decode(),patch_raw.decode())
    destination.mkdir(parents=True)
    (destination/"fast_preview.py").write_text(fast)
    (destination/"apply.py").write_text(patch)
    evidence={"revision":"fast-quality-v2-source-only","installed":False,
        "paidGpuCalls":0,"oracleRestart":False,
        "sourceGitBlobs":{"fast_preview.py":FAST_BLOB,"apply.py":APPLY_BLOB},
        "candidateSha256":{k:hashlib.sha256(v.encode()).hexdigest()
            for k,v in (("fast_preview.py",fast),("apply.py",patch))},
        "triangleTarget":None,"maxTransportBytes":LIMIT,
        "referencePhotoMode":"QUALITY_ONLY"}
    (destination/"manifest.json").write_text(json.dumps(evidence,indent=2)+"\n")
    return evidence


if __name__=="__main__":
    import sys
    if len(sys.argv)!=2:
        raise SystemExit("Usage: python tools/fast_quality_v2/prepare.py NEW_EMPTY_DIRECTORY")
    print(json.dumps(stage(Path(sys.argv[1])),sort_keys=True))
