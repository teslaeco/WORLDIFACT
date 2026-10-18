# Actual MAKE previews and overnight test gallery

The owner's 19 October request authorizes publication of existing tests and new
paid tests until 05:00 local time. The root operator controls paid execution,
private object reads, publication and release verification. This component does
not call any generator or deploy a Worker.

## Observed presentation and geometry problems

The public `/robot-front-print-v2/` page presents the 991,118-triangle textured
GAME. Its MAKE export is marked refused. The later repaired MAKE existed only
in the delivered archive, so the public page did not show the geometry described
in that delivery. A separate actual MAKE preview is required.

Independent overnight cross-section review also found residual internal empty
regions in the earlier 1,788,844-triangle MAKE, including its torso and head.
Watertight topology and a completed PrusaSlicer toolpath did not establish that
these regions were filled. The earlier MAKE must be displayed as a comparison
test requiring further geometry repair, with physical-print and final quality
approval false. Its existing source artifacts remain preserved.

## Implementation and public routes

`tools/print_gallery/build.py` creates only a new `print-tests` directory:

- `/print-tests/` — central gallery, ordered by the operator's measured test list.
- `/print-tests/robot-front-make-v1/` — the actual earlier MAKE, with explicit
  internal-void warning, genuine MAKE renders and geometry downloads.
- Future measured candidates use `/print-tests/<id>/`, separate from their
  original GAME and all previous revisions.

The model page opens MAKE geometry, not GAME, and always identifies the selected
derivative. The original textured GAME remains an explicit comparison link.
The gallery links the native-front, four-view and first H100 existing previews.
No old page or asset is replaced by this package.

The runtime reuses the existing same-origin Three.js loader, camera, disposal,
embedded-resource guards and verified transport from the H100 viewer. Its
`createViewport` function is exported in a package-local copy; the existing
deployed viewer remains byte-for-byte unchanged. Large GLB, STL, 3MF and BLEND
files are transported in ordered chunks of at most 20 MiB, retaining their exact
full-file SHA256. Render PNGs are genuine model outputs, never generated images
pretending to be screenshots.

Every page separates topology, cavity assessment, wall probes, actual slicing
and physical-print evidence. The earlier MAKE is labelled **residual internal
voids / further repair required** even though its topology and slice succeeded.
All print, visual, physical-print and supplier approvals remain false. The
resolved slicer profile is hash-bound to the slice and its displayed values are
checked against the actual INI file. Infill is explained accurately: it occupies
model material regions, not arbitrary model-defined empty cavities.

An additional `TEST` mode permits genuine failed or unsliced GPU exports to be
compared without inventing MAKE success. It requires an actual bounded embedded
GLB, a report binding its exact SHA256 and `FAILED_GEOMETRY` or `UNSLICED` status,
plus genuine neutral renders bound to that same GLB. TEST pages offer only the
experimental GLB, expose no STL/3MF/print-profile files and show wall, cavities,
slicing and physical printing as unverified. Their cards appear with the retained
generation tests, below MAKE derivatives. A fixture is never a public robot test.

## Required input

`make_input.py` creates the first private operator manifest from the already
authenticated delivery directory. This operator manifest contains local paths
and must not be copied into public assets. `catalog.json`, each public
`manifest.json` and the publication receipt contain only public roles, local
public URLs and curated checks; private object keys and local paths are excluded.

```sh
python tools/print_gallery/make_input.py \
  --make-dir "$RUNNER_TEMP/existing-make" \
  --baseline-version f626baa1-667a-436c-a975-e0a641870d79 \
  --output "$RUNNER_TEMP/print-gallery-input.json"
python tools/print_gallery/build.py \
  --input "$RUNNER_TEMP/print-gallery-input.json" \
  --output "$RUNNER_TEMP/print-gallery/print-tests" \
  --receipt "$RUNNER_TEMP/print-gallery/receipt.json"
```

