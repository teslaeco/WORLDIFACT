# WORLDIFACT Native Multi-View Engine — owner GPU, NO Meshy API

Date: 2026-10-20. Status: **CPU IMPLEMENTED / GPU INFERENCE NOT RUN / PRODUCTION NOT DEPLOYED**.

## Product decision

WORLDIFACT is a self-hosted GPU competitor to Meshy, not a Meshy customer. The former Meshy 7.1 one-shot API path in PR #412 was a wrong product direction. The protected workflow `.github/workflows/meshy-multiview-8k-once.yml` must NOT have workflow_dispatch, Production secrets or a billable provider job. Historical source adapters are archived for offline reference; they are not selectable in production.

## Technology candidates — real commercial licensing

| Role | Candidate | License and input reality | Stage |
| --- | --- | --- | --- |
| Multi-view geometry/camera/depth | [Meta MapAnything Apache](https://github.com/facebookresearch/map-anything) with **facebook/map-anything-apache** weights | Code + specifically `-apache` weights Apache-2.0. Accepts multiple image views. Never use the default CC-BY-NC weights in commercial WORLDIFACT. | Native 4-view inference prototype |
| Foreground masks | [Meta SAM 2](https://github.com/facebookresearch/sam2) | SAM 2 code and checkpoints Apache-2.0. Require reviewed per-view masks before paying for GPU. | Planned install and output QA |
| Dense model prior / higher-fidelity shape | [VAST TripoSG](https://github.com/VAST-AI-Research/TripoSG) | MIT code and weights. Image-to-shape uses **one image**, so never relabel as direct 4-view reconstruction. Possible starting mesh for later 4-view optimisation. | Evaluation only |
| Multi-view mesh fusion | [Open3D](https://www.open3d.org/docs/latest/tutorial/geometry/surface_reconstruction.html) Poisson + [trimesh](https://github.com/mikedh/trimesh) | MIT; produces a geometry **candidate**. Four masked MapAnything outputs contribute actual 3D points. No automatic print-readiness. | Prototype |
| GAME production | Existing Blender (local GPU/CPU) | Needs reviewed UV unwrap, baked 8192² color/normal/roughness/metal/occlusion and validated GLB, FBX and BLEND. An 8K empty canvas is not 8K texture detail. | Not yet implemented for native V2 |
| MAKE production | Blender + geometry/slicer validation | Supplier-specific 200 mm wall thickness, gaps, watertightness, stable base, correct physical scale. STL/3MF requires independent acceptance. | BLOCKED |

**Excluded for now:** TRELLIS.2 is the existing single-image production engine, kept unchanged as fallback. Unmerged experimental multi-image TRELLIS.2 PR #104 is not a commercial release. Old TRELLIS v1 includes `nvdiffrast` in its reference installation, requiring separate dependency license resolution. ReLi3D uses a noncommercially restricted dependency. Hunyuan3D-2.1 territory restrictions may exclude EU use. Do not silently install any of these into paid production.

## Actual reference custody

The owner-supplied rapper 4-view ZIP was inspected in local conversation runtime; its exact identity:

- Private file: `WORLDIFACT_RAPPER_4VIEWS_PRIVATE_READY_20261020.zip`
- Bytes: **5,190,569**
- SHA-256: `80571d593471f06e52635f544b280c2a63e9c490213c2473050fa89742e15e42`
- Four distinct image crops `front.png`, `three_quarter.png`, `right.png`, `back.png`, each 768×1024 PNG, with individual hashes in `manifest.json`.
- Crop sheet depicts **synthetic uncalibrated views**, not four calibrated physical photographs.
- NOT CONFIRMED in private Cloudflare R2. This pack is DIFFERENT from 10,552,952-byte H100 V2 robot source previously R2-verified.
- No approved segmentation mask archive yet. Authentic multi-view geometry must not claim silhouette consistency or fabrication readiness without this.
- Source files must stay in private storage. Never copy original photos into public Git commits or build logs.

## What the new code genuinely does

- `tools/native_multiview/source_contract.py` verifies source archive full SHA, safe ZIP paths, CRC, exactly four unique image views and embedded image hashes/dimensions.
- The same module verifies a **separate SHA-bound, owner-reviewed** PNG foreground mask archive, matched to each original image and with meaningful foreground coverage. `tools/native_multiview/segment_foreground_draft.py` now builds fast four-view silhouette drafts locally with pinned OpenCV, neutral-background tests and immutable output hashes; it always writes `reviewedForeground=false` until separately checked.
- `tools/native_multiview/native_h100_mapanything.py` is a **local GPU executable prototype**. It enforces `WORLDIFACT_NATIVE_H100_ENABLE=OWNER_EXPLICIT_ENABLE`, an **H100 SM90** CUDA device and a locally staged, exact-file-hashed **Apache-2.0** MapAnything checkpoint; `HF_HUB_OFFLINE=1` prevents network model downloads at request time.
- The GPU step uses the **four actual image inputs** to compute four sets of dense 3D points; it cross-checks predicted shapes, matches only reviewed mask foreground, bounds the point budget and reconstructs a coloured point cloud and Open3D Poisson mesh candidate.
- Candidate artifacts: `multiview_points.ply`, `candidate_game_geometry.glb`, `receipt.json`. `receipt.json` explicitly says `GAME_CANDIDATE_NEEDS_VISUAL_QA`, `NOT_BAKED` for 8K, `NOT_GENERATED` for PBR, `NOT_VALIDATED_NOT_PRINT_READY` for MAKE, and `LOCAL_ONLY_NOT_PERSISTED`. **Do not publish these as final assets.**
- The native prototype currently is **NOT wired to production Runpod dispatch or customer-facing generator**. A separate reviewed GPU image, checkpoint hashes, segmentation, bounded one-time H100 job, protected private-R2 persistence and actual GPU smoke test remain mandatory.

## Adaptive owned-GPU choice (20 Oct 2026 update)

WORLDIFACT also has real earlier A100 runtime evidence: [Runpod owner qualification 38964818698](https://github.com/teslaeco/WORLDIFACT/actions/runs/38964818698) measured **351.954 seconds** of native TRELLIS.2 on A100-SXM4-80GB; this was a **single-image** generation, not a real four-view MapAnything test. [Separate L4/A100/H100 trials](THREE_GPU_EPHEMERAL_QUALIFICATION_20261016.md) were procedural GLBs, not neural reconstruction.

New `tools/native_multiview/gpu_selector.py` selects a **proposed** GPU from a fresh authenticated price catalog, rather than a fictional fixed price: L4 24 GB for masks/lightweight previews, A100 80 GB for four-view geometry if priced/qualified, H100 80 GB when A100 is unavailable or heavy requirements demand it. Native MapAnything no longer hardcodes SM90 H100; it admits compute capability 8.0+ and at least 68 GiB GPU RAM to permit A100 80 GB. L4 must not be selected for 4-view inference without separately measured VRAM proof.

All results are `QUOTED_NO_PROVIDER_WRITE` and have no ability to start GPUs. Estimated cost includes 5 minutes startup/cleanup but is **not a bill cap**. Protected operator release must still confirm GPU tier, weight checksum, exact owner source bytes, mask QA, immutable image, protected limits, independent cleanup, and an actual owner-specific paid dispatch. PBR 4K/8K is still missing from this native pipeline.

## GPU readiness and commercial gates

1. Build a separate digest-pinned Runpod image with CUDA SM90, tested MapAnything Apache checkpoint, Open3D, Blender and optionally SAM2. Audit all package and checkpoint licenses before using for EU B2B work. Do not install models on every user request.
2. Inspect foreground masks and their source-to-mask manifests. Reject low-consistency views; never invent camera poses for synthetic images.
3. Stage the exact private ZIP and mask ZIP to private R2, independently GET/hash; prepare one owner-scoped job UUID and immutable image digest.
4. Ask for/verify a concrete estimated **USD GPU cap** (not Meshy credits), real H100 availability and idle cleanup; one-shot paid dispatch after the cap is accepted. Do not infer cost from green Actions tests.
5. On H100, run four-view reconstruction, store private raw point cloud/GLB, intrinsic/pose QA and immutable receipts. Visually review each of four silhouettes and footwear/neck/chain consistency.
6. Add higher-fidelity mesh refinement + 8K UV/PBR bake on our own GPU and Blender, compare image and geometry quality against a Meshy benchmark only as **external reference**, never by its paid API.
7. Build independent MAKE 200mm geometry: watertight; resin >=0.8mm, WJP >=1.0mm, preferred >=1.5mm where feasible; min static gaps 0.2mm and moving gaps 0.5mm; validate material and print path. Obtain vendor file-based real quote; no order/payment without owner approval.

## Gate summary

| Gate | State |
| --- | --- |
| Hosted Meshy billable workflow | DISABLED BY CODE CHANGE (pending merge) |
| Original rapper four-view local archive SHA | VERIFIED LOCAL |
| Source/mask CPU contracts and mocked reconstruction | IMPLEMENTED / pending final CI |
| Automated local segmentation draft (not approved) | IMPLEMENTED / pending final CI |
| Apache license identity | VERIFIED upstream, runtime bundle NOT VERIFIED |
| Private R2 archive+mask readback | NOT VERIFIED |
| MapAnything inference on actual Runpod H100 | NOT RUN |
| High-resolution mesh, PBR 8K, QA | NOT GENERATED |
| Print-ready MAKE / B2B order | NOT READY / NOT ORDERED |
| Production generator switch | NOT DEPLOYED |

This milestone corrects architecture without charging any external 3D provider, reserving H100 or altering the existing production worker.
