# Four-view robot: completed qualification, rejected output

Checked 2026-10-18. This is the new job `44de88be-b2a4-4ff7-8d59-4eb0af9496da`, not the preserved V1 model.

## Outcome

**NO-GO for the requested faithful preview and for printing.** The GPU experiment completed, but actual PBR and clay renders do not retain the reference's clean half-armored / half-exposed construction. Large continuous green/blue armor panels became fragmented plates across both sides; the front chest and helmet details and material distribution differ substantially. The silhouette is humanoid, with visible hands and feet, but this is not sufficient fidelity. No public WORLDIFACT preview was published and no old model was substituted.

All eight actual delivered PNGs were decrypted and SHA-256 checked, then visually inspected against the exact corrected reference. They cover front, back, one side and a three-quarter view, each in PBR and clay. A second opposite orthographic profile is missing, so the requested two-profile render coverage is incomplete. The subsequent raw-decoder diagnosis below establishes that major color and topology defects already exist before export; the precise cause within generation remains unisolated.

## Execution and preservation

[Execution 39158699073](https://github.com/teslaeco/WORLDIFACT/actions/runs/39158699073) completed all three jobs successfully: execute, independent cleanup, collect. Operator artifact was saved at 19:37:49 UTC, cleanup at 19:38:17 UTC, and delivery artifacts at 19:39:41–49 UTC. Success describes execution and transport, not visual or manufacturing acceptance.

The independently collected manifest records `deleted=true` and `alreadyAbsent=true` for this exact job's endpoint. The collector independently downloaded and hashed 19 persisted R2 files, including raw decoder, original GLB, GAME GLB and source BLEND. No paid generation was repeated during review; no supplier order, production merge or site mutation occurred.

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| Raw decoder | 151,367,240 | `27ae19455b12bb23157a5688ee4a4b2c1ce6da798ab098c0aee1a06a42850512` |
| Original GLB | 159,034,384 | `8de381d07e68fde59bb48e70468dc6f93cbacf561caa46402ea77633df1c5c57` |
| GAME GLB | 159,143,716 | `91a15769f192ba3b16e58355b4c542a07fa3eeead06ac0a0f00cd3a4157b2a06` |
| Source BLEND | 163,884,229 | `f2532dd6a65156388585aad54c6a3df1aa341e08817fcc1b281da4291d081b56` |

The original GLB was additionally downloaded and authenticated-decrypted locally, its full hash matched, its GLB chunks were parsed, triangle indices checked against vertex bounds, and both embedded PNGs completely decoded. Observed original export: **963,222 triangles, 808,319 vertices**. Raw decoder report: 7,278,496 triangles before the export simplification. The exported base-color RGBA and metallic/roughness RGB atlases are both **8192 × 8192**; their hashes match the worker evidence. Atlas dimensions do not establish faithful surface detail.

Four-view model-call counts are real: each input completed 6 structure, 12 shape and 6 texture calls; effective resolution remained 1536. These successful calls did not establish camera correspondence or reference fidelity.

## Separate MAKE result

Actual `print-qa.json` SHA-256: `0154ffd8ba9689e6a60bb741aa3d2e0d752bbd28d9f6558f3aba7f9434a5d3f1`.
Status **REFUSED**, reason **VOXEL_COMPONENT_TRACKING_LIMIT**; no MAKE STL/3MF was exported.

At the provisional 200 mm height, the GAME topology report measured:

- 161,297 boundary edges, 2,673 non-manifold edges and 6,293 inconsistent-winding edges.
- 1,815 face-connected components, 1,172 duplicate faces and 115 degenerate faces.
- Wall and feature thickness, self-intersections and slicer checks remain UNKNOWN.

The MAKE stage refused repair instead of silently discarding parts; the raw decoder remains preserved. The native GLB pipeline includes simplification and small-component cleanup, so this is not a claim that GAME retains every raw component. Neither topology nor printability passed. FBX/OBJ deliverables are also not part of this completed output.

## Diagnosis from the authenticated raw decoder

CPU readback [39163340050](https://github.com/teslaeco/WORLDIFACT/actions/runs/39163340050) recovered the existing decoder without any provider call or object mutation. Local authenticated decryption, exact 151,367,240-byte length and full SHA-256 matched the original manifest. The first reader run failed on a missing Pillow import before cloud access; the fixed CPU reader completed successfully. No paid activation was repeated.

The raw arrays contain 3,939,066 vertices, 7,278,496 faces and 3,910,380 six-channel attribute voxels. Their exact-position analysis weld merges zero vertices. Read-only edge counting finds **714,811 boundary edges**, **157,675 edges incident to more than two faces**, and **3,040 vertex-connected components**. Vertex connectivity can join faces through point contacts, so this is not the same metric as the GAME report's face-connected components. These are decoder defects before native GLB simplification, UV export, Blender conversion or rendering. No topology acceptance, wall measurement or slicer success follows from this diagnosis.

A reproducible green-color heuristic (`G > 1.25 R`, `G > 1.2 B`, `G > 0.3`, normalized RGB) selects only **0.04335%** of raw attribute voxels. On the exact reviewed input masks it selects 20.18% of front foreground pixels, 20.32% of back pixels, 41.00% of armored-profile pixels and 0.52% of exposed-profile pixels. Pixel and voxel populations are not directly comparable area samples; these percentages are a diagnostic, not a fidelity score. Nevertheless the near absence of green is already present in the raw generated attributes, so a UV flip, lighting change or atlas re-export cannot alone restore the reference's green armor. Original-GLB UV and V-flipped sampling independently found similarly negligible green coverage.

This isolates substantial failure to the generation/decode stage. It does **not** isolate which sampling, conditioning or decoder operation caused it. The cycling adapter's lack of calibrated camera correspondence remains a plausible cause, not a demonstrated sole cause. No geometry-preserving repair has been validated. Broad voxel fusion or painted replacement panels would require separate fidelity evidence; the MAKE component guard was not relaxed.

Machine-readable measurements are in [ROBOT_RAW_DIAGNOSIS_20261018.json](ROBOT_RAW_DIAGNOSIS_20261018.json). Source decoder, original GLB, GAME GLB, source BLEND and V1 remain preserved. Public preview and print-readiness gates remain closed.

## Continuation boundary

This qualification is terminal and rejected for the requested release. Preserve its durable outputs and V1, keep PR #372 draft and production gates closed. The raw-byte diagnosis is complete. A future correction requires a validated geometry/material reconstruction path, followed by separate wall-thickness and slicer checks. Do not retry the consumed paid activation or launch another generation from this review.