For the initial MAKE, privately materialize these exact existing files:
`make.glb`, `make.stl`, `make.3mf`, `make.blend`, `make_front.png`,
`make_three_quarter.png`, `make_back.png`, `repair-qa.json`, `slicer-qa.json`,
`visual-result.json` and `resolved.ini`. The BLEND/renders/visual receipt come
from the successful lighting-only visual-v2 revision; geometry, slicer and INI
come from the final refined-2 CPU result. Existing R2 receipts bind each file.
No private key is needed in CI and no model generation is repeated.

Each additional model entry has:

- `id`, `title`, `summary`, `kind: MAKE`, original public `sourceGameUrl` and
  exact `sourceGameSha256`.
- `geometryReport`, `slicerReport`, `renderReceipt`, `resolvedProfile`, each
  `{path, bytes, sha256}`. Geometry must bind all three geometry exports; the
  slice must bind that STL; renders must bind that GLB.
- `assets`: `glb`, `stl`, `threeMf`, `blend` file records plus `renders` entries
  `{view, file}`, using actual front / back / side / three-quarter PNGs.
- `profile`: process/material, nozzle, layers, perimeters, infill percentage and
  pattern, supports, brim, and provisional-printer status.
- `cavityAssessment`: `status`, `summary`, `method`, `reviewedAt`. Allowed states
  are `RESIDUAL_INTERNAL_VOIDS`, `SCREENED_NO_LARGE_INTERNAL_VOIDS`, `UNASSESSED`.
  A screen result is not a global wall or physical-print certificate.

The builder decodes the actual GLB to verify triangle count and physical scale,
including the report's Z-up mm to glTF Y-up meters conversion. It verifies all
selected bytes before copying, validates PNG pixels, and rejects missing reports,
contradictory thickness counts, substituted STL input or changed resolved profile.

## Additive production composition

The initial confirmed baseline is Cloudflare version
`f626baa1-667a-436c-a975-e0a641870d79`, produced by publication `39169385973`.
The publishing operator must inspect the actual production version first. If it
changed, reconcile the active editor and current release; do not deploy stale
composition or reset another editor's application changes.

Reuse the existing successful `robot-front-print-publish-once` assembly with one
important change: the native-front package is now part of the **preserved**
baseline. Compose the pinned application source `50825a0632979e6e14bd74ff1ba0204eb977226b`
and owner overlay `34b0a0fe616436e8bd9e436837ba41ba5fd73767`, build the pinned
foundations, then copy the retained H100, four-view and native-front packages.
Compare all 514 existing static assets and 12 routes against live GET bytes
before adding `dist/print-tests`. The existing authenticated R2 publishers can
reproduce their exact prior model packages without inference.

Only after that comparison, copy the new gallery directory, run the required
application verification and deployment check, perform a Worker dry run with
the existing preserve-variables/secrets/billing configuration, and recheck the
production version immediately before deployment. A changed version must stop
the release rather than overwrite it. The existing `worldifact-production`
concurrency group should be retained.

After publication, the existing `checkCompatibleMccRelease` verifier must verify
the full composed static inventory and existing routes against actual HTTP GETs.
Additionally GET the new gallery and every child directory page and compare its
body to the corresponding built `index.html`. Bind the real deployed version,
all static hashes and page GET results to the gallery receipt. An expected URL,
successful build or upload alone is not evidence of a live model.

For subsequent tests, the operator must include the existing `print-tests`
package in the next preserved baseline, retain previous child-page/assets byte
for byte and explicitly review any central gallery-index/catalog change. Do not
re-run the first-release workflow against its original version guard. A new
production change requires a current version guard and reconciled baseline.

## Verification performed locally

- Six Python tests passed: exact chunk reassembly, fingerprints, changed inputs,
  private/source-path rejection, symlink rejection and no-overwrite behavior.
- Eight Node contract tests passed: false approvals, cavity omissions, wall-probe
  contradictions, another STL's slicer report, unsafe URL/source roles, missing
  transport chunks, manifest size limits and HTML fallback rejection.
