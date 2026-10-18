# Robot regional toolpath assessment

Run after the real PrusaSlicer 2.7.2 slice and independent geometric assessment:

```sh
python -m tools.print_toolpath.audit --candidate-dir /path/to/candidate \
  --output /path/to/candidate/toolpath-audit.json
python -m unittest tools.print_toolpath.test_audit -v
```

The directory must contain `make.stl`, `resolved.ini`,
`make-ASSESSMENT_ONLY.gcode`, `slicer-qa.json` and `independent-audit.json`.
All three actual STL/profile/G-code SHA-256 values must match the successful
slicer receipt. The canonical resolved region profile must match its independent
assessment receipt. No file except the requested report is written.

Placement is the existing CPU runner's single-model command: no rotation or
scaling, `--center 110,110`, with the mesh minimum Z placed on the bed. The
auditor derives the translation from actual binary STL vertices rather than
trusting a cached bound. Source region coordinates use the independent
assessment's recorded scale and floor translation; fixed physical joint probes
scale their location while keeping their physical diameter.

The streaming parser follows XYZ and extrusion modes, extrusion resets,
retractions and per-feature width comments. It separates true positive XY
model extrusion from removable supports and auxiliary skirt/brim moves.
Unsupported arcs, coordinate systems, multiple tools, nonplanar extrusion,
unknown feature roles and unexpected versions cannot silently pass. Harmless
end homing is allowed; subsequent extrusion after homing is flagged.

Each configured cross-section uses bead centerline distances on a grid with
spacing at most 0.25 mm. Reports retain compact sampled layer rows, separate
model/support footprint fractions, absent-model intervals and local lower-layer
backing. A model-free span over 1 mm in a required material region requires
review. Model material in a configured clearance probe also requires review.
Model-connected layers are assessed independently of interleaved support-only
layers. Normal 20% infill is not required to occupy 100% of a CAD solid region.

Local components with no nearby lower model/support footprint are reported as
potentially unbacked components, not as proven globally disconnected islands:
connections outside a probe and deliberate bridges are not resolved. Model-free
probe spans indicate missing toolpaths in those probes; they do not by themselves
distinguish every designed void from a reconstruction defect. Selection of the
source-grounded regions remains part of engineering review. Actual deposited
width, adhesion, strength, printer calibration and material behavior remain
unmeasured. Every report keeps `printReady=false` and
`physicalPrintVerified=false`.

The scanner bounds file size, line count/length, layer and segment counts,
raster operations, execution time and report size. Exit 0 means the configured
computational screens passed. Exit 2 preserves either a completed
`REVIEW_REQUIRED` report or an incomplete `BLOCKED` report; neither means a
physical print was certified.

Prusa's primary documentation explains the distinction between
[infill](https://help.prusa3d.com/article/infill_42),
[supports](https://help.prusa3d.com/article/support-material_1698), and
[layers/perimeters](https://help.prusa3d.com/article/layers-and-perimeters_1748).
Support and model layers need not share identical Z positions, which is why the
backing screen keeps a bounded physical-height history instead of relying only
on the immediately preceding layer comment.
