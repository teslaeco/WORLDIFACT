# H100 V2 — Three exact owner graphics, one robot (2026-10-18)

## Completed P0
**No new paid 3D inference was run.** New tools/runpod_h100_print/v2_reference_bundle.py verifies three exact owner PNGs by bytes, SHA-256, dimensions, decoded format and alpha, extracts four geometry-reference view candidates, and creates an immutable locally validated seven-image private ZIP. It does not upload sources, start GPU, call Astra, publish a model, or modify billing. Tests reject stale source bytes, missing views, front-only conditioning, unknown licenses and unsafe paid retry.

Source roles:
- Geometry authority: corrected-foot original four views, 1448x1086 RGBA, 3,201,424 bytes, SHA256 ef78fd74dc8a0974afe280bf89194afbe21694a040363e08596296ee008e9dbe
- Cinematic color/material guidance: 1122x1402 PNG, 2,354,436 bytes, SHA256 657011c6c2a330c88b6155a953c4b901981faed6c0f2f241885cc6739ac33c58
- Secondary generated turnaround/details, **not calibrated cameras**: 1672x941 PNG, 2,561,739 bytes, SHA256 6f207ba5cbd3d18c851a102a55864b34489b5809ee6a05a875885c937a180436

These are **three visual references to one robot**, not three different finished 3D objects. Never commit source pixels or private credentials to this public repo. The derived crop candidates are not segmentation masks and have no calibrated camera poses.

## Why not blindly dispatch H100?

The former H100 GAME was genuinely saved, but an image-only TRELLIS.2 run conditioned on the front crop, not all four independently. The 8192x8192 PBR atlas size and 925,468 triangles do not measure visual fidelity. The MAKE export refused due to VOXEL_COMPONENT_TRACKING_LIMIT. New V2 geometry and valid manufacturing formats do not exist yet.

Multiview research candidates are UNVERIFIED for this application: https://github.com/microsoft/TRELLIS.2/pull/104 is an experimental unmerged patch; https://github.com/microsoft/TRELLIS.2/issues/103 discusses distorted proportions. Model weights, DINOv3 and NVIDIA rasterizer commercial-use terms require a fresh legal/software audit.

## Actual next gates

1. Upload the seven-image ZIP to private R2 using a trusted owner-controlled, create-only transfer, with original SHA-256 and independent R2 full-byte readback. Private transfer is **NOT CONFIRMED**. GitHub public repository cannot substitute for it.
2. Validate masks, camera labels and a truly multi-view-conditioned engine. Verify full consumed-view hashes, exact model weight/image digest and commercially permitted use. A four-view collage sent to a one-view sampler is not multiview.
3. Recheck RunPod API access and inventory. Only then one finite on-demand H100 80GB attempt per approved job: persist raw decoder, original GLB, complete GAME GLB, source BLEND, all PBR/clay views and per-file receipts before GPU release. Bounded cleanup even if an artifact fails, and no automatic ambiguous paid POST retry.
4. Re-read all stored content hashes after GPU cleanup, inspect shape similarity, corrected foot, fingers, exposed mechanics and the four camera views. Export GAME GLB, FBX, OBJ/MTL/PBR/BLEND. Keep MAKE as separately assessed STL/3MF/GLB/BLEND; do not claim print-ready without slicer or partner acceptance.
5. Publish only after preserving WORLDIFACT customer accounts, credit routes, six portals and passing current-head CI plus actual public GET hashes.

**Current GO/NO-GO:** source bundle VERIFIED LOCALLY; model source transfer UNKNOWN; real multiview engine UNKNOWN; paid GPU NOT STARTED; V2 GLB/FBX/BLEND NOT GENERATED; LIVE deployment NOT PERFORMED. No false 8K reconstruction claim.
