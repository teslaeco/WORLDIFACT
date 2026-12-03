# Isolated test-gallery publication record

The `worker.mjs` snapshot is the read-only Worker identified by the deployment receipt and published for `https://worldifact.com/test-unreal-worldifact/`. Its explicit allowlist serves only the staged gallery files from the dedicated R2 prefix. It does not modify the main application or the existing flight route. The deployment receipt records 12 standalone models, 120 derived JPEGs, three macro renders, two scene studies, the isolated pilot preview and source-file hashes; the private Oracle archive path has been reduced to its filename.

`node tools/unreal_test/publication/test_worker.mjs` checks method, host and path isolation against a local R2 stub. These checks do not replace the live upload/hash/browser checks in the receipt. WebGL was unavailable in the test browser, so browser verification covers rendered-view fallback and downloads, not actual interactive GPU rendering or Unreal import.

`build_worker.py` reconstructs the explicit allowlist from a complete, deliberately prepared `site/` staging directory beside it and `worker.template.mjs`. The staging directory contains only approved public UI/vendor files and linked model/render/scene files. Keep private reference images, source videos, credentials and transfer chunks out of that directory. Asset binaries are not committed here. There is no automatic deploy command in this directory.

## Large original files

`worker.template.mjs` and `build_worker.py` support the deployed isolated multipart delivery path. A connector truncated one 152,936,776-byte rug upload; byte-count and hash verification rejected it before publication. No geometry reduction is used to solve that transport problem.

An optional `multipart-files.json` maps a catalog-linked GLB/BLEND path to `{parts:[{key,size}],size,sha256}`. Each key must live under the dedicated `private-parts/` prefix, each part is bounded at 64 MiB, and the manifest is bounded at 1,024 parts. The total length and SHA-256 must equal the catalog evidence; the staged whole file is required and each exact ordered slice is stream-hashed into its own SHA-256 and expected R2 ETag (MD5 for these ordinary single-object uploads). These are explicit transport/manifest resource bounds, not a triangle limit. Part upload and whole-stream SHA-256 readback are separate publication prerequisites.

The Worker exposes only the original virtual URL. Private part URLs are absent from its public allowlist. It preflights every part's R2 size and pinned ETag, returning 503 for mismatches. Each GET uses Cloudflare's documented `onlyIf.etagMatches` condition and checks the returned ETag again, so a same-size replacement between HEAD and GET cannot silently substitute different bytes. This trusts R2's ETag/object consistency; independent whole-stream SHA-256 readback remains the publication proof. GET then opens one part reader at a time with backpressure and bounded chunks; cancelling the response cancels the active reader and does not fetch remaining parts. HEAD reads metadata only and reports the full Content-Length. A part disappearing after preflight or yielding an invalid length aborts the stream, because an already-started 200 response cannot become a 503. It never silently substitutes partial geometry. HTTP byte ranges are not implemented; downloads receive the full original response.

`catalog.supplementary_files` may explicitly authorize an additional original, such as a separate seated pilot used by the isolated flight preview. Each record requires a safe relative `path`, byte `size` and `sha256`, all verified against staged bytes. Unlinked model/render/scene files remain excluded. No private source photographs or transfer chunks belong in public staging.

R2 conditional-read semantics: https://developers.cloudflare.com/r2/api/workers/workers-api-reference/ (checked December 2, 2026). Runtime tests include same-size ETag mutation, failed conditional GET and cancellation while either R2 GET or a body read is pending.

## 3 December release

The public gallery includes the Estuary GT and Solar Coast Train with ten views apiece, the render-only tartan waistcoat, and the forty-two-cell canopy. Open the browser coast or flight from the gallery, or download the 25 MB native coast project. Only the microphone currently carries a native 5.8.4 import receipt. The exporter builds a ZIP with an independently checked GLB, an Editor Python importer and a project file in the browser.

The public-files manifest and Oracle receipt record the verified delta against the 2 December inventory. The deployed R2 gallery serves large released assets separately from this source repository. The web demos load those assets from the canonical gallery. For the native project, use the linked ZIP for a complete runnable source tree including meshes. The repository copy under `tools/unreal_test/native_coast/` contains code and build settings.
