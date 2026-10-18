# Overnight print-generation investigation — 19 October 2026

The owner rejected the current robot's empty areas and finish, authorized paid
tests and parallel agent work, and requested continued improvement until 05:00
Europe/Amsterdam. Root owns dispatch, the aggregate budget and endpoint cleanup.
This note records the generator investigation; it is not paid-run evidence.

## What the existing evidence establishes

Native-front job `d64ab0c5-d386-4ac4-8171-18d5b4d13d48` reached the full requested
1536 grid: voxel size `1/1536`, 7,811,304 decoder triangles and no resolution
reduction. Its 65,536-token ceiling was therefore not the observed bottleneck.
The native run used 36 sparse steps, 72 combined cascade shape calls and 36
texture steps. More triangles, texture pixels or sampler steps alone would not
establish a solid FDM model.

Only the front view conditioned inference. The other images were comparison
references; neither text plans nor uncalibrated synthetic side views were
geometric constraints. Their unseen surfaces remain inferred. The current
input's black compositing and tight square crop match the pinned upstream
preprocessing approach; no missing 10% crop margin was found.

The current remesh used band 1 and projection 0.9. The pinned exporter routes
remeshing through narrow-band dual contouring followed by simplification. That
branch does not run the standard branch's duplicate/non-manifold cleanup loop.
Projection moves new vertices toward the original surface. The official example
uses projection 0, while the function default is 0.9. This motivates a measured
comparison; it is not proof that projection 0 fixes this robot.

Topology closure is a separate claim from filled anatomical cores. A closed
high-genus surface can still contain large through-openings, thin shells and
print-unfriendly details. The overnight section/volume investigation must judge
those properties independently of these remesh experiments.

Primary source inspected on 19 October 2026 (source revision used by the worker):

- [Pinned TRELLIS.2 pipeline](https://github.com/microsoft/TRELLIS.2/blob/75fbf0183001ed9876c8dbb35de6b68552ee08bd/trellis2/pipelines/trellis2_image_to_3d.py)
- [Pinned geometry exporter](https://github.com/microsoft/TRELLIS.2/blob/75fbf0183001ed9876c8dbb35de6b68552ee08bd/o-voxel/o_voxel/postprocess.py)
- [Official example](https://github.com/microsoft/TRELLIS.2/blob/main/example.py)
- [Pinned weight configuration](https://huggingface.co/microsoft/TRELLIS.2-4B/blob/af44b45f2e35a493886929c6d786e563ec68364d/pipeline.json)

## First controlled GPU task: existing decoder, two exports

`tools/print_generation/decoder_remesh.py` and `decoder_remesh_worker.py` implement
a separate source-bound qualification. They do not initialize a model or run
inference. The decoder and engine receipt require exact private-object lengths
and SHA256 hashes before NumPy parsing. Loading disables pickle and bounds the
archive, arrays, indices and dimensions.

Both candidates use the same decoder, hole-fill setting, grid and two-million
triangle target. The sole deliberate change between candidates is projection:

| Candidate | Narrow band | Projection | Triangle target | Purpose |
| --- | ---: | ---: | ---: | --- |
| `project-0` | 1 | 0 | 2,000,000 | Keep the reconstructed surface away from raw fragments |
| `project-03` | 1 | 0.3 | 2,000,000 | Test limited attraction to the original details |

This comparison does not claim to reproduce the old one-million-face export
with only one changed parameter; the old export is the historical baseline.
Two million is a bounded test target, not a quality score.

Each complete remeshed surface is saved before decimation. The simplified NPZ,
neutral GLB and topology report are saved before the next variant. Both variants
are durable before optional 8192-pixel bakes start. The bake reuses the original
saved PBR attribute volume. A position/triangle/winding fingerprint checks that
UV splitting did not silently change the neutral geometry. A mismatch is
reported and prevents treating the bake as the same geometry. A bake failure
does not erase the geometry or automatically repeat GPU work.

All new writes use a new job namespace and create-only uploads. An existing job
claim blocks execution. The worker requires immutable-image and job bindings;
root's operator performs actual budget admission, expiry and independent owned
endpoint cleanup. Output state stays `QUALIFICATION_REVIEW_REQUIRED`,
`printReady=false` and `inferenceAttempts=0`. Neutral coordinates are normalized
Z-up at the checkpoint and rotated to glTF Y-up for viewing; they are not a
millimeter manufacturing export.

The immutable image can extend the existing native-front image with only the two
new modules and a baked specification. Its CUDA, CuMesh, DRTK, o-voxel, Blender
and model cache need no reinstall; model weights are not loaded for this task.

## Later experiments, only if the first result justifies them

At most two additional inference trials are candidates for root's remaining
budget, not automatically enabled jobs:

1. Keep the reviewed front input and existing 1536/36-step settings; change only
   the random seed to obtain an independent geometry candidate. Record the exact
   seed and preserve raw geometry before expensive appearance work.
2. If front-only results consistently infer hollow or ambiguous depth, use the
   owner's actual three-quarter reference after explicit mask inspection, with
   the same native settings and the baseline seed. This changes the conditioning
   view, not the model identity. It cannot certify correspondence to synthetic
   back views.

Do not claim a new paid inference when merely remeshing the existing decoder.
Do not replace the reference robot with synthetic test geometry. Keep old GAME,
MAKE and all source assets. Select candidates using neutral renders, anatomical
sections, component retention, real wall measurements and actual slicer output,
not the largest file size. A printable trial must still disclose the assumed
printer/nozzle/profile and whether any physical print has occurred.

## Validation of the new tools

Run `python -m unittest discover -s tests -p test_decoder_remesh.py -v`.
These CPU fixtures test changed source rejection, immutable job binding, repeat
claim blocking, geometry identity, coordinate conversion and durable first-stage
results when the second candidate fails. They are not CUDA qualification or
evidence of an improved robot. Real run artifacts and review outcomes belong in
the root evidence ledger after execution.
