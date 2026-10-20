"""Fast owner-GPU pipeline preprocessor: candidate silhouettes, NOT approval.

Deterministic CPU segmentation for neutral-background synthetic turnarounds.
Reject photographs/complex backgrounds; SAM2 and human/automated mask QA
are separate commercial-safe stages. Always emits reviewedForeground=False.
"""
from __future__ import annotations
import hashlib
import io
import json
import zipfile
import numpy as np
from PIL import Image
from source_contract import SourceReceipt, Refused, require, digest, VIEWS


def candidate_masks(source: SourceReceipt, *, background_max_variation=15,
                    foreground_difference=21) -> bytes:
    import cv2
    require(source.source_kind == "GENERATED_SYNTHETIC_UNCALIBRATED" and
            len(source.views)==4, "SYNTHETIC_FOUR_VIEW_INPUT_REQUIRED")
    buffer = io.BytesIO()
    result = []
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED, compresslevel=8) as archive:
        for frame in source.views:
            with Image.open(io.BytesIO(frame.pixels)) as image:
                rgb = np.asarray(image.convert("RGB"),dtype=np.int16)
            h,w = rgb.shape[:2]
            samples = np.concatenate((
                rgb[:24,:24].reshape(-1,3),rgb[-24:,:24].reshape(-1,3),
                rgb[:24,-24:].reshape(-1,3),rgb[-24:,-24:].reshape(-1,3)),axis=0)
            background = np.median(samples,axis=0)
            require(np.quantile(np.max(abs(samples-background),axis=1),.95)
                    <=background_max_variation, "BACKGROUND_NOT_NEUTRAL_OR_UNIFORM")
            foreground = (np.max(abs(rgb-background),axis=2)>foreground_difference).astype("uint8")
            foreground = cv2.morphologyEx(foreground,cv2.MORPH_CLOSE,
                                           np.ones((3,3),dtype=np.uint8))
            count,labels,stats,_ = cv2.connectedComponentsWithStats(foreground,8)
            require(count>=2, "NO_FOREGROUND_COMPONENTS")
            label = 1 + int(np.argmax(stats[1:,cv2.CC_STAT_AREA]))
            mask = (labels==label).astype("uint8")
            coverage = float(mask.mean())
            require(.02 < coverage < .95,"DRAFT_MASK_COVERAGE_INVALID")
            encoded=io.BytesIO()
            Image.fromarray(mask*255,mode="L").save(encoded,format="PNG")
            data=encoded.getvalue()
            name=frame.view+"_mask.png"
            archive.writestr(name,data)
            bbox = stats[label,:4].tolist()
            result.append({"view":frame.view,"name":name,"sha256":digest(data),
                           "coverage":round(coverage,5),"boundingBox":bbox})
        archive.writestr("manifest.json",json.dumps({
            "project":"WORLDIFACT","sourceSha256":source.archive_sha256,
            "reviewedForeground":False,
            "status":"AUTOMATED_MASK_DRAFT_REQUIRES_QA",
            "masks":result,
        },separators=(",",":")))
    return buffer.getvalue()


def main():
    import argparse
    from pathlib import Path
    from source_contract import prepare_archive
    parser=argparse.ArgumentParser()
    parser.add_argument("--source-zip",required=True)
    parser.add_argument("--sha256",required=True)
    parser.add_argument("--out",required=True)
    args=parser.parse_args()
    source=prepare_archive(Path(args.source_zip).read_bytes(),expected_sha256=args.sha256)
    out=Path(args.out)
    require(not out.exists() and not out.is_symlink(),"OUTPUT_ALREADY_EXISTS")
    data=candidate_masks(source)
    with out.open("xb") as handle:handle.write(data)
    print(json.dumps({"status":"DRAFT_MASKS_REQUIRE_QA",
                      "sourceSha256":source.archive_sha256,
                      "maskSha256":digest(data),
                      "bytes":len(data)}))


if __name__=="__main__":
    main()
