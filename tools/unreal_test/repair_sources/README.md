# Reproduce the recovered original repairs

These are the exact Blender scripts used for the original MCC/PV review on December 2, 2026. They operate in a dedicated rendering environment: mount immutable input GLBs at `/input/mcc/model.glb` and `/input/pv-wheel/model.glb`, and a separate writable output directory at `/work`. Expected source SHA-256 values are hardcoded. Never mount a live production asset directory as `/work`.

Run the MCC sequence with Blender 4.3.2 and its bundled NumPy:

```sh
blender --background --python repair_and_capture.py -- mcc
blender --background --python finalize_review.py -- mcc
```

The first pass removes only zero-area faces, preserves vertices and surviving surfaces, UVs, material slots and split normals, reimports the exported GLB, and renders six cardinal plus four diagonal views. The finalizer packs textures, measures before/after image differences, fully decodes the rendered views, writes a contact sheet and produces portable manifests. It is idempotent for a completed hash-matching receipt.

For the separate PV material upgrade, keep `pv_material_upgrade.py` beside `upgrade_pv_and_capture.py` in the mounted `/work` script directory, then run:

```sh
blender --background --python /work/upgrade_pv_and_capture.py
blender --background --python finalize_review.py -- pv-wheel
```

The PV pipeline preserves original geometry and original UV data. Inspection found collapsed source UV faces, so the new physically scaled photovoltaic material uses a separately authored UV channel. Export checks require both coordinate channels and explicitly bind the new maps to the new one. Native authored 4096px base color/ORM/normal maps do not upgrade unrelated original 512px metal maps. These are visual asset repairs, not electrical or photovoltaic performance certification.

The actual expected hashes, triangle counts, per-object checks, render parameters, output hashes and limitations are recorded in adjacent repair receipts and the public catalog. Engine import remains untested. Run `python3 tools/unreal_test/prepare_gallery.py ...` against the finalized manifests for the same GLB/PNG/source-binding validation used by the gallery. The scripts do not start paid compute or deploy anything.
