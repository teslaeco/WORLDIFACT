# Test preparation while engine access is pending

This update adds source, offline tests and real local measurements. It does not publish a new gallery, replace any model, use a browser, start a GPU or start Unreal.

| Component | Evidence | Current boundary |
|---|---|---|
| Saved-asset audit | 32 offline contract/failure tests | UE 5.8.4 adapter is `prepared_not_engine_tested`; no actual editor audit exists yet. |
| Native host preflight | 12 policy tests; current preparation executor measured | Actual local result is blocked: engine/GPU unavailable, roughly 10 GiB RAM. It is not a RunPod measurement or a billing guard. |
| GLB material/UV/skin audit | 21 adversarial tests; actual 12-file audit and source hash recheck | Zero measured structural errors, six warnings. No target-renderer or photorealistic acceptance. |
| Flight candidate | 26 Node input/simulation tests; syntax and patch checks | Unpublished candidate, not a WebGL, physical-pad, aerodynamic or Unreal test. |

The integrated Python suite now passes **122 tests**: the prior 57 plus 32 saved-asset, 12 host and 21 GLB tests. The 26 candidate flight tests are separate from the eight previously recorded published-preview input tests; the candidate suite includes those input cases. No browser/GPU test was performed during this preparation stage.

The real GLB audit decoded 60 embedded images and inspected 5,928,295 finite unit normals. It found sampled collapsed UVs on 55 studio-monitor triangles, 1,988 lighthouse triangles, 2,080 viewing-binocular triangles and 12,264 curtain triangles. The microphone uses factor/material geometry without image textures; the pilot has a rig but no animation clips. These are actionable warnings, not a failed Unreal import. Separate UV candidates require independent geometry/material preservation and visual review before any publication.

The flight candidate fixes discarded elapsed time below 20 FPS, stale pause/resume time, terrain-following free-flight altitude, world-coordinate gate checks and held-input ownership. Point collision with an analytic height field ends an impact without a landing bonus. The 230 m AGL climb policy no longer snaps world altitude downward over a valley. This still does not provide capsule/building/wing collision or realistic aerodynamics. Original runtime sources under `public/test-unreal-worldifact/pilot-flight/` are unchanged.

Run the portable checks from the repository root:

```bash
python -m pip install --isolated -r tools/unreal_test/requirements.txt
python -m unittest discover -s tests/unreal_test
node --test tools/unreal_test/flight_candidate/*.test.mjs
node --check tools/unreal_test/flight_candidate/flight.mjs
```

For engine work, first run the [host preflight](../runtime_preflight/README.md), then the existing [guarded importer](../importer/README.md) only after a real engine installation and valid cost-control workflow. Run the [saved-asset audit](../post_import/README.md) after the actual import finishes. Its optional receipt comparison uses saved paths, not planned ones. No step here automatically starts a provider or enforces the USD 10 ceiling.

The [actual GLB report](../glb_preflight/AUDIT-FINAL.md), complete [JSON measurements](../glb_preflight/audit-final-21tests.json) and [validation receipt](../glb_preflight/audit-validation-receipt.json) are bound to the unchanged published GLBs. NumPy 2.3.5 and Pillow 13.0.0 are the versions used for these local measurements; dependency pinning makes offline CI repeatable.

Earlier repository-wide `npm run verify` remains **interrupted**, not passed. Earlier lint/build/HTTP checks/deploy dry-run results are historical; they were not repeated for this isolated tooling/candidate-only update. GitLab CI was blocked by `ci_quota_exceeded`; GitHub previously returned no workflows/statuses for the review head. Current provider status is reported separately after pushing. Neither main branch is merged.
