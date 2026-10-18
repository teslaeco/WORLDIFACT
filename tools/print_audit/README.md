# Independent manufacturing audit

This read-only audit distinguishes closed surfaces from intended solid cores.
It never writes a model, calls a provider or certifies a physical print. It
supports GLB (meters, Y up, node transforms retained) and STL (explicitly assumed
millimeters, Z up). A separate 3MF export/reimport gate remains necessary.

Dependencies: NumPy, SciPy, trimesh and embreex. Fixture tests additionally use
scikit-image, already present in the existing manufacturing CPU workflow.

```sh
python -m unittest tools.print_audit.test_audit
python -m tools.print_audit.audit candidate.glb \
  --profile tools/print_audit/robot_front_core_profile.json \
  --region-offset-mm 0 0 2.9749999046 \
  --output independent-audit.json
```

The example offset is only correct for the source-bound `core-v2` candidate.
Read the candidate's own floor translation and confirm registration before
applying a profile. Probes for another object or reconstruction require a
separately reviewed profile; copying robot coordinates cannot certify it.

The source-bound robot profile uses the source's grounded millimeter frame. It
checks previously measured cavity centers, small surrounding core volumes and
selected hand/limb gaps. The report records the exact profile and translation.
These are explicit hypotheses, not an exhaustive anatomical segmentation. The
2.5 mm wall target is retained from the prior robot assessment; a different
process target requires an explicit new profile, never silently relaxed logic.

`robot_front_fdm_detail135_profile.json` is an explicit second process profile:
1.35 mm small-detail chords, corresponding to three nominal 0.45 mm extrusion
widths with a 0.4 mm nozzle, plus sampled continuous 4 mm neck/wrist cores and
6 mm ankle cores. It keeps the 2.5 mm comparator in every thickness report.
The official [Prusa modeling guide](https://help.prusa3d.com/article/modeling-with-3d-printing-in-mind_164135)
provides the nominal width rationale. A continuous modeled core is not the same
as solid filament fill or mechanical strength; actual perimeters, infill,
orientation, slicer output and physical testing remain separate. Select this
profile explicitly; it never overwrites the older 2.5 mm profile.

For a uniformly enlarged candidate, `--region-scale 1.2` scales registered
anatomical points/regions, and `--region-offset-mm 0 0 SCALED_FLOOR_TRANSLATION`
applies the final translation. The report retains both transforms and the
resolved profile hash. Load-path regions tagged `physicalSizeFixed` move their
centers with the model while retaining their physical 4/6 mm diameters; wall
thresholds and sampling distances are not scaled. The allowed scale is 1–1.3.

The tool checkpoints topology, dense horizontal sections, material/empty region
probes and local thickness in a JSON report. Exit 0 means only that configured
checks passed; exit 2 means rejection or an unassessed required gate. The
`printReady` field always remains false. Exceptions retain an incomplete report.

Sections report nested contours and convex-envelope deficits. An exterior-open
C-shaped hollow can have no nested contour; explicit material probes catch that
case. Convex deficits can also represent intended concavity, so they are evidence
for review rather than an automatic whole-body filling instruction. Region
sampling and face-normal chords are bounded approximations, not proofs of the
continuous global minimum wall or full cavity absence. Missing ray hits fail the
thickness gate rather than disappearing from the denominator.

All faces are retained for analysis, with exact-position welding only. Structural
checks cover every component and do not hide parts by selecting the largest one.
Self-intersections remain explicitly unassessed by an exhaustive triangle-pair
test. The actual slicer, support removal, fidelity and physical printing are
separate gates. Never promote this report into supplier acceptance.

`compare_sections.py` plots authentic, registered triangle-plane sections from
two meshes and writes a hash-bound JSON receipt. Example:

```sh
python -m tools.print_audit.compare_sections --reference old-make.glb \
  --candidate current-make.glb --reference-offset-mm 2.27499985695 \
  --candidate-offset-mm 2.9749999046 --output actual-sections-comparison.png
```

`compare_front_surface.py` measures actual visible-front depth changes on six
source-bound robot patches. It excludes the base and rays without qualifying
original front surfaces. This is a scoped depth comparison, not a global
nearest-surface/Hausdorff or visual-fidelity certificate. Both comparison CLIs
accept `--candidate-scale`; offset is the actual **post-scale** floor translation.
Plotting requires Matplotlib and never launches a browser.