- Initial actual MAKE package built successfully: 23 static files, all at most
  20 MiB. Public GLB SHA256 remains
  `ef64bafccecdb0c148b4cb056784ed68b168d8845e0685bb63d268679046829c`.
  Its actual decoded geometry has 1,788,844 triangles and the measured physical
  dimensions. The generated model manifest passed the browser runtime's input
  contract in Node, with `RESIDUAL_INTERNAL_VOIDS` and all approval flags false.
- Browser/device visual acceptance remains **BLOCKED** by the existing browser
  restriction; no browser or CI-browser workaround was used.

Run focused tests with:

```sh
python -m unittest tools.print_gallery.test_build -v
node --test tools/print_gallery/test_model.mjs
```

Root must run the required `npm run verify`, `npm run deploy:check` and actual
release GET gates after integrating the material changes. This document records
prepared code and local checks; it does not claim publication.

## Prepared one-time publication workflow

`.github/workflows/overnight-print-gallery-publish.yml` is prepared but no
activation marker was created by this component. Its only trigger is the first
addition of `ops/OVERNIGHT_PRINT_GALLERY_PUBLICATION_20261019.json` on the reviewed
branch, with `github.run_attempt == 1`. It uses the existing production concurrency
group and environment. No GPU, Astra, generation or supplier credential is
provided to the workflow.

`materialize.activation_template(candidates)` returns the marker structure for
root review; it does not save or activate anything. Each CPU candidate is:

```text
{
  variantId: the exact CPU result id,
  receipt: { key: private per-variant result.json, bytes: exact raw length,
             sha256: exact raw remote receipt SHA256 },
  model: {
    id, title, summary, sourceGameUrl, sourceGameSha256,
    profile: the actual resolved pilot profile,
    cavityAssessment: the independently reviewed state and limitations
  }
}
```

Per-variant CPU receipts are read from the existing job's manufacturing namespace
at `overnight-fdm-20261019-v1/<variantId>/result.json`. The materializer selects
the exact variant, checks its source hash, topology/slice/render evidence and
`printReady: false`, then follows only that receipt's `finalFiles` records that
also occur in its authenticated full file inventory. Artifact names retain their
extensions; exact `model/stl` and `model/3mf` MIME types are accepted only for
their corresponding file types. Unknown types or prefix escapes are refused.
Current IDs are `robot-core-detail-200` and `robot-core-strong-240`; existence and
success must be confirmed from their actual completed receipts before activation.

The immutable prior MAKE recipe reads 10 pinned file artifacts and two pinned
result receipts. The visual receipt is remote `visual-v2/result.json`, not the
pretty-printed encrypted delivery filename. `S3Store.create_json` writes compact
UTF-8 JSON. Its expected exact serialization of the authenticated delivery object
is 2,011 bytes / SHA256
`a6ef6598403a1aae27c1164888b34ffaf6e8a47d46608676001fbc9045694632`;
the CPU result is 10,885 bytes / SHA256
`6d06c2bbd329f6a64d77d8738f9206f10c0b47b81d2270381634033127fec054`.
These are fixed expected identities, not a claim of a fresh read: the publication
materializer must compare the actual private GET bytes exactly. It will refuse
different length, hashes, reordered/reformatted JSON or substituted artifacts.
There is no hash bypass or fallback to a different result.

`release_guard.mjs` verifies both the Cloudflare deployment ID and 100% single
version before and immediately before publication. `add_to_release.py` snapshots
every existing output file, refuses an existing `print-tests` directory, copies
only the receipt-bound gallery package and confirms all old file hashes remain
unchanged. New private reports or unrelated files cannot be added. The workflow
copies all three old robot packages before asserting the 514-asset / 12-route
live baseline. Full-release GET verification then includes every new file;
`verify_pages.mjs` additionally checks direct gallery/child directory URLs against
the built HTML and rejects SPA fallback pages. Final receipts contain real
deployment identity, exact public inventory and direct-page checks.

Additional tests passed: source/receipt hash and prefix restrictions, exact MIME
matching, preservation of old files, forbidden private additions, split/partial
Cloudflare deployments, concurrent deployment-ID changes, and TEST-mode refusal
of invented manufacturing files or successful slicing. Current focused totals:
13 Python and 14 Node tests.
