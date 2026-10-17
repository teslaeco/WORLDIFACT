# WORLDIFACT — actual owner V3 recovery, 17 October 2026

## Current task and correction of the earlier record

The owner repeatedly authorized completing the two original-reference 3D models, using existing GitHub secrets and preserving manually configured infrastructure. Hoodie work is explicitly deferred until these models are finished. Deployment of the old gallery did not complete this request.

**VERIFIED:** inspection of the downloaded collector archive from [39017678399](https://github.com/teslaeco/WORLDIFACT/actions/runs/39017678399) identifies three actual Halloween files, not three diagnostic reports: raw/decoder.npz (321,705,128 bytes), raw/engine.json (1,633 bytes) and raw/original.glb (67,422,012 bytes; SHA-256 efc8f3a8972cb4f656bd84e86527a7621bf7bee31c9b26ec604cd458c02f9615). Its 13 Blender/scene/render outputs are missing. This supports checkpoint-first postprocessing, not immediate duplicate inference. The exact internal Blender exception is still UNKNOWN.

**VERIFIED:** the stage-one collector archive from [39010298706](https://github.com/teslaeco/WORLDIFACT/actions/runs/39010298706) lists all 16 ECOMECH files. GAME GLB is 80,649,596 bytes, SHA-256 83525f62b72a14cf547698a2ca5272be70f85eff31c656970d467b58985adacd. The earlier geometry review records 993,714 exported and 17,214,244 native triangles; material correction remains pending.

**VERIFIED LIVE READ:** [RunPod inventory 39022952225](https://github.com/teslaeco/WORLDIFACT/actions/runs/39022952225), at 09:55 UTC, used the existing Production secret successfully: zero Pods, zero network volumes, one endpoint configured for min=0 and none configured always-on. Runtime worker counts and provider invoice reconciliation were not part of this read. No resource was created or deleted.

## Executable recovery milestone

The source-recovery workflow accepts only a bounded main-branch envelope, reads 23 exact hash/size-pinned files in the two fixed job prefixes, preserves all original bytes and encrypts delivery to a new task-scoped public key. The private key remains local. No secret, plaintext private model or signed URL is published. No R2 write, GPU provisioning or provider inference is performed.

The first [source run 39023825811](https://github.com/teslaeco/WORLDIFACT/actions/runs/39023825811) refused the source configuration before any download because its filename validator omitted the hyphen in the genuine `scene-report.json`. This was reproduced locally against all 23 manifest entries and corrected without broadening the fixed R2 scope. New integration tests validate the actual complete source configuration and exact public recipient before live execution; fixed refusal codes are now retained safely. No model was overwritten or paid generation repeated. Actual transfer and geometry acceptance remain pending.

Next: recover and independently rehash the real source files; inspect original references; reproduce and fix Halloween postprocessing; correct ECOMECH materials without geometry substitution; create separate GAME/MAKE files and measured QA. Execution brief: [OWNER_QUALITY_EXECUTION_20261017.md](OWNER_QUALITY_EXECUTION_20261017.md).

## Not complete / not claimed

- No repaired MAKE model, approved material/process, physical fit or supplier approval is claimed.
- No new high-detail models have been deployed publicly by this recovery.
- The older public gallery remains older reduced-detail working copies.
- Any new paid attempt requires a reconciled remaining allowance or a separately approved overage; old claims must never be reset.
- Contest rules and entry status have not been rechecked during this model-recovery task.

## Previous evidence retained intact

The entire previous ledger is retained byte-for-byte as [history/CONTEST_STATUS.before-actual-v3-recovery-20261017.md](history/CONTEST_STATUS.before-actual-v3-recovery-20261017.md), original blob bb43a2fd5478a80828cea559bf9f66596e9bd70f. Older PREPARING/no-stage2 statements there are historical and superseded by the evidence above, not current status.

## OAuth brand ownership verification — 17 October 2026

**VERIFIED (repository only):** Google Search Console issued `google3b6fe4cd02f9c7ef.html` for the WORLDIFACT URL-prefix property. Its exact 53-byte body was received from the owner and added at `public/google3b6fe4cd02f9c7ef.html`; an automated test asserts the issued bytes. The Vite public assets convention and Cloudflare `assets.directory=./dist` make the root path the intended published location.

**BLOCKED (production verification):** The file is staged in a review branch and has not yet been deployed to `https://worldifact.xodobrox.workers.dev/google3b6fe4cd02f9c7ef.html`. Current production workflow contains a restrictive context-tools preflight, so neither merging nor running a generic deploy guarantees publication. Do not click Google Search Console Verify until the exact HTTPS path returns the expected body. This property verification does not itself publish Google OAuth branding; that is a separate Google Auth Platform review.

**SAFETY:** No Supabase project, Google OAuth client, auth callback, domain, or secret was changed in this branch. Production release requires the owner's separate approval and verified compatibility with deployed Worker configuration.
