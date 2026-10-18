# Robot: four-view reconstruction candidate

Status: **GPU EXPERIMENT COMPLETED; VISUAL FIDELITY AND MAKE REJECTED.**
The owner authorized paid generation and WORLDIFACT publication on 2026-10-18.
One paid qualification completed with verified cleanup and durable original outputs.
Actual review found 963,222 exported triangles and two 8192×8192 atlases, but the
model fails reference fidelity and MAKE is REFUSED. At the owner's subsequent explicit
request, the rejected draft was published for inspection at
https://worldifact.xodobrox.workers.dev/robot-four-view-v1/ .
This is not visual or manufacturing acceptance. A separately authorized native-front
print reconstruction has completed and is published separately; see
[actual native-front result and CPU manufacturing derivative](ROBOT_FRONT_PRINT_RESULT_20261018.md).
Raw-decoder readback confirms the color and topology defects already precede export.
No validated geometry-preserving correction is available.
See [completed result and evidence](ROBOT_FOUR_VIEW_RESULT_20261018.md).
The implementation and admission history below does not imply output acceptance.

## Execution brief

Reconstruct ONE asymmetric robot from the owner-corrected four-view reference.
Preserve the visible proportions, panel outlines, complete hands, foot direction,
green/blue armor and exposed metal mechanics on their respective sides. Keep the
cinematic image as material guidance and the detail sheet as a comparison source.
Do not model the hangar, mirror one body half, replace references with the old V1
input, or feed the collage as a single front image. Treat unseen surfaces and
disagreements between generated reference views as reconstruction uncertainty.

Generate one bounded on-demand GPU experiment only after masks, view
correspondence, exact input hashes, runtime image, commercial dependencies and
durable output callbacks are verified. Use a new immutable job ID and no automatic
paid retry. Keep the existing V1 artifacts and all partial outputs.

Deliver a high-detail GAME mesh with measured, baked 8192x8192 PBR textures,
GLB, FBX, OBJ/MTL and BLEND. Record the actual triangle count. A million triangles
is a target, not evidence of surface fidelity. Render front, rear and both
profiles in clay and PBR, and compare against the reference before publication.

Create a separate MAKE derivative for the existing provisional 200 mm PLA pilot.
Preserve the original mesh. Check closed topology, component accounting,
self-intersections, actual minimum walls/features, orientation/supports and a
slicer result. Report every repair and dimensional change. Do not label MAKE
print-ready from watertightness or texture dimensions alone. No supplier order.

Persist and independently hash all real output bytes; release the task-owned GPU;
then publish the verified model in WORLDIFACT and provide its actual preview URL.
Do not use an old model page as evidence for this job.

## Implemented candidate

`tools/runpod_worker/multiview_candidate.py` uses the existing pinned TRELLIS.2
pipeline sampling methods, feeding all four prepared RGB images to the encoder
at 512 and 1024 resolution. Structure, both shape-cascade stages and texture
sampling cycle through all views. It slices matching negative conditions,
preserves upstream CFG/rescale behavior, restores sampler state on failures,
rejects concurrent candidate calls, and records completed model calls by view.

This is experimental multi-image conditioning, **not** calibrated multi-view
triangulation. Input consumption does not establish correct orientation,
asymmetry, geometry or printability. CPU doubles explicitly report
`CPU_TEST_DOUBLE`. The production handler does not import this candidate;
no production acceptance or admission flags were loosened. A separate
`four_view_worker.py` now binds one qualification job to the exact reviewed
mask hashes and provides native preflight and durable export. It is not wired
to customer requests. CPU preparation and immutable-image verification precede
any separately activated paid qualification.

The reviewed existing runtime already replaces `nvdiffrast` with the MIT DRTK
bridge; see `tools/runpod_runtime/license-review.json` and
`tools/runpod_worker/trellis_mit_patch.py`. Reusing that runtime does not require
reintroducing the upstream restricted rasterizer. The new image and actual GPU inference completed; output acceptance failed as
recorded in the result report.

## Exact current attachments

| Role | Size | SHA-256 |
| --- | ---: | --- |
| Corrected four-view geometry | 3,201,424 bytes | `ef78fd74dc8a0974afe280bf89194afbe21694a040363e08596296ee008e9dbe` |
| Cinematic material reference | 3,282,430 bytes | `0801cc76291024d88f40962203b086b8498e72eea733d1653bbc74561e927dc9` |
| Turnaround/detail reference | 3,390,161 bytes | `8534f0173e940ee10763605c7aec1ed99feab590029f65e4f577eae037e92cac` |

The canonical four-view file matches the existing V2 manifest byte for byte.
The two supplementary PNGs differ from raw hashes recorded in the older R2
package. They match the preceding local attachments in bytes and decoded pixels;
equivalence to the older R2 members has NOT been established. Do not silently
substitute them or claim that the older ZIP contains these exact bytes.
Private source images are not committed to this public repository.

## Executed commands and bounded qualification

```bash
python -m unittest discover -s tests -p test_multiview_candidate.py -v
python -m unittest discover -s tests -p test_four_view_worker.py -v
python -m unittest discover -s tests -p test_four_view_dispatch.py -v
```

Tests check condition selection through CPU fixtures, rear-view influence,
cascade cycling, matching negative conditions, cleanup after failure,
missing-view rejection and concurrent-call refusal. They are not CUDA evidence.

The CPU mask admission succeeded in run 39158002087: eight exact RGB/mask PNGs
were persisted privately and read back. Its image job builds a small extension
of the existing private DRTK runtime, verifies the base layers and all baked
weight hashes, and runs the CPU contracts. The new worker connects real mesh
and condition counts to durable decoder/GLB/Blender exports. The independent
operator tests lost create, submit and delete responses, claims preventing
repeat inference, and refusal to delete a different job's endpoint.

A separate newly added activation must bind the successful build run, image
digest, receipt hash and unchanged source bytes before the paid qualification.
The operator uses at most one H100 worker and one submission, a 30-minute
execution timeout and 40-minute wall limit, with modeled GPU exposure at most
USD 4 at the checked provider rate. This is not an absolute invoice cap.
Cleanup runs in the operator's finally block and an independent workflow job.
The collector streams and independently hashes all available checkpoints,
then encrypts owner delivery. No Astra request is needed for this engine test.

Actual GPU/native-kernel execution completed. Four-view likeness review and
geometry/MAKE checks rejected the output, so production publication is blocked. The
synthetic views remain uncalibrated; view cycling does not establish geometric
fidelity. Existing production safety gates remain active.

Upstream API reviewed at Microsoft TRELLIS.2 commit
`75fbf0183001ed9876c8dbb35de6b68552ee08bd`. Community multi-image PR #104 at
`fe7b90c376cb2ed2fb48582d1b376b56e1e16c44` remains open; this change does not merge
it or claim official multi-view model support.
