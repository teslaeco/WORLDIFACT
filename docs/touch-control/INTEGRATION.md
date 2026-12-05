# Touch Control integration

The new standalone package is `packages/touch-control/`. Its README describes
the user-facing beta and local extension installation. Run `npm ci`,
`npm run verify` and `npm run deploy:check` from that directory with Node 22+
and Python 3.11+. The dependency lock pins Wrangler 4.131.2. No root application
bundle or existing WORLDIFACT route is modified.

The `plugin-update/` directory within the package is a partial guarded overlay,
not an independently installable copy of the complete Oracle plugin. Its README
defines preservation and update requirements. The plugin update is a separate
authenticated operation; it does not install a browser extension.

The standalone package's verification passed with 26 editor/VM tests, nine
builder failure-path tests, six Worker/local HTTP tests, five syntax checks,
exact ZIP/source comparison, nine actual local HTTP file hashes/MIME checks and
a Wrangler dry-run with no bindings. These are preparation and transport checks,
not a claim of real Chromium installation, native IME, touch hardware, screen
reader behavior or access to a different browser session.

The preexisting root application's full `npm run verify` is outside the changed
package and was not rerun for this isolated UI. The earlier Unreal-task root
run was interrupted; it must not be presented as a passing full-application run.
GitHub/GitLab CI and live browser observations are recorded separately.

The deployment uses a dedicated Worker and only two newly created route IDs:
the exact `/tools/touch-control` path and `/tools/touch-control/*`. Both entry
spellings redirect to `/tools/touch-control/demo/`, retaining all relative URLs.
The Worker serves an explicit nine-file allowlist; it has no credentials,
external fetch, dynamic input receiver or bindings. Workers.dev and preview
URLs are disabled. The original Creator Mouse poster is copied byte-for-byte;
existing mouse source models, workshop, RunIcon and Unreal gallery are intact.

The package and two new draft reviews have independent main-branch bases from
each repository. Existing Unreal drafts #526 / !232 remain unchanged.

The parent independently tested the live public demo at a narrow viewport: panel
opening, ordinary typing, Backspace, Shift uppercase, Polish `ą`, proxy-pointer
drag and clicking another disposable text field passed. No protected field,
authentication tab, real Android touch or extension installation was tested.
The private account plugin was updated to 1.0.8 and all six overlay files were
read back exactly; previous file inventory/sizes were retained, without claiming
a bytewise re-audit of every preexisting skill. See `evidence/live-receipt.json`.
