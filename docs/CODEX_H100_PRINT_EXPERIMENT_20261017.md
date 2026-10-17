# Codex execution brief — new H100 robot and manufacturing geometry

## Authorized result

Implement, review and deploy one WORLDIFACT experiment requested by the owner on
2026-10-17. The owner explicitly authorizes a paid H100 test, a paid Astra review,
a pull request, implementation and publication on WORLDIFACT. Use one fresh job
identity and preserve existing customer routes, billing state and prior assets.
The task is complete only when the actual generated model and its evidence have
been inspected, the temporary GPU endpoint has been removed, and the experiment
is publicly reachable. Code, a successful container build or a mock fixture does
not by itself complete the request.

Use the reference explicitly attached by the owner during the continuation on
2026-10-17. Its PNG SHA256 is
`b52beedf50e56235e0728ef48c5e3a032fc7914d117f09a7f416fffb89985d77`.
Exact decoded RGBA comparison confirmed that all its pixels equal the previously
recovered canonical `original-fourview.png`, SHA256
`5271a9c4387fa2b8ad0c1fbe18e0ae626fa1718528cf991629809b490131fdb2`.
The difference is PNG encoding and an entirely opaque alpha channel. Preserve the
already uploaded canonical bytes and source identity; the separate hash-bound
`ops/RUNPOD_H100_PRINT_REVIEW_20261017.json` replaces the earlier selection
assumption with this explicit owner confirmation. Its unpainted frontal crop and
inspected mask retain the entire robot, both hands/fingers and both feet.
The four-view source is 1448×1086; the frontal crop is 482×1086. Source originals and
credentials stay private. Do not substitute the retired pepper-holding ECOMECH.

## Execute this brief

You are the engineering and 3D modeling operator for this experiment. Inspect the
actual source, the current code and the actual generated artifacts. Carry the work
through implementation, tests, generation, model inspection and publication. Use
the GitHub and RunPod integrations or the existing authenticated Production CI
route as appropriate. Read provider state before making resource changes. Never
extract Production secrets to a local machine or expose signed storage URLs.

1. Pin the new source and mask hashes, the new application UUID and scope, the
   reviewed worker source and the immutable private image digest. Keep consumed
   v1/v3 claims immutable. This experiment has its own revision and opt-in controls.
2. Implement the fixed H100 runtime and verify the custom native kernels on the
   actual allocated H100 before loading model weights. The CUDA target must include
   SM90. Inspect the runtime GPU name, capability 9.0 and memory; a requested SKU
   or a successful CPU build is insufficient evidence.
3. Preserve the original paid GPT-6 Astra review against the complete four-view
   source and frontal crop. It used `tools/runpod_h100_print/astra_prompt.txt` and
   ended with the recorded terminal `incomplete/max_output_tokens` response in
   run 39063719869. Never relabel that response complete or reuse its partial JSON.
   The separately activated `resume_planner.py` completed its compact review in
   run 39067658200 using `astra_repair_prompt.txt` and the exact four-view source.
   It requested and actually received `service_tier: ultrafast`, with high
   reasoning, a 12,000-output-token limit and a 600-second response timeout.
   Actual usage is 2,482 input and 1,119 output tokens. Reuse this completed
   response and both immutable receipt chains; do not call Astra again.
   The GPU-only continuation must bind the exact prior failed workflow and all
   completed-plan receipt hashes, require every GPU claim to be absent, and read
   the current provider inventory and catalog before its first mutation.
   Select the documented `ADA_80_PRO` H100 80 GB pool; `HOPPER_80` is invalid.
   Preserve the runtime H100/SM90/memory/kernel checks, fresh rate admission and
   single-dispatch cleanup controls. The successful plan remains review data;
   do not execute model-produced code or pretend it directly conditions TRELLIS.
4. Run one image-conditioned TRELLIS.2 reconstruction at requested geometry
   resolution 1536, native PBR bake size 8192 and a 1,000,000-triangle export target.
   Record actual effective geometry resolution and actual triangle counts. Label
   encoder resolution, original image pixels, UV atlas pixels and mesh complexity
   separately. Do not upscale a 4K image and label it native 8K.
