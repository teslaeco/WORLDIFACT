# Review the preserved remesh exports

These tools read the completed same-decoder qualification outputs. They do not
run inference, repair geometry, contact Runpod, or write to private storage.
Use separate fresh directories for each projection and appearance:

```sh
python tools/print_generation/review_outputs.py \
  --source-glb /private/project-0__geometry.glb \
  --geometry-report /private/project-0__geometry-report.json \
  --appearance neutral --variant project-0 \
  --output-dir /private/review/project-0-neutral \
  --blender /usr/bin/blender
```

For a PBR export, pass its actual `pbr.glb`, `--appearance pbr` and
`--texture-report` pointing to the matching worker texture report. The neutral
and PBR files remain separate TEST entries even when the texture bake completed.
A reported `GEOMETRY_MISMATCH_REVIEW` is retained, never silently relabeled as
the same neutral surface.

The caller must first authenticate the source checkpoint and report hashes
against the actual completed run and verify owned endpoint cleanup. The reader
then checks the GLB's exact byte count, SHA-256, position/triangle/winding
fingerprint and actual embedded PNG dimensions. It accepts only the worker's
bounded single-mesh, single-primitive, embedded-resource format. No external
buffer or image URI is loaded.

The staging directory receives `make.glb` as a byte-identical copy and a
`test-qa.json` assessment. This legacy gallery filename is not a MAKE approval.
Reports distinguish indexed topology from exact-position analysis that removes
UV seam indexing from connectivity measurements. All edge-sharing faces are
connected for component counting, including edges incident on more than two
faces. Vertex-only contact does not count as a face connection. Published GLB
bytes are never welded or altered.

Optional Blender rendering uses CPU, two threads, 48 samples, no denoising and
three views. It reconstructs the exact stored triangle buffers, preserves stored
normals/UVs and uses the embedded metallic/roughness material. Original glTF
Y-up coordinates receive only the proper inverse rotation to Blender Z-up.
Outputs are `make_front.png`, `make_three_quarter.png`, `make_back.png` and a
hash-bound `visual-result.json` containing appearance and geometry-mismatch
status. Render completion is asserted only after the actual images exist.

The normal Python stage requires NumPy, SciPy and Pillow. Blender only needs its
bundled NumPy: optional dependencies are not loaded by the rendering path.
No Blender installation is attempted by these tools. A missing executable or
render failure is an explicit incomplete rendering stage, with the original
reviewed GLB and topology report preserved.

```sh
python -m unittest tools.print_generation.test_review_outputs -v
```

Neither normalized model dimensions nor a clean edge-incidence screen establishes
manufacturing scale, filled cores, correct winding, nonintersecting surfaces,
wall thickness, usable toolpaths or a successful physical print. Reports always
keep `sliceCompleted=false` and `printReady=false` for this TEST path.
