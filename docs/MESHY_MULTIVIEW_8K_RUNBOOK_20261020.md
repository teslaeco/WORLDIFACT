# WORLDIFACT — Rapper Multi-View 8K provider integration (2026-10-20)

**Status: IMPLEMENTED IN REVIEW BRANCH; CPU CI VERIFIED; LIVE GENERATION NOT RUN.**
No account charges, Runpod H100 starts, Cloudflare production changes or supplier orders are implied by this document.

## Model / licensing selection

- Primary candidate: Meshy 7.1 official Multi-Image-to-3D API, **four owner-supplied views, first image front**, `geometry_resolution=2k` (Ultra pass), `texture_resolution=8k`, `enable_pbr=true`, `image_enhancement=false`, `multi_view_thumbnails=true`. The provider accepts JPEG/PNG through base64 data URIs, so no public owner image URLs are required. [Official API](https://docs.meshy.ai/en/api/multi-image-to-3d).
- Price: **40 Meshy API credits per call** per [official pricing](https://docs.meshy.ai/en/api/pricing): 35 for 8K textured output + 5 for Ultra; NOT 40 WORLDIFACT points. Check provider [credit balance](https://docs.meshy.ai/en/api/balance) before POST. The actual value in USD is unknown until checking owner's account.
- Licensing: Meshy documentation states private commercial rights depend on plan and reference-image rights. Check the plan and [ownership terms](https://help.meshy.ai/en/articles/10137554-what-is-the-ownership-of-the-generated-models) before a commercial B2B print order.
- Secondary candidate: Tripo P1 multi-view generation with separate pricing and provider credential; [Tripo pricing](https://platform.tripo3d.ai/docs/billing) lists 50 credits with standard texture, with extra charges for higher quality. **Not installed / not tested in this release.**
- Existing TRELLIS.2 remains in production as the preserved fallback until an authenticated image-conditioned API run succeeds and the outputs pass visual QA. Meshy API does **not** require renting our Runpod H100.

## Private source identity (do NOT conflate archives)

- New cropped 4-view rapper pack, created locally from owner-provided front portrait and turnaround sheet: `WORLDIFACT_RAPPER_4VIEWS_PRIVATE_READY_20261020.zip`; **5,190,569 bytes**; SHA-256 **`80571d593471f06e52635f544b280c2a63e9c490213c2473050fa89742e15e42`**.
- Contains `front.png`, `three_quarter.png`, `right.png`, `back.png`, `hero_material_reference.png` and `manifest.json` with per-image hashes. View images are cropped synthetic renders, not calibrated physical-camera observations. No visual details were invented.
- Original portrait SHA-256 `fa2f5636855bd4b2a8c16cb22e61ecafe4f7daa0f3e15ec9df206cc8fd9ed7d5`; original turnaround sheet SHA-256 `984e78667d9d5dbebed4765a75e42e3ff81327f53f1053f81a43685ae97b45ff`, matching the previously defined Rapper V6 manifest.
- **Current status: locally created, NOT confirmed uploaded to private R2.** Do not claim the earlier private `10,552,952`-byte H100 V2 archive (robot) is this rapper pack. Different SHA and content.

## Secure deployment / one-shot run contract

1. Upload the exact cropped ZIP to a **private** Cloudflare R2 object under `owner-sources/rapper-multiview/`. Verify full-body SHA-256 and size by independent private R2 readback. Do not place raw reference images in a public GitHub commit.
2. Configure `MESHY_API_KEY` as a **GitHub Actions Production secret** (never a VITE_* variable, never commit to Git or paste into chat). Existing `ARTIFACT_ACCESS_KEY_ID`, `ARTIFACT_SECRET_ACCESS_KEY`, `ARTIFACT_S3_ENDPOINT`, `ARTIFACT_BUCKET`, `ARTIFACT_REGION` must remain private.
3. After CI verification and approved merge, use [manual 8K one-shot action](https://github.com/teslaeco/WORLDIFACT/actions/workflows/meshy-multiview-8k-once.yml) on `main` with:
   - confirmation: `ONE-MESHY-7.1-4VIEW-8K-MAX40CREDITS`
   - archive_key: verified R2 object key
   - archive_sha256: exact `80571d593471f06e52635f544b280c2a63e9c490213c2473050fa89742e15e42`
4. Workflow verifies repo/ref/first attempt, exact pinned source script Git blob, R2 ZIP full SHA, 4 valid PNG crops, hashes and paid 40-credit balance; it creates a **global create-only source claim BEFORE POST**, preventing automatic duplicate paid attempts on failure or ambiguous provider ACK.
5. After provider SUCCEEDED, persist GLB, optional FBX/OBJ/3MF, PBR maps and receipts under private `owner-jobs/meshy71/<source-sha>/`. No public model URL, checkout, user credit adjustment or GPU allocation.
6. Check Meshy 4 cardinal thumbnails, exact identity and clothing fidelity. Verify actual 8192×8192 basecolor map, PBR channels and GLB mesh before claiming complete GAME. Exported 3MF is **only a candidate**, never an approved MAKE.
7. Build independent repaired 200mm MAKE, check watertight mesh, thickness, minimum features and assembly; submit to JLC3DP or Sculpteo for a real file-dependent quote only after internal QA. Vendor thresholds: JLC3DP resin 0.8mm; full-colour WJP 1.0mm; recommended >1.5mm; static gap ≥0.2mm; moving ≥0.5mm.

## Explicit blockers / evidence

| Gate | Status |
| --- | --- |
| Meshy API & official 8K PBR + Ultra 2k capability | VERIFIED in official docs |
| Input 4 cropped reference images + local manifest | VERIFIED LOCAL |
| R2 upload and full-body check for new cropped ZIP | MISSING |
| Owner's Meshy API key / balance | UNKNOWN (never print secrets) |
| One-shot provider gateway, R2 artifact contract and CI tests | IMPLEMENTED IN PR |
| Paid Meshy task ID / real GLB/PBR | NOT GENERATED |
| Tripo benchmark / signed cost receipt | NOT RUN |
| Print-ready 200mm B2B STL/3MF | NOT VALIDATED |
| WORLDIFACT public production engine switch | NOT DEPLOYED |

No paid benchmark or public deployment is implied by green tests. Do not merge as an activation to production or claim a new MODEL until real receipt, image QA, and credit reconciliation succeed.
