# Bounded overnight CPU manufacturing evidence

This runner creates two explicitly changed manufacturing derivatives of the
retained original GAME. It does not create an AI inference, allocate a GPU,
change provider infrastructure, order a print or certify a physical object.
The detail variant uses the reviewed section-core settings near 200 mm. The
stronger variant uses 0.55 mm surface backing, 0.9 mm hand backing and 1.2 scale,
near 240 mm. Exact final sizes and all failures come from actual output reports.

The workflow exists independently of its activation. Root first reviews and
commits the complete code, then creates the absent first-add marker:

```sh
python -m tools.print_cpu.execute --activation-template
```

The emitted JSON is the proposed content of
`ops/OVERNIGHT_FDM_CPU_RUN_20261019.json`. It binds every execution module,
physical probe profile and workflow by SHA-256. Merely running the template
command starts nothing. Only the owner's root session may add that marker.
A changed code hash, missing source checkpoint, prior claim, repeat workflow
attempt or less than 65 minutes before 03:00 UTC refuses execution.

Each of the two independent CPU jobs has one write-once R2 claim and a maximum
60-minute processing budget, with 120 seconds reserved for the final receipt.
The workflow allows 75 minutes including installation and ciphertext upload.
The shared owner deadline is 03:00 UTC on 19 October 2026. Each job starts only
when its processing budget plus a five-minute deadline reserve fits.

The existing 195,601,732-byte GAME is downloaded by exact source SHA-256 after
checking its independent GPU-cleanup receipt. No model weights are downloaded.
Each grid, surface and thickness phase is a separate process. Every tool runs
in its own process group; bounded TERM/KILL cleanup stops wrapper descendants
after timeout and completion. At most two local
reinforcement passes use measured short chords, with 0.9 and 1.1 mm radii.
Failure of the thickness screen remains a failure; it never becomes approval
because the affected area is small. A one-body mesh is not presumed filled.

Every phase saves immutable content-addressed private objects and a phase
receipt. A lost storage acknowledgement is not retried automatically. Changed
reports keep both byte versions. The old source and old MAKE keys are untouched.
Each candidate has a separate result at:

`<retained-job-prefix>/manufacturing/overnight-fdm-20261019-v1/<variant-id>/result.json`

The result binds `finalFiles` by filename and exact object metadata, contains all
saved-stage file identities, the processing commit and the observed failures.
An interrupted later stage does not discard earlier durable meshes.

The runner then performs STL/3MF container, unit, triangle-count and dimension
readback; independent cavity, clearance, load-path and wall sampling; real
PrusaSlicer 2.7.2 assessment; bounded model-versus-support toolpath assessment;
and three actual Blender Cycles CPU views. The slicer uses provisional PLA,
0.4 mm nozzle, 0.2 mm layers, four perimeters, 20% gyroid, supports and a 6 mm
brim on a generic 220 × 220 × 250 mm volume. The actual printer remains unset.
Slicer `--center 110,110` is the only placement transform. G-code SHA-256 binds
its follow-up assessment to the exact slicing output.

Blender reads only the exact, independently hashed neutral GLB. Its importer
forbids hidden mesh instances, external resources and node transforms. Rendering
changes only the coordinate basis, camera, neutral material and lights. Three
768 × 960 images and a compressed BLEND are saved, without OIDN or a browser.
A visual receipt binds all render files to the input GLB hash. Actual browser
checks remain blocked by the existing recorded restriction.

Artifacts contain ciphertext encrypted with the already approved recipient
public key. Model files, reports and large G-code have separate upload groups;
private source files, credentials and the private decryption key are never
uploaded. R2 remains the durable complete stage history. Gallery publication is
separate and must consume actual final receipts, never local synthetic tests.

Based on the geometry agent's measured stages, a candidate needs approximately
20–35 minutes including actual slicing and three CPU renders. Stage timings,
peak memory and success are not guaranteed by that estimate. Geometry phases
use approximately 1–4 GiB; jobs allow two CPU threads each. The storage ceiling
is 2 GiB per candidate, 256 MiB per file, preserving existing object limits.
The workflow can run both CPU candidates concurrently, with no GPU concurrency.

Meaningful tests cover deadline reserves, immutable source/code bindings,
refinement scope, write-once preservation, unsafe file rejection, exact GLB
coordinates, hidden instances and external resources. `printReady` and physical
print approval remain false throughout.
