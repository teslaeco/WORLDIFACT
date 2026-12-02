# Isolated test-gallery publication record

The `worker.mjs` file is the exact read-only Worker published for `https://worldifact.com/test-unreal-worldifact/`. Its explicit allowlist serves only the staged gallery files from the dedicated R2 prefix. It does not modify the main application or the existing flight route. The deployment receipt records six standalone models, 60 derived JPEGs, the music-shop scene and source-file hashes; the private Oracle archive path has been reduced to its filename.

`node tools/unreal_test/publication/test_worker.mjs` checks method, host and path isolation against a local R2 stub. These checks do not replace the live upload/hash/browser checks in the receipt. WebGL was unavailable in the test browser, so browser verification covers rendered-view fallback and downloads, not actual interactive GPU rendering or Unreal import.

`build_worker.py` reconstructs the explicit allowlist from a complete, deliberately prepared `site/` staging directory beside it and `worker.template.mjs`. The staging directory contains only approved public UI/vendor files and linked model/render/scene files. Keep private reference images, source videos, credentials and transfer chunks out of that directory. Asset binaries are not committed here. There is no automatic deploy command in this directory.
