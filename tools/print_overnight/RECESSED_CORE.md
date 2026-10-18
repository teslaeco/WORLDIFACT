# Source-bound recessed-core experiment

This experimental path is separate from the frozen `section_core.py` control.
It uses the same original GAME hash, physical registration, protected hand
regions and bounded resource profile. It creates a manufacturing derivative;
it does not alter the original GLB, reproduce exact CAD, call an AI provider or
establish print acceptance.

The control fills connected horizontal section envelopes. That removes large
internal voids but can also place new material across recessed panel detail.
`recess_core.py` instead sets the inferred body core inward by a declared 0.9 or
1.5 mm. It connects actual source surface voxels to the nearest inset core using
inward ribs no longer than 3 mm. The source surface, small backing and declared
hand treatment remain. Enclosed voids and short internal interruptions are
filled; long exterior recesses and the protected hand region are excluded from
whole-core inference. All original source occupied voxels must be retained.

The inset improves measured relief but is not itself proof of visual fidelity.
Its initial exports can contain weak local joints or detached fragments. These
failures are retained and tested, not omitted from the evidence chain.

## Reproduction

Use isolated processes and new output directories. The optional local source
voxel cache is identity-pinned; omit it for an independent fresh reconstruction
from the immutable source bytes. Dependencies and limits match the control.

```sh
python tools/print_overnight/recess_core.py SOURCE INITIAL --phase grid --core-setback-mm 0.9
python tools/print_overnight/recess_core.py SOURCE INITIAL --phase surface
python tools/print_overnight/recess_core.py SOURCE INITIAL --phase thickness
python tools/print_overnight/recess_core.py SOURCE REPAIR1 --phase refine --parent-candidate INITIAL --reinforcement-radius-mm 0.9
python tools/print_overnight/recess_core.py SOURCE REPAIR1 --phase surface
python tools/print_overnight/recess_core.py SOURCE REPAIR1 --phase thickness
python tools/print_overnight/recess_core.py SOURCE REPAIR2 --phase refine --parent-candidate REPAIR1 --reinforcement-radius-mm 1.1
python tools/print_overnight/recess_core.py SOURCE REPAIR2 --phase surface
python tools/print_overnight/recess_core.py SOURCE REPAIR2 --phase thickness
python tools/print_overnight/recess_core.py SOURCE FINAL --phase joints --parent-candidate REPAIR2
python tools/print_overnight/recess_core.py SOURCE FINAL --phase surface
python tools/print_overnight/recess_core.py SOURCE FINAL --phase thickness
```

Measured local refinement requires a real short-chord failure and remains capped
at two passes. The fixed `joints` stage is a separate, single physical load-path
operation. It requires a source-bound two-pass parent and refuses repeat use.
It declares nominal 4 mm wrist cores at source XY (-40,-1) and (40,-1) mm, over
source Z 107.5–115.5 mm. A 0.35 mm radial allowance covers voxel discretization
and export anti-aliasing. The radius is therefore 2.35 mm before physical scale.
The operation cannot change any protected hand-region voxel. These fixed
regions are specific to this source and must not be reused for another model.
Mechanical strength and the complete joint shape still need independent checks.

The final report retains `refinementPass: 2`, declares `wristLoadPaths`, hashes
the parent model and repair receipt, and records the added volume. The precise
registration is `(groundedSourceZ + floorTranslationMm) * exportedScaleFactor`;
both translation and scale are in each final repair report. GLB is metres,
Y-up; STL and 3MF are millimetres, Z-up. Both report aliases, `make.glb`,
`make.stl`, `make.3mf`, the intermediate grids and all earlier failure evidence
must be preserved. Grid archives receive complete integrity and source-retention
readback; plot PNGs receive complete decode before final placement.

## Exterior comparison

`fidelity.py` casts four orthographic first-hit grids of 256 by 512 rays. It
compares the registered original with the actual exported derivative and an
optional registered baseline. Base geometry and a stated lowest foot band are
excluded. Matched outward-facing source hits, added projection gaps, outer
silhouette changes and missing hits are reported separately.

```sh
python tools/print_overnight/fidelity.py --source-game SOURCE --candidate FINAL/make.glb --repair-report FINAL/repair-qa.json --output COMPARISON
```

For a baseline, supply its actual GLB, pre-scale floor translation, scale and
label using the declared CLI arguments. The saved plots are actual depth and
first-hit triangle-normal measurements, with no invented texture or geometry.
First-hit displacement is directional visibility, not nearest-surface or
Hausdorff distance. Occlusion, fragmented reference panels and inconsistent
source winding limit interpretation. No global fidelity pass is inferred from
an average or silhouette score.

## Separate acceptance gates

Independent topology, filled core/joint probes, dense sections, intended air
corridors, all-face short-chord screening, actual slicer/toolpath evidence and
real neutral render inspection remain separate. A few known arm air probes do
not certify every arm-to-body gap. A normal-chord test is not a continuous
minimum-wall certificate; remaining short samples or missed rays stay visible.
`printReady`, physical print verification and physical strength verification
remain false. No provider order or physical print has been performed here.