5. Durably save the native decoder, initial engine receipt and original GLB before
   Blender repair or rendering. Save a separate final texture receipt after decoding
   the actual embedded GLB images. A timeout must leave recoverable artifacts and
   must not cause another paid inference automatically.
6. Correct the tested V convention exactly once in GAME. Use an explicitly recorded
   uniform physical scale and preserve source topology/material information.
   Save GAME and its Blender project before expensive repairs and renders.
7. Build MAKE as a separate derived object. Measure open boundaries, non-manifold
   edge/vertex fans, winding, degenerate/duplicate faces, point contacts, component
   groups, final volume and millimeter bounds. Permit bounded closure or deliberate
   component fusion only with complete source-part accounting and recorded shape
   change. Keep intentional exterior spaces visible in the reference. Never choose
   only the largest component or replace the figure with a convex hull.
8. Measure weak features, particularly neck, wrists, fingers, exposed rods, knees
   and ankles. A 2.5 mm wall requirement is not a measured wall. Report sampled
   thickness as sampled, with misses and limitations. A valid closed shell can
   still contain walls that are too thin. Infill cannot repair absent exterior
   geometry. If automated repair is refused, retain the actual GAME and refusal
   evidence, then inspect and repair the original model locally without another
   paid reconstruction. Do not publish a broken file as a successful MAKE result.
9. Export actual manufacturing geometry as GLB, STL, 3MF and a dedicated Blender
   project. STL coordinates and the 3MF model unit must be millimeters; GLB geometry
   uses meters with the conversion stated in the report. The four MAKE files form
   one complete group. A partial group is a failed export, not a successful download.
10. Render the actual mesh in front, three-quarter, side and rear views, in both PBR
    and neutral clay. Inspect silhouette, materials, armor asymmetry, complete hands
    and feet, joint continuity and geometry hidden by color. Review the real output
    against all four reference views. Keep unfavorable views and measurements in
    the evidence rather than selecting a single flattering render.
11. Delete the exact temporary endpoint in `finally`, verify it is absent using the
    provider, and run an independent cleanup step. Do not stop, delete or modify
    unrelated resources. Save the deletion receipt and the final inventory.
12. Publish the reviewed model as an explicitly labeled experiment using the
    production-preserving viewer release procedure. Current production is a
    composed application snapshot, so a generic main deployment is not equivalent.
    Verify the live HTML, asset bytes and model hash after deployment. Expose GAME
    and MAKE clearly with actual measured status and artifact dimensions. Supply
    the final PR, workflow, experiment URL and downloadable model package.

## Physical pilot and acceptance boundaries

| Parameter | Experimental screening value |
|---|---|
| Process/material | FDM / PLA |
| Target robot height | 200 mm |
| Nozzle / extrusion line | 0.40 / 0.45 mm |
| Layer height | 0.20 mm |
| Target minimum wall / protruding feature | 2.5 / 1.6 mm |
| Nominal intentional clearance | 0.5 mm |
| Voxel repair request | 0.30 mm cells; maximum sampled deviation 0.60 mm |
| Source volume comparison | At most 15% where original closed volume is meaningful; otherwise explicitly unknown |
| Model labels | Experimental; visual review recorded separately; supplier acceptance false |

The review manifest supersedes the original source manifest's 1.8/1.2/0.3 mm
pilot without changing its frozen source identity. The RUN activation binds both
manifests by SHA256 and uses the stricter effective profile. JLC3DP's design guide
(updated 2026-08-24, checked 2026-10-17) recommends 2.5 mm walls in the FDM 200 mm
size class, protrusions thicker than 1.5 mm, and 0.5 mm minimum FDM assembly
clearance. The 1.6 mm protrusion target is a conservative project choice. These
targets do not establish acceptance of this exact model or printer/material setup.
Slicer island/support analysis, material-specific orientation, support removal,
physical fit/strength and supplier acceptance are separate requirements. Preserve
`printReady=false` and `supplierAccepted=false` until the actual corresponding
evidence exists. A topology pass alone cannot change those flags.

