# CODEX / WORLDIFACT H100 V2 — source fidelity, durable outputs and full formats

Status: **DO NOT TRIGGER PAID GPU UNTIL THE UPDATED PRIVATE SOURCE AND PERSISTENCE GATES ARE VERIFIED**. Owner authorizes paid trials, but not wasteful retries, idle GPU or unbounded accidental provider spending.

## Grounded evidence and corrected reference

- Prior genuine H100 GAME completed and persisted: 159,786,744-byte GLB SHA256 6b1a00fd87b189850d3f2e208ce946703a94087edac6a4bc98c50512fafce3a7; 925,468 triangles; two 8192x8192 PBR atlases; 8 authentic PBR/clay renders. Cleanup occurred after successful worker completion and durable checkpoint recording. It is incorrect to call that model lost.
- Original automated MAKE export refused VOXEL_COMPONENT_TRACKING_LIMIT, so the full package was never completed. Valid OBJ, FBX and BLEND delivery for the newly corrected version is not established.
- The source changed on 2026-10-18: 1448x1086 RGBA PNG, 3,201,424 bytes, SHA256 **ef78fd74dc8a0974afe280bf89194afbe21694a040363e08596296ee008e9dbe**, with the owner's small foot correction. Previous owner attachment SHA256 b52beedf50e56235e0728ef48c5e3a032fc7914d117f09a7f416fffb89985d77 MUST NOT silently substitute this new file. Different bytes do not alone prove pixels changed, so compare decoded arrays when both are present.
- The old TRELLIS.2 engine is image-only and uses a single front crop as conditioning, while the Astra plan is review criteria rather than direct mesh conditioning. 8K atlas dimensions and a high triangle count do not prove 8K detail or four-view fidelity.
- [Parameter Golf PR #2076](https://github.com/openai/parameter-golf/pull/2076) was excluded after cocohearts pointed out non-normalized probability and inconsistent scored-byte denominator, not merely missing logs. Prior pod removal also prevented recovery of complete original training evidence. [Audit #2146](https://github.com/openai/parameter-golf/pull/2146) confirms exclusion. Apply source-of-truth metrics, strict verification and durable evidence.

## P0 — CPU first, security before cost

1. Audit WORLDIFACT main, historical paid receipts, RunPod and R2 scope, relevant PRs/CI; keep old v1 artifacts immutable. Inventory only presence of required secret NAMES RUNPOD_API_KEY, ARTIFACT_ACCESS_KEY_ID, ARTIFACT_SECRET_ACCESS_KEY, ARTIFACT_BUCKET, ARTIFACT_S3_ENDPOINT and region. Never expose secret values. Prove provider authentication by read-only API GET, not by existence of workflow YAML.
2. Move the new full reference PNG and all four labeled views privately into owner-scoped R2, with SHA256 and byte count, no public GitHub commits containing the original image. Create new job ID, scope and immutable manifest; preserve the old image/mask/source and original H100.
3. Recover existing source.blend and GAME from private storage. Export ACTUAL OBJ/MTL/textures, FBX and BLEND via audited CPU Blender rather than paying for inference to change only the container format. Reimport all formats and prove nonflat geometry, part count, UV/texture handling, correct scale and expected original GAME SHA. A derivative is not a recovered original.
4. Implement durable state progression: SOURCE_PINNED -> ENGINE_DECODER_SAVED -> ORIGINAL_GLB_SAVED -> GAME_SAVED -> BLEND_SAVED -> RENDERS_8_SAVED -> QA_SAVED -> MAKE_COMPLETE_OR_REFUSED -> REMOTE_HEAD_AND_IMMUTABLE_RECEIPTS -> GPU_RELEASED -> INDEPENDENT_FULL_BYTE_HASHES -> HUMAN_QA. Keep partial work on any failure. Use read-only persistence_gate.py as a contract.
5. Never use a successful CI check, provider completion JSON or 8K texture size as evidence of model fidelity. Record full cost, wall time, GPU active time, true source hashes and exact file URLs/byte hashes.
6. GPU cleanup is scoped and bounded. Ensure immutable artifact acknowledgements before claiming completion, but DO NOT keep H100 idle during human review/downloads. Any timeout/ambiguous paid POST means no automatic retry; durable partial status and provider cleanup still required.

## P1 — real visual improvement; not blind GPU

1. Perform four-view silhouette/landmark/material QA on new image. Particular acceptance criteria: changed foot, complete fingers/feet and eyes, asymmetric blue/green armor vs exposed realistic mechanical internals, coherent joints and cables. Compare actual clay renders; mark unseen sides INFERRED.
2. Design genuinely four-view-conditioned architecture or structured Blender part reconstruction. A four-view collage passed into a single front-crop pipeline is not multiview training or conditioning. Verify licensing for all neural models, weights, custom rasterizer, DINOv3, textures and production use.
3. Use a short, structured Astra Ultrafast review only when it contributes to geometry decisions. Report actual tokens and tier; max_output_tokens is a cap, not a target and wasting tokens does not improve 3D.
4. Only after security/preflight pass, execute ONE independently reviewed on-demand H100 GPU 80 GB trial, selecting an actually available hardware pool and current price from RunPod. Verify SM90 and CUDA on the allocated hardware. Reserve a finite per-attempt time/cost budget despite the user's broad cost consent; do not keep an always-on Pod.
5. Persist raw decoder, GLB, BLEND, 8 PBR/clay camera views and exact QA before ending the worker. Verify all remote HEAD and immutable per-file ACK receipts. Independently stream and hash full bytes after cleanup. Any unknown GET/HEAD or missing export means NO-GO, never empty success.

## P2 — complete GAME / separate MAKE

- GAME: genuine original high-quality GLB with embedded 8192px materials; FBX; OBJ plus MTL and PBR images; native BLEND; complete deterministic manifest; smaller mobile LOD separately labeled.
- MAKE: separate STL/3MF/GLB/BLEND only after closure/component accounting, actual 2.5mm wall and 1.6mm feature assessment for 200mm PLA, true intended 0.5mm gaps, supports and slicer. Never print a geometrically open input as accepted.
- Source comparison: inspect PBR AND clay front, profiles and rear. Request human acceptance of similarity; preserve unfavorable views. Full commercial and asset-license review.
- Public WORLDIFACT deployment only via protecting composition/CI and full public GET/hash verification, preserving existing auth, credits, portal routes and billing. Supplier quote is distinct from a placed order.

## Codex tasks and gate results

1. New reference: received in chat, SHA VERIFIED; transfer to private R2 NOT VERIFIED.
2. Reference-driven geometry and persistence: implementation/testing IN PROGRESS.
3. Paid Astra + H100 new version: NOT STARTED, cannot truthfully claim regenerated v2.
4. MAKE restoration and slicer: BLOCKED pending real closed geometry.
5. Publish full verified exports: BLOCKED pending finished files.

Implementation request: create scoped PR(s), run CPU tests and CI, verify provider secret-presence and fresh inventory without revealing secrets, then execute one paid job ONLY after all preflight gates pass. Update docs/CONTEST_STATUS.md at each checkpoint. Provide exact hardware/real cost/elapsed, all model hashes and public/private artifacts. If any gate is UNKNOWN, stop the paid stage and report it; do not silently relabel old results.
