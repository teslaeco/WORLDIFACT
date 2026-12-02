# Validation recorded on December 2, 2026

The new evidence and gallery utilities passed 57 offline regression tests. These fixtures reject forged accessor counts, negative GLB node indices, truncated PNGs, duplicated decoded captures, wrong camera frames, stale source hashes, path escapes, missing views and unreviewed readiness claims. Actual preparation also passed for six generated models and 60 PNGs. This establishes file/receipt consistency, not final photorealistic acceptance.

| Check | Observed result |
| --- | --- |
| `python3 -m unittest discover -s tests/unreal_test -v` | 57 tests passed |
| Python compilation and gallery JavaScript syntax | Passed |
| Isolated pilot input | Eight Node tests passed; code review fixed CSP styling; offline pose placement measured. Physical controller and live WebGL remain unverified |
| Repository lint | Passed with existing warnings |
| `npm run build` | Passed |
| `npm run test:http` | Passed local HTTP checks |
| `npm run deploy:check` | Passed dry-run after build; no deployment from this command |
| Full `npm run verify` | Stalled after approximately 1,700 existing tests without a final summary; interrupted with exit 130. Not a complete passing run |
| GitLab latest checked pipeline 3144455246 | Runner never started; `ci_quota_exceeded` |
| GitHub workflow/status query | No runs or status checks returned at the time checked |
| Live gallery browser check | Root verified six model buttons, ten rendered views per asset, download links and switching between views after the missing `SkeletonUtils.js` dependency was supplied. Final desktop viewport and document scroll widths both measured 1,348px, confirming the scene image no longer overflows |
| Optional WebMCP | Module and argument/registration stub tests passed; the live browser reported no native WebMCP tools. Runtime integration unverified |
| Image-first selection | Live UI shows sampler/loom file sizes and changes rendered views without requesting full models |
| Live interactive 3D | Not verified: browser reported WebGL unavailable; image fallback worked |
| Unreal import or game | Not tested; engine installation blocked |

The initial gallery failed before module startup because current Three.js GLTFLoader required `utils/SkeletonUtils.js`. Preparation now includes it and checks transitive local module imports. Dynamic imports are caught, so unavailable 3D dependencies retain the rendered-view gallery and downloads. This is separate from testing real GPU rendering.

A visual browser inspection found the three music-device bottom views too dark despite valid, distinct PNGs. The rendering agent corrected their underside lighting and supplied new reviewed PNGs. The final six-asset catalog was regenerated from those files; image URLs include the source hash to refresh stale browser caches. This demonstrates why decoded-image checks cannot replace visual review.

Code is staged in [GitHub PR 526](https://github.com/teslaeco/WORLDIFACT/pull/526) and [GitLab MR 232](https://gitlab.com/xodobrox/worldifact/-/merge_requests/232). Neither main branch was merged by this change. Generated asset publication and engine testing have separate receipts.

The publication agent verified all 88 served files against staged byte counts and R2 digests, with no mismatches. The receipt identifies the exact deployed snapshot. Later local loading-cancellation refinements await the next publication; do not infer deployed byte equality from a source commit. Six standalone model GLBs contain 2,632,178 triangles; 60 model views and a separate music-shop scene are linked. The exact read-only Worker and sanitized receipt are under `../publication/`. The underlying generator's 48 MiB route limit remains unchanged; see `FULL_MASTER_STORAGE.md`.

Multipart transport tests additionally verify exact assembled bytes, size-only HEAD requests, private part isolation, backpressure, cancellation, and missing/short/oversized part failures. Ten build tests bind multipart metadata to catalog hashes and reject unlinked paths, reused keys, unsafe sizes, altered originals and symlink escapes. These checks cover the candidate streaming template; the deployed Worker remains identified by its separate receipt.

Independent review caught an equal-length part mutation gap before publication. The corrected builder hashes each exact original slice; the Worker pins expected R2 ETags on both HEAD and conditional GET. Added tests cover same-size mutation, stale GET, and cancellation races during pending fetch/read.

Staging rejects all symlinks, including aliases to an internal private part. This closes a second independently reproduced allowlist bypass.

The gallery supports multiple scene studies while retaining the legacy scene field. Separate textile close-ups do not count toward each model’s ten required views. Builder tests require current model hashes for detail links and exclude unlinked scene files. The coastal master preserves native 8K sources, while its inspection images explicitly disclose the 4K texture-cache limit and failed full 8K render attempts.

The guarded Unreal importer adds27 offline policy/adapter tests (including canonical returned paths and zero saves on escape), for57 Python tests total. Real preflight receipts cover the three music GLBs and corrected pilot. A clearly named FakeEditor verifies failure policy only; no test imports into Unreal. The root independently reviewed and reran all27 importer tests.
