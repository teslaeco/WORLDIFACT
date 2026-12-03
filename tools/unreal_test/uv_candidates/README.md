# Unpublished UV repair candidates

This directory preserves the exact executed repair/checking source and recorded
evidence. **No candidate GLB, Blender file, texture or image is published or
committed here.** Existing gallery URLs, original models and their hashes remain
unchanged. The overall status is `candidate_pending_visual_and_engine_review`.

| Candidate | Collapsed sampled UV triangles | Geometry evidence | Visual limit |
| --- | ---: | --- | --- |
| Studio monitor | 55 → 0 | All 57,686 triangles preserve expanded position/normal/material, healthy UV, nodes and image bytes; 165 attribute clones isolate seams | Matched render pair is pixel-identical; no visible-improvement claim. Editable BLEND normal deviation max 0.001650691 remains unaccepted. |
| Lighthouse | 1,988 → 22 | 1,966 text-cap triangles repaired, original 76,788 triangles and non-UV attributes preserved | Narrow independent visual pass for text-cap banding only; 22 nanometric bevel slivers remain. |
| Viewing binoculars | 2,080 → 26 | 2,054 text-cap triangles repaired, original 148,808 triangles and non-UV attributes preserved | Narrow independent visual pass for text-cap banding only; 26 nanometric bevel slivers remain. |
| Linen curtain | 12,264 → 0 | All 999,884 triangles preserve expanded position/normal/material; 6,672 attribute seam splits; images and healthy UV unchanged | The macro change is subtle and confined to the side strip; visible improvement remains unaccepted. |

`uv-independent-review/REVIEW.md` explains the separate full-GLB decoder and the
actual reviewed before/after renders. It does not turn a numerical repair into
photorealistic acceptance. Unreal import, tangent generation and engine shading
remain untested for all four candidates. No paid GPU was started by integration.

## Reproduction boundaries

The original scripts retain the task-workspace layout so their hashes still
match recorded evidence. Some run Blender or write candidates at module entry;
do not import or execute them against an existing output directory. Reproduce
only in a new disposable workspace with separate copies of the documented
source inputs. The integration step only copied bytes, parsed JSON and compiled
Python syntax; it did not rerun or modify geometry.

- Monitor `build_candidate.py` and `verify_candidate.py` accept explicit source
  and output paths; see their README for the pinned source digest and known
  editable-master limitation.
- Coastal repair accepts `--catalog-root`, `--details` and `--out`. Expose the
  existing audited decoder with
  `PYTHONPATH=tools/unreal_test/glb_preflight` when running it from the repository.
  Use the original diagnostic
  `tools/unreal_test/glb_preflight/collapsed-uv-details.json`. Output must be
  outside the source catalog. Preserve the recorded new-output safeguards.
- Curtain and comparison/render scripts require the documented sibling asset
  directories. Stage those layouts in a new workspace rather than changing the
  published models or running directly inside this evidence directory.
- Independent comparison accepts `--workspace` and an exclusive `--output`.
  Its workspace layout is described in the independent review README.
- Run without Python `-O`; several proof checks intentionally use assertions.
  These scripts are evidence/reproduction tools, not generic untrusted-upload
  parsers or an automatically approved production repair service.

`integration-receipt.json` hashes the exact copied sources and reports. The
private downloadable candidate archives retain the Blender/GLB/render files;
their archive receipts are included where supplied. Internal staging paths in
original reports describe the executed run and do not become public web routes.