## Execution limits and recovery

Use one new H100 queue endpoint, one GPU, worker minimum zero and maximum one,
five-second idle timeout, ephemeral disk and no new network volume. Set execution
timeout to at most 1800 seconds, allow 600 seconds modeled cold-start exposure and
use a 2400-second queue TTL. Read the current account-specific H100 rate and
availability before dispatch. The modeled GPU reservation is at most $4.00.
Following the owner's explicit speed authorization, the combined modeled Astra
allowance is $5.00, including the already-consumed 535,680 micro-USD at the first
attempt's original 20/75 rates. The Ultrafast completion reserves input/output at
75/300 micro-USD per token, allowing for input cache writes. Its compact request
must fit the 4,096-token count limit plus the separately reserved 128-token
margin. The 65-minute CI job allowance accommodates preparation, Astra and the
existing GPU step without changing the baked H100 execution contract. These are
conservative admission estimates, not absolute provider invoice caps. Record
measured execution, actual returned service tier and invoice reconciliation
separately.

Never retry a paid POST after an ambiguous outcome. Inspect durable claims,
provider IDs, partial artifacts and checkpoint receipts. Reconcile storage and
perform cleanup before deciding what remains. The two previous owner V3 jobs
and the existing `WORLDIFACT-3D-FLEX` endpoint are outside this new job's mutation
scope. The new worker does not silently enable the customer Oracle generation
route or change that route's provider.

## Required validation

- Run existing worker, UV, runtime bundle and owner regression tests, plus the new
  H100 contract, print geometry, artifact, lifecycle and transfer/collection suites.
- Run real CPU Blender fixture exports for physical units, source preservation,
  bounded hole closure, tracked fusion, discarded-part refusal and the four-file
  MAKE group. Label those fixtures as tests, never as the owner's generated model.
- Run `npm run verify` and `npm run deploy:check` after material repository changes.
- Verify private image visibility, actual baked source hashes, model bundle hashes
  and SM90 build evidence before enabling the new RUN manifest.
- Verify the actual H100 native kernel probe and 8192 pixel-decode receipt during
  the one real job. Retain failure evidence and never fabricate these statuses.
- Inspect the final model and live deployment. Keep self-intersection, minimum
  thickness, slicer, physical print and supplier statuses independent.

## Technical references

- [NVIDIA CUDA GPU capability table](https://developer.nvidia.com/cuda/gpus)
- [OpenAI GPT-6 Astra model and pricing](https://developers.openai.com/api/docs/models/gpt-6-astra)
- [OpenAI Ultrafast mode](https://developers.openai.com/api/docs/guides/ultrafast-mode)
- [OpenAI current service-tier pricing](https://developers.openai.com/api/docs/pricing)
- [RunPod current pricing](https://www.runpod.io/pricing)
- [Runpod GPU pools and exact models](https://docs.runpod.io/flash/configuration/gpu-types)
- [Runpod current GPU catalog API](https://docs.runpod.io/api-reference-v2/catalog/list-gpu-types)
- [Prusa modeling for 3D printing](https://help.prusa3d.com/article/modeling-with-3d-printing-in-mind_164135)
- [Prusa layers and perimeters](https://help.prusa3d.com/article/layers-and-perimeters_1748)
- [Prusa supports](https://help.prusa3d.com/article/support-material_1698)
- [JLC3DP current manufacturing design guide](https://jlc3dp.com/help/article/3d-printing-design-guideline)
- [3MF Core specification](https://github.com/3MFConsortium/spec_core)
- [Pinned TRELLIS.2 postprocess source](https://github.com/microsoft/TRELLIS.2/blob/75fbf0183001ed9876c8dbb35de6b68552ee08bd/o-voxel/o_voxel/postprocess.py)
