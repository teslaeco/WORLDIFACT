# Bounded FDM section-core experiment

This is a separate, source-bound manufacturing derivative of the native-front
robot. It does not call a model provider, replace original assets, infer exact
CAD, or establish physical print approval. Source surfaces/textures remain stored
unchanged. New interior geometry and supports intentionally change MAKE.

The old whole-model 1.65 mm offset both softened details and left exterior-
connected internal passages. This pipeline instead forms an interior envelope
inside each connected horizontal cross-section. Connectivity uses only 1.4 mm
vertical context and 0.7 mm planar grouping. The convex envelope uses original
section samples, not the expanded grouping mask; there is no whole-body hull.

Protected physical boxes retain intentional hand/thumb air, while short internal
vertical interruptions of at most 3.5 mm are joined. This bound covers the measured
3.15 mm open torso band. Long arm/leg corridors remain empty. These reviewed boxes
are specific to this source and must not be applied blindly to another model.
All original surface voxels are retained. No component is silently discarded;
only close fragments (gap <=1.05 mm) can receive a reported local 0.9 mm bridge.

A small 0.35 mm surface backing, 0.7 mm hand backing, a base and 0.175 mm Gaussian
anti-aliasing complete the default candidate. Optional detail reinforcement uses
actual measured short-chord midpoints, a 0.9 mm first-pass radius and at most
two passes. The second pass can use the bounded 1.1 mm radius. Every candidate and its previous failure reports should be retained.

## Execution

Use isolated Python processes, persisting each stage before the next:

```sh
python tools/print_overnight/section_core.py SOURCE.glb OUT --phase grid
python tools/print_overnight/section_core.py SOURCE.glb OUT --phase surface
python tools/print_overnight/section_core.py SOURCE.glb OUT --phase thickness
```

If the wall screen actually fails:

```sh
python tools/print_overnight/section_core.py SOURCE.glb NEXT --phase refine --parent-candidate OUT
python tools/print_overnight/section_core.py SOURCE.glb NEXT --phase surface
python tools/print_overnight/section_core.py SOURCE.glb NEXT --phase thickness
```

Use `--reinforcement-radius-mm 1.1` for the second pass when the first still
fails. Do not automatically loop beyond the two permitted passes. A remaining failure is
reported, not hidden by changing the threshold. The threshold of 1.35 mm equals
three 0.45 mm extrusion widths for the provisional 0.4 mm nozzle profile;
load-bearing joints need separate examination. A normal-chord screen is not a
continuous minimum-wall certificate and can flag sharp corners. Every requested,
missing and short sample is reported.

The review variations `--backing-mm 0.55 --hand-backing-mm 0.9` and
`--scale-factor 1.2` are explicit geometric/physical variants of the same input,
not new paid generations. Use the flags during grid creation. Final coordinates
are millimetres in STL/3MF and metres, Y-up, in GLB. The report records the exact
source-Z translation and export scale. The 1.2 scale raises the figure including
base from about 203 mm to about 244 mm; actual printer clearance must be checked.

Dependencies used locally: Python 3, NumPy 2.3.5, SciPy 1.17.0,
scikit-image 0.25.2, trimesh 4.11.1 and embreex2.17.7.post7. The existing
`tools/runpod_worker/print_artifacts.py` writes the indexed millimetre 3MF. Expect
roughly 1–4 GiB peak RAM and isolate expensive phases. Grid limit 90 million voxels;
the shared3MF exporter has a two-million-face limit. Exceptions stop export and
must be retained as failures.

## Evidence and gates

`core-qa.json` and `repair-qa.json` are identical report aliases. They bind the
source hash, physical units, source voxel retention, inferred core changes,
protected air, actual topology, dimensions, every exported file SHA256 and the
all-face wall screen. `core-grid.npz` is an intermediate geometry checkpoint;
`thin-samples.json` supplies actual failed chord locations. Neither belongs in a
public source repository.

Independent checks must assess exported files, head/torso/limb material probes,
long intentional air corridors, dense cross-sections, actual slicer toolpaths and
actual neutral renders. Zero nested loops alone misses C-shaped open cavities.
A watertight shell alone is not a solid filled body. `printReady` and physical
printing acceptance remain false until the separate acceptance process is met.

Nine geometric counterexample tests cover an open shell, separate legs, protected
thumb air, thin/detached features, strictly local bridges, a short open torso band
versus a long intentional corridor, cavity area, units/origin and resource bounds.

```sh
python -m unittest discover -s tools/print_overnight/tests -v
```
