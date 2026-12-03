# Validation recorded on December 2, 2026

The new evidence and gallery utilities passed 57 offline regression tests. These fixtures reject forged accessor counts, negative GLB node indices, truncated PNGs, duplicated decoded captures, wrong camera frames, stale source hashes, path escapes, missing views and unreviewed readiness claims. Actual preparation passed for 12 models and 120 PNGs: ten models were checked on local bytes, and the same validator checked the two recovered originals on their actual Oracle bytes. This establishes file/receipt consistency, not final photorealistic acceptance.

| Check | Observed result |
| --- | --- |
| `python 3 -m unittest discover -s tests/unreal_test -v` | 57 tests passed |
| Python compilation and gallery JavaScript syntax | Passed |
| Isolated pilot input | Eight Node tests passed; measured offline seat placement and real fallback render. Live Start loaded the correct module, then failed at WebGL context creation; the 1200×1100 fallback remained visible. Physical controller and gameplay remain unverified |
| Repository lint | Passed with existing warnings |
| `npm run build` | Passed |
| `npm run test:http` | Passed local HTTP checks |
| `npm run deploy:check` | Passed dry-run after build; no deployment from this command |
| Full `npm run verify` | Stalled after approximately 1,700 existing tests without a final summary; interrupted with exit 130. Not a complete passing run |
| GitLab latest checked pipeline 3144510448 | Runner never started; `ci_quota_exceeded` |
| GitHub workflow/status query | No runs or status checks returned at the time checked |
| Live gallery browser check | Final v7: 12 model controls, 120-view footer, rug 152.9 MB and macro, front-to-bottom switching with 900px image, both scene images loaded. Viewport/document widths both 1348px. See root-browser-qa.json for exact observations and limits |
| Optional WebMCP | Module and argument/registration stub tests passed; the live browser reported no native WebMCP tools. Runtime integration unverified |
| Image-first selection | Live UI shows sampler/loom file sizes and changes rendered views without requesting full models |
| Live interactive 3D | Not verified: browser reported WebGL unavailable; image fallback worked |
| Unreal import or game | Not tested; engine installation blocked |

The initial gallery failed before module startup because current Three.js GLTFLoader required `utils/SkeletonUtils.js`. Preparation now includes it and checks transitive local module imports. Dynamic imports are caught, so unavailable 3D dependencies retain the rendered-view gallery and downloads. This is separate from testing real GPU rendering.

A visual browser inspection found the three music-device bottom views too dark despite valid, distinct PNGs. The rendering agent corrected their underside lighting and supplied new reviewed PNGs. The final six-asset catalog was regenerated from those files; image URLs include the source hash to refresh stale browser caches. This demonstrates why decoded-image checks cannot replace visual review.

Code is staged in [GitHub PR 526](https://github.com/teslaeco/WORLDIFACT/pull/526) and [GitLab MR232](https://gitlab.com/xodobrox/worldifact/-/merge_requests/232). Neither main branch was merged by this change. Generated asset publication and engine testing have separate receipts.

The final publication agent verified all 174 allowlisted files against staged byte counts and R2 digests, with no mismatches. Twelve standalone GLBs contain 10,054,774 triangles. The catalog links 120 model views, three separate textile close-ups, two scene studies and the isolated pilot preview. The exact deployed read-only Worker and sanitized receipt are under `../publication/`. The underlying generator's 48 MiB route limit remains unchanged; the isolated gallery streams the 152.9 MB rug without decimating it. See `FULL_MASTER_STORAGE.md` for the separate production migration proposal.

Multipart transport tests additionally verify exact assembled bytes, size-only HEAD requests, private part isolation, backpressure, cancellation, and missing/short/oversized part failures. Ten build tests bind multipart metadata to catalog hashes and reject unlinked paths, reused keys, unsafe sizes, altered originals and symlink escapes. These checks cover the candidate streaming template; the deployed Worker remains identified by its separate receipt.

Independent review caught an equal-length part mutation gap before publication. The corrected builder hashes each exact original slice; the Worker pins expected R2 ETags on both HEAD and conditional GET. Added tests cover same-size mutation, stale GET, and cancellation races during pending fetch/read.

Staging rejects all symlinks, including aliases to an internal private part. This closes a second independently reproduced allowlist bypass.

The gallery supports multiple scene studies while retaining the legacy scene field. Separate textile close-ups do not count toward each model’s ten required views. Builder tests require current model hashes for detail links and exclude unlinked scene files. The coastal master preserves native 8K sources, while its inspection images explicitly disclose the 4K texture-cache limit and failed full 8K render attempts.

The guarded Unreal importer adds 27 offline policy/adapter tests (including canonical returned paths and zero saves on escape), for 57 Python tests total. Real preflight receipts cover the three music GLBs and corrected pilot. A clearly named FakeEditor verifies failure policy only; no test imports into Unreal. The root independently reviewed and reran all 27 importer tests.

The final publication staging directory also passed the real importer preflight for all 12 model GLBs. The sanitized receipt is `../importer/evidence/gallery-preflight.json`; no Unreal module or editor was executed.

The new original/master archive was independently reconstructed on Oracle from77 verified parts:275,680,156 bytes, SHA-256 `24f0f298436e71948d40c497f59a1523e340b0ee2709cfdba3b15c301ee81dc3`, and47/47 extracted payload files matched their hashes. See `../publication/new-master-archive-verification.json`. The final consolidated Oracle serving directory contains all174 published files, totaling1,028,930,289 bytes; every SHA-256 matches the published manifest. The deployment receipt records the final12-model snapshot.
