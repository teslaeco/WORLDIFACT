# H100 V2 — Private source VERIFIED, candidate multiview engines NOT QUALIFIED
**Audit date:** 2026-10-18

## Actual, non-mocked source milestone

The owner already uploaded the correct reference ZIP to the existing Oracle VM and received `STAGED_PRIVATE_VM`. The one-hour owner-only R2 PUT was accepted. **Independent, second-stage verification** [GitHub Production run 39150111543](https://github.com/teslaeco/WORLDIFACT/actions/runs/39150111543) now completed with success marker **`WORLDIFACT_V2_R2_FULL_BYTE_VERIFIED_10552952_NO_GPU`**.

Verified private object:
- Bucket: `worldifact-artifacts` (private)
- Key: `owner-sources/h100-v2/4aeae715881d51b3df297a5e54b47aaa318b1ecc54bed986cd9322c08921965e/WORLDIFACT_H100_V2_THREE_REFERENCES_PRIVATE_ONLY.zip`
- Bytes: **10,552,952**
- SHA-256: `4aeae715881d51b3df297a5e54b47aaa318b1ecc54bed986cd9322c08921965e`
- Original graphic includes updated foot; exactly three owner reference graphics and four candidate crops.

This proves the *source bytes* are durable, not that a new 3D output has been generated.

## Current engine mismatch

The installed review code `tools/runpod_worker/engine.py` calls `self.pipeline.run(image, ...)` and marks Astra's plan as **review criteria, not geometry conditioning**. It consumes a single front image. Upstream [Microsoft TRELLIS.2 PR #104](https://github.com/microsoft/TRELLIS.2/pull/104) adds experimental multi-image conditioning, but remains **OPEN, unmerged**, with at least one report of shape distortion. Do not run this as a commercial approved full-reference pipeline until its code/weights/image and licenses, input-view consumption and actual geometry test are qualified.

## Alternative engines evaluated — not approved to deploy

1. **Stability AI ReLi3D**: Official [model and usage](https://github.com/Stability-AI/ReLi3D) requires multiple RGBA images and corresponding camera transforms. [Pretrained model](https://huggingface.co/StabilityLabs/ReLi3D) has a published **18.9 GB** checkpoint (SHA256 from publisher: `8fb55ad0d4624c886b42a61a89b0ab69156d1a9eb8edd1ffcd9cc6ed154e5c17`). Stable AI Community Licence permits qualifying limited commercial use under its conditions; organisation/affiliate annual revenue may require Enterprise authorization. **Critical dependency blocker:** official [requirements.txt](https://github.com/Stability-AI/ReLi3D/blob/main/requirements.txt) imports `NVlabs/nvdiffrast`. Its [NVIDIA Source Code License §3.3](https://github.com/NVlabs/nvdiffrast/blob/main/LICENSE.txt) restricts ordinary downstream use to **noncommercial research/evaluation**. It must be replaced with a qualified implementation or separately licensed for WORLDIFACT's production commercialization; a model card's own license does not override the dependency license. The source images have no verified alpha separation or physical calibration, so ReLi3D cannot yet be passed this pack as valid camera observations.
2. **Meta MapAnything Apache**: official [source](https://github.com/facebookresearch/map-anything) and published [Apache licensed weights](https://huggingface.co/facebook/map-anything-apache) support multi-image metric scene/pose/depth reconstruction. Might serve as a *camera geometry preprocessor* but **not proven** to produce a detailed, production-quality hard-surface robot, and the owner's collage-derived, inconsistent synthetic perspectives are not calibrated ground truth. Do not relabel its point cloud or coarse surface as a detailed GAME asset.
3. **Hunyuan3D-2.1**: [License](https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1/blob/main/LICENSE) explicitly excludes EU/UK/South Korea territory. Not a usable workaround for WORLDIFACT EU commercial release absent separate permission.

## P0 readiness and test contract

- New `tools/oracle_h100_bridge/v2_engine_readiness.py` and `tests/test_h100_v2_engine_readiness.py` require: real pinned code and weight hashes, source archive hash, four distinct input-view hashes from *runtime consumption* (not prompt text), verified masks/camera poses, allowed commercial model and dependency licenses, a real four-view smoke and geometric QC, no existing orphan GPU, one immutable job ID, no automatic paid retry and explicit owner permission.
- Pure tests are **synthetic security checks**, not an actual H100 inference. Neither these flags nor the R2 object should be treated as GPU readiness proof.
- Inputs have only pixel-preserving crop candidates. Mask edges and camera transformations must be reviewed prior to GPU activation. Pose estimation on generative multi-view pictures must be validated, not guessed.
- Require a validated, finite GPU spend/time quote before creating the one ephemeral RunPod H100. Persist every exported GLB/FBX/OBJ/BLEND/PBR artifact, exact geometry and license receipts before cleanup, then independent R2 full byte validation and user visual QA. MAKE requires a separate slicer and topology pass, not just 8K textures.

## Milestone table

| Gate | Verdict |
| --- | --- |
| Oracle actual installed durable runtime | **VERIFIED** |
| Correct 10.55 MB V2 archive on Oracle VM | **VERIFIED** |
| Entire archive uploaded to private R2; second independent SHA256 | **VERIFIED** |
| Single-front TRELLIS fidelity | **FAILED FOR V2 REQUIREMENTS** |
| Licensed, installed and geometry-tested four-view reconstruction | **BLOCKED** |
| Corrected alpha segmentation and camera calibration | **BLOCKED** |
| Paid GPT-6 Astra V2 request | **NOT EXECUTED** |
| Paid RunPod H100 V2 request | **NOT EXECUTED** |
| New 8K V2 GLB / FBX / OBJ / BLEND | **NOT GENERATED** |
| Production WORLDIFACT V2 publication | **NOT DEPLOYED** |

**Decision: NO-GO for paid V2 engine inference until the remaining two blockers have actual proof.** Preserve old V1, user credit ledger and Oracle worker. Do not start H100 while source/camera and licenses are unresolved.
