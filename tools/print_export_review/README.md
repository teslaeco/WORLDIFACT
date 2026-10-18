# Actual saved decoder export previews

This additive CPU job reads the four exact neutral/PBR GLBs saved by GPU run
39175914342, verifies its run-specific cleanup, terminal inventory and source
checkpoints, and renders the actual saved geometry and embedded textures. It
does not call Runpod, OpenAI, remeshing, texture generation or another inference.
The existing source objects and prior models remain untouched.

`make.glb` is a byte-identical copy of each saved export. The coordinates remain
normalized with no physical print scale assigned. Exact-position welding is
analysis only. Nonmanifold geometry and PBR/neutral geometry mismatches remain
visible failures. These are TEST gallery records, never MAKE or print approvals.

The fixed matrix contains `remesh-project-0-neutral`, `remesh-project-0-pbr`,
`remesh-project-03-neutral` and `remesh-project-03-pbr`, at most two running
concurrently. Each has one immutable claim, a new manufacturing prefix, content
hash object keys, stage checkpoints and a final receipt. The frozen CPU store,
download, process-group timeout and recipient-public-key sealing helpers are
reused. No private key is needed by the job; Actions receives ciphertext only.

The three real Blender Cycles CPU views are front, three-quarter and back at
768 by 960 pixels, 48 samples, without denoising. Original embedded 8192-pixel
textures are read as supplied, without resampling the source export. The render
receipt binds the exact GLB and PNG hashes. No slicer is called because these
exports have no assigned manufacturing units and fail geometry qualification.

The operator bounds each candidate to 2,400 seconds, including a 120-second
delivery reserve. Assessment is bounded to 600 seconds, rendering to 1,800,
with the shared elapsed budget taking priority. It refuses a start less than
45 minutes before the owner's 03:00 UTC deadline. The workflow has a 50-minute
cap including setup/delivery. Four variants need two waves, at most about
100 minutes of wall time and 200 runner-minutes, with no GPU cost. Models are
33–241 MB; each job keeps the existing 256 MiB per-object and 2 GiB total
durable storage limits. Typical peak RAM should be below the standard runner's
7 GiB, but an actual render failure is retained as partial evidence.

Create the reviewable activation template from the independently verified
private collection, without activating it:

```sh
python -m tools.print_export_review.execute --activation-template /absolute/verified/review
python -m unittest tools.print_export_review.test_evidence tools.print_generation.test_review_outputs tools.print_cpu.test_evidence
```

The separately reviewed first addition of
`ops/OVERNIGHT_DECODER_PREVIEW_RUN_20261019.json` is the only activation trigger.
Subsequent edits and reruns are refused. The template pins source/result/cleanup,
all four inputs and execution-code hashes. Root owns activation and publication.

Receipt location:
`jobs/<source-scope>/<source-job>/manufacturing/decoder-export-preview-20261019-v1/<variant-id>/result.json`.
`finalFiles` contains `make.glb`, `test-qa.json`, `visual-result.json` and three
`make_<view>.png` records with exact key/bytes/SHA/MIME. `files` is the durable
inventory, `sourceSha256` is original GAME lineage, and `sourceGlbSha256` is the
specific saved neutral/PBR export. This is the existing gallery TEST contract.
