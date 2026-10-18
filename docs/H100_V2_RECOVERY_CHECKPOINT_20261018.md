# WORLDIFACT H100 V2 — recovery, format exports and GPU safety checkpoint
2026-10-18. Source of truth: exact GitHub CI runs and independently SHA-256-checked local outputs.

## Verified completions

| Deliverable | Evidence | Status |
|---|---|---|
| New corrected-foot owner reference | 1448×1086 RGBA, 3,201,424 bytes, SHA-256 `ef78fd74dc8a0974afe280bf89194afbe21694a040363e08596296ee008e9dbe` | LOCAL VERIFIED; R2 TRANSFER PENDING |
| Private reference preparation | Canonical original plus four pixel-preserving rectangular crops, each locally hashed; 5.75 MB private ZIP | LOCAL ONLY / CROP BOUNDARIES NEED HUMAN REVIEW |
| Original H100 raw source GLB | 158,996,100 bytes, SHA-256 `5a47fcc949ef82beac0be81bf297c64164ffafe9209476f787a086eccd0dd2e8` | RECOVERED / SHA VERIFIED |
| Original H100 source.blend | Zstandard transport, 164,677,600 bytes, SHA-256 `b2061149321dc12213fb62ac7f5c7d7192b6f611dfeadf81a4b06b400101f5c5`; decompressed real Blender 4.3 file is 213,563,157 bytes, SHA-256 `df58f571aba79ed0eb0a92a744b71d00103e38cba043b46d7e2f85b20540433e` | RECOVERED; ZSTD TEST AND BLENDER HEADER VERIFIED; LIVE BLENDER FILE OPEN NOT YET VERIFIED |
| Original H100 GAME GLB | 159,786,744 bytes, SHA-256 `6b1a00fd87b189850d3f2e208ce946703a94087edac6a4bc98c50512fafce3a7`; 925,468 triangles; embedded 8192×8192 PBR images | RECOVERED / VALIDATED OLD V1 GAME |
| Existing OBJ/MTL/PNG conversion | 925,468 faces, 777,952 vertices / UV records; base-color and metallic-roughness 8192² PNG images, byte-identical to old GLB | OLD V1 GAME DERIVATIVE; OBJ/MTL MATERIAL FIDELITY LIMITED |
| Actual FBX conversion | [CPU job 39122606518](https://github.com/teslaeco/WORLDIFACT/actions/runs/39122606518), source exact SHA, 925,468 triangles before and after FBX reimport, 39,157,196 FBX bytes, SHA-256 `70268fafb602e0e0263b7adf1eb83391550bb814a5b07cc98d43f71f72d6f4cf`, max post-import dimension deviation 1.61e-8 meters | COMPLETE / REIMPORT + PRIVATE ENCRYPTION + INDEPENDENT DECRYPTION/FILE HASH PASS |
| H100 lifecycle safety corrections | [PR #360](https://github.com/teslaeco/WORLDIFACT/pull/360): idle resources, source identity, strict false-only automaticRetryAllowed | MERGED with green final PR checks |
| Blender runtime correction | [PR #361](https://github.com/teslaeco/WORLDIFACT/pull/361): `PYTHONPATH=/usr/lib/python3/dist-packages`, verified Blender 4.0.2 + NumPy 1.26.4 before private read; 39122606518 passed | MERGED AND LIVE CPU JOB PASS |
| NEW V2 paid Astra/H100 reconstruction | Requires the new private source, actual multiview conditioning, commercial-rights audit and complete persistence gates | **NOT STARTED** |
| V2 MAKE / slicer / supplier quote | Original V1 MAKE refused `VOXEL_COMPONENT_TRACKING_LIMIT`; V2 has no verified closed mesh | **BLOCKED** |
| V2 production release | No new faithful V2 GAME yet; V1 public experiment remains independent | **BLOCKED** |

## Root cause of stalled CPU FBX export

The previous [run 39120686991](https://github.com/teslaeco/WORLDIFACT/actions/runs/39120686991) pulled the correct model but failed **before export** in Blender's glTF addon with `ModuleNotFoundError: No module named 'numpy'`, despite Ubuntu `python3-numpy` installation. The embedded Blender Python path omitted Ubuntu `dist-packages`. Fix was narrowly scoped to Blender commands, with an unprivileged preflight check prior to R2 credentials or 159 MB retrieval. The new workflow passed in 39122606518. This failure was unrelated to premature termination of the original H100 GPU.

## Parameter Golf lesson applied

The creator's [Parameter Golf PR #2076](https://github.com/openai/parameter-golf/pull/2076) was excluded due to probability normalization / scored-byte-denominator errors and suffered missing retained training logs after earlier Pod deletion. In WORLDIFACT, avoid treating a model file, an impressive polygon count or an 8K texture image as evidence of design fidelity. Every inference must have immutable source hashes, actual runtime evidence, remote persisted artifacts, receipt readback, independent entire-byte hashing and human visual evaluation.

## Next critical path (no blind new generation)

1. Review four crop boundaries against the actual owner image and securely put canonical corrected-foot source plus derived views into PRIVATE R2 under a new job/scope, with exact SHA and conditional create-only; no public GitHub copy.
2. Prove the V2 neural geometry engine truly uses multiple camera views or substitute a licensable part-based Blender reconstruction; the old single-front image-only TRELLIS.2 engine is inadequate for the requested fidelity. License-audit nvdiffrast, DINOv3, weights and all downstream commercial assets.
3. Run strict GET-only resource and credential-presence preflight without leaking credentials. Preserve worker min=0, one on-demand H100 at most, no network volume, finite time/budget, immutable receipts, complete GAME/BLEND/renders persisted and acknowledged before success. Cleanup exact owned GPU after durable result, regardless of human review; never leave paid resources idle.
4. Run one specifically approved trial when ready, with Astra Ultrafast planning if it actually improves decisions, source-bound H100 attempt, no ambiguous automatic paid retry, and honest token/time/cost receipts.
5. Compare neutral-clay and PBR front/profile/rear against the **corrected-foot** source; do not publish a beauty render as likeness proof. Export GAME GLB/FBX/OBJ/MTL/BLEND and independently print-audit MAKE STL/3MF/BLEND; verify all files and exact SHA. Publish only after full CI and public GET/hashes, preserving customer account/billing.

Private local download files created in this session are **not** public GitHub or R2 links and may not survive the session unless the owner saves them. Never commit private source images, decryption keys, or signed URLs.
