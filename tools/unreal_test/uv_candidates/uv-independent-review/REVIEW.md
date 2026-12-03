# Independent UV candidate review — 2026-12-02

These are isolated, unpublished candidates. No engine import, GPU, browser, or publication was used for this review. A narrow repair acceptance does not accept an entire asset as photorealistic.

| Candidate | Independent binary result | Visual review | Remaining check |
|---|---|---|---|
| Lighthouse | 1,966 collapsed text-cap UV triangles repaired; 22 deliberately retained nanometric bevel slivers. All 76,788 triangles preserve expanded non-UV attributes, materials, transforms, image bytes, and healthy UV exactly. | **Pass for the targeted text-cap artifact only.** Both the plaque view and letter macro were inspected before/after. The contour-like dark bands on the letter fronts disappear while the lettering outline, layout, shadows, and surrounding plaque retain their appearance. | 22 slivers remain; target-engine tangent generation and full-asset acceptance remain open. |
| Viewing binoculars | 2,054 collapsed text-cap UV triangles repaired; 26 deliberately retained nanometric bevel slivers. All 148,808 triangles preserve the same invariants. | **Pass for the targeted text-cap artifact only.** Coin-label and operator-panel pairs show the banding removed from letter faces, without a visible new gap or changed lettering outline. | 26 slivers remain; target-engine tangent generation and full-asset acceptance remain open. |
| Linen curtain | All 12,264 collapsed sampled-UV triangles repaired; zero remain. All 999,884 triangles preserve expanded attributes and the same invariants. | **Visible improvement remains unaccepted.** The 55 mm macro pair shows a subtle difference confined to the narrow side strip. I see no gross silhouette, stitch-placement, or new black-seam regression, but the pair does not establish a perceptible material-quality improvement. | Target-engine tangent generation and further visual acceptance remain open. |
| Studio monitor (previous review) | 55 repaired triangles; zero remain. Exact GLB invariants independently verified by another reviewer. | **Inconclusive:** the two diagnostic PNGs are pixel-identical. This is not evidence of visible improvement. | Engine/visual acceptance; editable candidate BLEND custom-normal discrepancy remains documented, so the exact GLB is the primary candidate. |

## Independent checks

`check_uv_pairs.py` uses a separate strict GLB decoder, not the repair generator's parser. It reads the published source files and isolated candidates, expands every triangle corner through its indices, and compares all non-UV attributes bit-for-bit. It also checks primitive material assignments, node/scenes/skin/animation/material/texture/sampler metadata, original encoded image bytes, and healthy UV corners. UV changes are permitted only on previously collapsed triangles, and modified triangles must have noncollapsed UV afterward. The thresholds match the diagnostic: doubled UV area at most `1e-14`, nonzero doubled geometric area greater than `1e-20`.

The actual-byte report passed for all three reviewed files. No TANGENT attribute exists in any of them. The target importer still needs to generate and verify a tangent basis consistent with the new UVs.

All eight coastal render files were decoded and SHA-256 verified against their receipts; their source/candidate GLB hashes match the actual reviewed binaries. Each before/candidate pair has identical recorded camera and sampling settings. The render script uses the same lights, world, seed, and rendering setup for the pair. All eight images were individually inspected.

The two curtain images were likewise decoded and hashed; their source BLEND hashes match the frozen manifest. The render script applies the same camera, lights, seed, samples, and original materials. The editable-master preservation claims were read from its Blender proof; this review's own binary decoder verifies the exported GLB, not Blender's internal modifier evaluation.

| Pair | Changed pixels | Mean absolute channel difference (0–255) |
|---|---:|---:|
| Lighthouse plaque | 45,064 | 0.1230454861 |
| Lighthouse letter macro | 174,467 | 0.5080666667 |
| Binocular coin label | 68,855 | 0.1762461806 |
| Binocular operator panel | 73,580 | 0.1909416667 |
| Curtain selvedge macro | 30,989 | 0.0172363636 |

The curtain changed-pixel bounding box is x=508–590, y=0–1099 in its 1100×1100 images. Numerical image differences are supporting evidence, not a visual pass by themselves.

## Reproduction

Run without optimized Python so invariant assertions are enabled:

```bash
python check_uv_pairs.py --workspace /path/to/workspace --output /new/path/actual-byte-check.json
```

Expected layout: `publication/site/models/{lighthouse,viewing-binoculars,linen-curtain}/`, `coastal-uv-candidates/`, and `curtain-uv-candidate/`. The command only reads source/candidate assets and writes a new report. It neither renders nor publishes anything. `actual-byte-check.json` and `curtain-render-check.json` bind this review to exact hashes and measured counts.

The overall candidate status remains `candidate_pending_visual_and_engine_review`; no original or published model was replaced.
