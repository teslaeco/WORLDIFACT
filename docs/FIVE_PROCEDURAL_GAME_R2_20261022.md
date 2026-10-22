# WORLDIFACT five real GAME GLB benchmark scenes — 2026-10-22

**State before one-shot deployment:** Source-only, testable five-model procedural benchmark. **NOT native neural text-to-3D and NOT a customer-visible gallery.** No independent successful private R2 receipt exists until the protected action returns one and is reviewed.

This uses the existing WORLDIFACT `tools/gpu_trials` trimesh/PBR scene-export pattern instead of creating a replacement generator. Five text briefs correspond to issues #452–456. It builds separately named GLB objects; the 8×8 chessboard must have exactly 64 squares and 32 separately named chess pieces. The other scenes are stylized procedural proof assets (globe/dragon/runway/desert), **not realistic high-detail neural reconstructions**.

## Acceptance contract

- Private R2 namespace: `benchmarks/2026-10-22/five-procedural-game-v1/`. Never use the protected customer `jobs/` namespace or register a paid gallery row.
- Five GLBs and one immutable manifest. Each GLB has SHA-256 readback, exact bytes, material data, object and triangle counts, full round-trip trimesh scene verification.
- Operator upload: protected GitHub Production secrets **only after** exact reviewed-main one-shot marker and source SHA gates; each object is create-only and never overwritten. Existing object means independent HEAD hash match or hard conflict; an ambiguous PUT is **not** retried.
- Max cumulative GLB bytes: 10,000,000; no GPU/Runpod/OpenAI inference or customer point debit.
- Scene provenance: `TEXT-SELECTED PROCEDURAL REFERENCE`, `aiInference=false`, `hasOriginal8KTextures=false`, `printReady=false`; MAKE and slicer QA remain entirely outstanding.
- Execution never calls Cloudflare deployment; normal `.github/workflows/cloudflare.yml` can independently fail its existing pipeline guard without implying benchmark publication.

## Definition of completion

**Only call this particular baseline DONE after** the GitHub action has produced all six immutable private R2 HEAD-confirmed hashes. This does not close P0 #445 nor the five **native neural text-to-3D** quality/texture jobs #452–456. Those require a licensed text-conditioned GPU image, image-free inference, separate paid admission and verified customer gallery delivery.

Follow-on milestones must be added to `docs/CONTEST_STATUS.md` once actually observed.

## Observed private R2 success — 2026-10-22 09:44 UTC

**Verified:** After [PR #470](https://github.com/teslaeco/WORLDIFACT/pull/470) merged at `be16ce029d954eddd8507814d8ddb1224f38d253`, both jobs of [protected Production action 39757617216](https://github.com/teslaeco/WORLDIFACT/actions/runs/39757617216) succeeded. The operator reported `FIVE_PRIVATE_PROCEDURAL_BENCHMARKS_SAVED`: exactly **5 GLBs + 1 manifest**, total **1,121,696 bytes**, every object newly written using create-only R2 and followed by SHA-256 metadata readback.

| Model | GLB bytes | SHA-256 |
| --- | ---: | --- |
| Earth | 308132 | `217a69d49c72ed0cbd84ed77fe72f21c922aeee0b4a06c5f7a9d3935914b0f4e` |
| Dragon | 117252 | `547eaa86ac8059568da8fed694dece6160cf91045fb9374cdd47e8bde8278df6` |
| LED chess | 188128 | `a473a8730dd65125c80121c0619568b6a23789390d32e5cc7020fa4df3cb7079` |
| Paris runway | 198892 | `8b93fd8c9dd5084a46435b232d63290833499d112cd83bd077bb2b68c5516689` |
| Desert PV | 306356 | `ec5f1ab4bbf99083aa8c83668ecd9729fbe74571a7d9ffc93a6bfe912601081f` |
| Manifest | 2936 | `bd9b13566fb0d9fcc108e15948243e0ea8e011df46a9d3bf6c001f95c2579df9` |

**Not verified:** No authenticated owner gallery links, model URLs, production release or complete 8K source downloads; no real neural text-conditioned paid GPU inference and no Blender slicer print approval. `newGpuJobs=0`, `customerGalleryChanged=false`, `customerPointsChanged=false`, `printReady=false`. This milestone is source-to-private-storage success, **not** commercial generation P0 completion.
