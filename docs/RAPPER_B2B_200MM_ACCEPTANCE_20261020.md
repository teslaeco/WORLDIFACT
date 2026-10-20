# Rapper character — 200 mm B2B manufacture acceptance (20 Oct 2026)

Status: **SPEC READY; V2 inference NO-GO; no printable model or supplier quote verified.** Reference images supplied by owner on 2026-10-20 remain source-of-truth for visual acceptance; do not put originals in public GitHub.

## Source custody
- Existing PRIVATE V2 archive: 10,552,952 bytes, SHA-256 `4aeae715881d51b3df297a5e54b47aaa318b1ecc54bed986cd9322c08921965e`, independently verified by [run 39150111543](https://github.com/teslaeco/WORLDIFACT/actions/runs/39150111543).
- This evidence proves V2 archive custody only. Check whether the two October 20 image attachments are byte-identical to archived sources before using them; do not assert otherwise. No public asset uploads.
- GAME V1 verified previously: 925,468 triangles, 8192-pixel PBR atlases, 200 mm height; **not watertight**. This is NOT a MAKE artifact.
- Rapper V6 full ZIP relay evidence from previous conversation is incomplete; an earlier fragment cannot attest full-file custody.

## Visual contract
Reference turnaround: front, three-quarter, side, back with close-ups. Preserve: porous sandstone-like round head and hands, asymmetrically worn black sideways/backwards cap and adjuster, amber/brown eyes, deep forest green hoodie with kangaroo pocket, gold chain and wristwatch, charcoal cargo trousers, cream-and-green sneakers, characteristic oversized head proportions. Validate bilateral shoe orientation, number of hands and feet, chain topology and face from all views. Treat source renders as *synthetic* and viewpoint consistency as hypothesis until reviewed.

## Outputs — never conflate
- GAME: GLB and optionally FBX/BLEND; detached basecolor, normal, metallic, roughness and occlusion maps at 8192px (8K); PBR files may be authored or baked but only claim them once hashed and viewed in a clean viewer.
- MAKE: independently engineered 200 mm STL for monochrome or 3MF/OBJ+MTL+PNG for colour, with actual mesh validation and compatible colour mapping. Supplier JLC3DP recommends **4K** PNG textures for WJP full colour; a GAME 8K atlas alone does not certify print suitability.
- Produce immutable artifact manifests with exact per-file byte size, SHA-256, generated/viewed provenance, and private R2 object-key readback. No public model URL until approved.

## B2B geometry acceptance / preflight
1. Compare authentic rendered outputs to all supplied references, not merely text prompts.
2. Confirm scale in mm, complete solid, watertight manifoldness, orientable normals, zero non-manifold edges / open boundaries, unintended disconnected shells and self-intersections, printable cavities and supports.
3. Run local-thickness and minimum-feature checks on *final repaired mesh*, not a decimated viewer asset. Apply supplier-specific minima to the chosen process and verify vulnerable details by test slices.
4. Per **JLC3DP email dated 2026-10-19**: regular resin minimum wall thickness 0.8 mm; full-colour WJP minimum 1.0 mm; recommend >1.5 mm for robustness; static gap >=0.2 mm; moving joint clearance >=0.5 mm. These are supplier design guidance, not a blanket printability guarantee.
5. Add stability/base/support assessment for a free-standing 200 mm figure; check neck, ankles, chain and watch. Select separate assembly / integrated chain where needed. Test wall integrity with actual slicer and manufacture preflight.
6. Regular resin: STL accepted. JLC3DP WJP: OBJ+MTL+PNG textures (4K recommended), 3MF or PLY (PLY via email); ZIP the OBJ, MTL and textures. JLC3DP's quoting flow can receive 3MF/ZIP/RAR. Do not send GAME GLB as production approval.
7. Supplier review, final file-dependent quotation and human acceptance needed before ordering.

## Quotation contract
- Quote 1 sample and a separate 10-unit run, full-colour WJP (JLC3DP) versus monochrome SLA/PA12 (Sculpteo), with product/colour finishing, VAT, shipping to Netherlands and estimated lead time itemized.
- JLC3DP refuses to give a reliable price without a valid repaired 3D file and does **not** provide mesh-repair service. [Quote entry](https://jlc3dp.com/3d-printing-quote).
- Sculpteo supports monochrome SLA resin or PA12; supplier email offers indicative estimate only until final production file; outsourced modelling was quoted at EUR 490/3h then EUR 100/h; shipping estimate EUR 10-20 subject to confirmed address/quantity. Do not infer final part price. [Upload quote](https://www.sculpteo.com/en/).
- NEVER submit order, checkout, paid engineering review, or charge without owner confirmation of final itemized quote.

## GPU gate: reject unqualified paid inference
Existing TRELLIS.2 pipeline consumes ONE image, not verified true multi-view conditioning. The reviewed candidate ReLi3D has `nvdiffrast` noncommercial dependency restriction; source alpha masks/camera calibration remain unverified. [Engine audit](H100_V2_R2_VERIFIED_ENGINE_ASSESSMENT_20261018.md) therefore sets **NO-GO** for commercial true-four-view V2 H100, irrespective of availability of RUNPOD_API_KEY in GitHub secrets. The generic one-shot H100 workflow additionally needs authenticated owner scope, approved immutable image, code hash, license flags, H100 SM90 qualification, fixed job ID and one-time maximum USD 6 confirmation; having a secret is not sufficient. Do not turn on/leave on chargeable GPU or bypass guardrails.

## Current deliverable receipt
- Private V2 archive full-byte verified: **YES**.
- October 20 source image matching to V2 private archive: **UNKNOWN**.
- New H100-generated October 20 Rapper 8K model: **NO VERIFIED OUTPUT**.
- Print-ready MAKE 200 mm: **NO**.
- Live supplier file-dependent quote: **NO**.
- Purchase / payment / production deployment: **NOT PERFORMED**.
