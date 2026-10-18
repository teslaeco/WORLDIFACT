# Separate recessed-core CPU evidence revision

This additive runner leaves the active control executor, activation and storage
prefix unchanged. It imports the frozen audited checkpoint store, bounded
process-group launcher, export readback, independent geometric audit, actual
Prusa slicing, G-code assessment, encryption and exact neutral GLB renderer.
Only candidate orchestration and the explicitly new revision receipt differ.

The two available settings are `recessed-core-09-200` and
`recessed-core-15-200`: 0.9 or 1.5 mm core setback, 0.35 mm surface backing,
0.7 mm hand backing and scale 1.0. The original GAME remains the sole input.
At most two measured reinforcement passes use radii 0.9 and 1.1 mm. A separately
declared, single wrist-core operation then adds source-registered 4 mm nominal
cores with 2.35 mm voxel-aware radii at the two specified wrists. It requires
the two completed thin-wall passes, preserves protected hand air and records
its added volume and parent geometry. The result receives a new surface and
thickness report; no third thin-wall loop is allowed. No weights,
GPU endpoint, fresh AI inference or print order is requested.

Root selects one or both only after the geometry agent freezes the generator
and the diagnosis agent finishes its unchanged independent audit. Build an
activation template from actual candidate files, for example:

```sh
python -m tools.print_cpu_recess.execute --activation-template \
  --candidate recessed-core-09-200=/ABSOLUTE/REVIEWED/CANDIDATE/DIRECTORY
```

The directory must contain the actual `make.glb`, source-bound `repair-qa.json`
and complete exact-input `independent-audit.json`. The template binds their
SHA-256 identities, observed failures, the frozen auditor/profile and every
execution module. Missing reports, altered source, wrong setback, stale audit
or mismatched physical registration refuse template generation. This is a
selection for additional CPU evidence, not an approval or a relaxed wall gate.

Root alone may add `ops/OVERNIGHT_FDM_RECESS_RUN_20261019.json`. The workflow
requires its first addition and selects only its one or two allowed IDs. Each
candidate obtains a separate write-once claim. Its durable private result is:

`<retained-job-prefix>/manufacturing/overnight-fdm-recess-20261019-v1/<variant-id>/result.json`

The final receipt matches the existing gallery schema, including exact
`finalFiles`, actual slicer and render receipts, observed wall/audit failures,
and source/commit/code identities. It additionally retains the local selection
identities and reports whether the remotely reproduced GLB actually matches
the reviewed local bytes. Local cached voxel results are not assumed identical
to fresh remote reconstruction. Every remote output is independently audited,
sliced and rendered before any publication decision.

Current controls and original/decoder/GLB/BLEND files are never overwritten.
All phase outputs remain in the new private prefix, even after later failures.
Only encrypted model, report and G-code artifacts are uploaded. `printReady`
and physical acceptance remain false. A completed audit can reject a candidate;
those failed geometry and toolpath checks must remain visible.

The inherited limits are 60 processing minutes per candidate, a two-minute
finalization reserve, two CPU threads and 2 GiB of saved stage files with a
256 MiB file ceiling. Starting requires the full processing budget plus five
minutes to fit before 03:00 UTC on 19 October. Expected runtime is approximately
20–35 minutes, subject to actual slicing/rendering; no success is inferred.
