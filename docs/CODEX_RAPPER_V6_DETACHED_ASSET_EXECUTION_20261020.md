# CODEX — WORLDIFACT Rapper V6 detached assets, local QA and truthful deployment

**Updated 2026-10-20.** Owner requested execute one bounded commercial-compatible H100 quality pilot and publish the resulting faithful model and independent texture archive in WORLDIFACT Experiments. Authorization exists in this chat; it **does not grant the GitHub connector an API dispatch operation, reveal Runpod secrets, or establish volume identity**.

## What was executed, not just proposed

1. Rebuilt a **different** local component-wise procedural V6 baseline using the owner's V5 component sculpt. It is not a neural/photogrammetric reconstruction. Current local output: `WORLDIFACT_Rapper_V6_GEOMETRY_ONLY_UV.glb`, **13,561,908 bytes**, SHA-256 `6a34cf3bc67a7b53ae7ed129642d3fba058769ec486db8fc6a525b072a21f665`; **776 actual mesh objects**, **793,624 triangles**, **23 named materials** and real normals + UV. This supersedes prior PR #403's local 803-mesh artifact in this session; it is **not** binary-identical to that model. Do not replace previous manifest unless source and exact full-byte asset delivery are verified.
2. Extracted **30 real JPEG PBR maps** from the owner's earlier procedural V5 atlas **byte-for-byte** into ten categories (stone, hoodie, denim, cap, cream_leather, green_suede, gold, eyes, sclera, black_plastic), with 3 separate channels per group: `baseColor.jpg`, `normal.jpg`, and `metallicRoughness.jpg`. Stone + hoodie 8192×8192, other clothing/metal 4096×4096, eyes/sclera/plastic 2048×2048. The original texture dimensions are verified; this **does not** prove photographically rich real 8K or a new neural bake.
3. Created ten **ZIP_STORED** archives with names `WORLDIFACT_Rapper_V6_Textures_<role>.zip`, checked each JPEG's exact dimension and SHA256 and the ZIP CRC/sha. Created separate `WORLDIFACT_Rapper_V6_Textured_External.gltf` with external `WORLDIFACT_Rapper_V6_geometry.bin` and referenced `textures/<role>/<kind>.jpg` maps. Created and validated an actual embedded 2K mobile preview GLB: **38,200,200 bytes**, SHA256 `65a957e720d06309c5349d92ae5917e1955e55cf82f1ddb54bd110ccb661734e`.
4. Rendered actual front, 3/4, side and back views. **Visual fidelity still fails the user's reference** (especially eye placement, face, cap, baggy trousers and sneakers). It is a deliberately labeled experimental asset pending a properly qualified four-view H100/Blender fidelity pass.
5. Existing production main already contains `/experiments/rapper-v6` local importer UI from PR #403. It does not host any actual model/texture URL. This PR improves per-file dynamic true mesh/triangle/SHA reporting and camera framing, and adds immutable detached-asset QA tests. It **does not** overwrite cloud storage, billing, previous model artifacts, secrets or user account ledger.

## Exact next protected execution steps for Codex

- Reconcile GitHub main and the owner R2 or Runpod **actual network volume**; identify volume ID, mount path, owner binding, available persistent bytes, and lifetime. Never assume scratch disk is retained; reuse an existing persistent network volume only after proving its actual identity and remaining capacity.
- Transfer the actual **new** owner-side Rapper V6 geometry, PBR ZIPs, manifest and original references from owner-controlled private sources into a private, authenticated owner-scoped storage. Never use the private robot/H100 V2 object with a different hash.
- Full-byte read back every transferred object; assert its size and immutable SHA, and run `python tools/rapper_v6/verify_local_delivery.py <path>` against the exact original files. Do not expose R2 storage secrets or user reference PNGs in GitHub.
- For **one** real GPU experiment, check commercial model and dependency license, actual Runpod H100 80GB price, SM90/CUDA/DRTK compatibility and existing GPU resources. If no licensed, genuinely multi-view engine exists, use a clear, manually structured Blender component reconstruction rather than falsely labeling a front-only TRELLIS.2 result as four-view. One paid provider POST at most, USD **<=6 owner pilot**, bounded duration and teardown, zero silent retries after ambiguous ACK.
- Output real geometry GLB FIRST and independently checkpoint its SHA, then texturing with separate role PBR files, full manifest, Blender native source, valid FBX/OBJ if exported, and 4-angle clay/PBR QA. Save raw decoder and intermediates durably before GPU cleanup; SHA-check actual files after cleanup.
- Upload the **verified** reviewed output via protected WORLDIFACT asset backend/R2 and provide signed authenticated owner links. Only after accurate model/texture delivery add a public demo and verify GET/HEAD, model viewer and browser load. Existing V6 local preview can be used now by importing local files in the page; it is **not** hosted file publication.
- Deploy only via CI-green **preserving Cloudflare** release. Do not directly merge this generic source PR to main without reviewing release-selector rules; a generic main push can trigger a broad deploy. Preserve pricing, Stripe, portal routing, access control, Cloudflare vars/secrets and Oracle user points.
- Report actual GPU/provider usage and cost separately from ChatGPT Work/owner points, along with source SHA, output SHA, provider job ID, storage receipts and unique public URL if verified.

## State flags

```
SOURCE_CODE_BRANCH_WRITTEN=true
LOCAL_V6_SEPARATE_ASSETS_VERIFIED=true
PRIVATE_R2_RAPPER_UPLOAD=false
ACTUAL_H100_STARTED=false
ACTUAL_H100_RESULT=false
WORLDIFACT_UI_ROUTE_PRESENT_IN_MAIN=true
NEW_V6_ASSETS_PUBLICLY_HOSTED=false
PRODUCTION_PR_MERGED=false
VISUAL_OWNER_ACCEPTED=false
```
