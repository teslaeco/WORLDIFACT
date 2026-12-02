# Isolated test-gallery publication record

The `worker.mjs` snapshot is the read-only Worker identified by the deployment receipt and published for `https://worldifact.com/test-unreal-worldifact/`. Its explicit allowlist serves only the staged gallery files from the dedicated R2 prefix. It does not modify the main application or the existing flight route. The deployment receipt records six standalone models, 60 derived JPEGs, the music-shop scene and source-file hashes; the private Oracle archive path has been reduced to its filename.

`node tools/unreal_test/publication/test_worker.mjs` checks method, host and path isolation against a local R2 stub. These checks do not replace the live upload/hash/browser checks in the receipt. WebGL was unavailable in the test browser, so browser verification covers rendered-view fallback and downloads, not actual interactive GPU rendering or Unreal import.

`build_worker.py` reconstructs the explicit allowlist from a complete, deliberately prepared `site/` staging directory beside it and `worker.template.mjs`. The staging directory contains only approved public UI/vendor files and linked model/render/scene files. Keep private reference images, source videos, credentials and transfer chunks out of that directory. Asset binaries are not committed here. There is no automatic deploy command in this directory.

## Large original files

`worker.template.mjs` and `build_worker.py` also support a candidate multipart delivery path. A connector truncated one 152,936,776-byte rug upload; byte-count and hash verification rejected it before publication. No geometry reduction is used to solve that transport problem.

An optional `multipart-files.json` maps a catalog-linked GLB/BLEND path to `{parts:[{key,size}],size,sha256}`. Each key must live under the dedicated `private-parts/` prefix, each part is bounded at 64 MiB, and the manifest is bounded at 1,024 parts. The total length and SHA-256 must equal the catalog evidence; any staged whole file is stream-hashed too. These are explicit transport/manifest resource bounds, not a triangle limit. Part upload and whole-stream SHA-256 readback are separate publication prerequisites.

The Worker exposes only the original virtual URL. Private part URLs are absent from its public allowlist. It preflights every part's R2 metadata and returns 503 for missing or incorrect sizes. GET then opens one part reader at a time with backpressure and bounded chunks; cancelling the response cancels the active reader and does not fetch remaining parts. HEAD reads metadata only and reports the full Content-Length. A part disappearing after preflight or yielding an invalid length aborts the stream, because an already-started 200 response cannot become a 503. It never silently substitutes partial geometry. HTTP byte ranges are not implemented; downloads receive the full original response.

`catalog.supplementary_files` may explicitly authorize an additional original, such as a separate seated pilot used by the isolated flight preview. Each record requires a safe relative `path`, byte `size` and `sha256`, all verified against staged bytes. Unlinked model/render/scene files remain excluded. No private source photographs or transfer chunks belong in public staging.
