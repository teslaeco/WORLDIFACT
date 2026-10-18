# Oracle ↔ RunPod H100 ↔ R2 ↔ WORLDIFACT: staged integration (18 October 2026)

## Actual architecture and evidence

- **Cloudflare WORLDIFACT:** existing authentication, credits, Stripe and portal routes. Its studio service already uses a server-side Oracle endpoint and bearer token. The current code in `server/platform.ts` and `server/studio.ts` must not be replaced by a synthetic/mock generator or secret-bearing browser request.
- **Oracle:** existing v33-style Studio/Blender jobs and durable SQLite/runtime. It should become the owner of **one original stable job ID and one idempotent dispatch fence**, storing reference hashes, immutable user/account ownership, current status and final result references before any paid provider execution.
- **RunPod:** ephemeral H100 (SM90) serverless execution, zero warm workers when idle, no uncontrolled Pod. Actual image/weights/licenses must be reviewed separately. Current H100 v1 produced a real GLB but its engine used a single frontal image, not true multi-view conditioning. Never claim that the new 4-view V2 model exists.
- **Cloudflare R2:** private immutable large source bundles and outputs. All files require create-only/immutable paths, SHA-256, size and durable receipt, then independent full-byte readback. Do not route 8K models through a small Oracle JSON/Cloudflare Worker payload.
- **WORLDIFACT preview:** read only explicitly signed/account-authorized output manifests; show GAME independently of MAKE, with **REAL/GENERATED** provenance only for actual providers and **printReady=false** until verified.

## What is implemented in this PR

`tools/oracle_h100_bridge/contract.py` is a **pure metadata validation library** for a future Oracle controller, with matching offline negative tests. It binds:
- One fresh UUID4 and SHA-256 scope (cannot reuse the consumed v1 job).
- One existing, immutable Oracle receipt SHA; owner identity remains secured server-side and is NOT placed in browser payloads.
- The exact three owner-supplied reference image hashes. Corrected-foot four-view PNG is canonical; cinematic and turnaround graphics are guidance, not additional calibrated observations.
- Explicit `TRUE_MULTIVIEW_4` engine contract. This is a gate requiring real engine evidence, **not proof** any current pipeline has implemented multi-view.
- No paid dispatch and no automatic retries in the metadata contract; actual paid authorization, RunPod create/run API and ledger reservation must be audited separately.
- A strictly ordered progress state machine. A claimant-supplied checkpoint string does NOT establish independent R2 or Oracle evidence; only a trusted backend may create a checkpoint after actual storage verification.
- Complete allowlisted GAME files (raw decoder, original GLB, final GLB, BLEND, QA and 8 renders), optional all-or-none MAKE files. Missing files, cross-job sources and malformed hashes are rejected.

The review workflow requires no Production secrets, does not start a provider, and makes no Cloudflare/Oracle/RunPod mutations. A passing unit test is **not** proof that Oracle VM has been updated.

## Installation sequence — do NOT jump to GPU

1. Read-only Oracle health/runtime version through the existing authenticated tunnel and current VM evidence; confirm installed SHA, open/finished jobs, disk, free space, backups, active worker/tunnel, stage and ledger state. The desktop bridge is currently offline, so the source in this repository is **not** proof of an installed Oracle release.
2. Prepare a single scoped Oracle server-side entry point for a new job. Authenticate owner/account on Cloudflare; persist original request ID, references, exact image bytes or private references and idempotent claim before any spend/points hold. Reject duplicate active jobs and ambiguous/failed previous paid dispatch rather than generating again.
3. Store the private new reference pack in R2 with create-only semantics; verify all SHA-256 hashes using actual R2 data and masks/camera review. Never embed user PNGs/keys in public git or logs.
4. Confirm commercially usable multi-view weights and backend against four distinct source views. Do not send the old single-front TRELLIS.2 to H100 pretending it consumes the full reference.
5. Read live RunPod endpoint inventory, H100 pool availability and rates, current outstanding resources, model image digest and user-approved per-job cost/time ceiling. Reserve points only once. Start one on-demand H100 and save original decoder, source GLB, GAME, BLEND, eight renders and reports to private R2 with immutable receipts.
6. If RunPod times out, provider output is unknown, R2 is inconsistent or Oracle restarts: keep the same job and durable receipts, do not send a second paid POST. Clean up the **exact owned** GPU even on failure; independently reconcile all output bytes afterward. Never leave H100 idling while downloading or awaiting human visual acceptance.
7. Compare all real output views to corrected-foot reference. After approval, publish GAME and separate unapproved MAKE status through the preserving WORLDIFACT release. Actual FBX/OBJ/BLEND files and colors must be reopened and validated. Keep customer subscriptions/Stripe/Supabase/entitlements unchanged until separately scoped release tests pass.

## GO/NO-GO as of this PR

| Gate | Status |
| --- | --- |
| Existing WORLDIFACT ↔ Oracle source integration | **VERIFIED IN REPOSITORY**, not a new installed-VM check |
| Prior real H100 ↔ private R2 | **VERIFIED FOR V1**, does not qualify V2 |
| New owner 3-image references | **VERIFIED LOCALLY**, private R2 transfer **MISSING** |
| Server-side bridge metadata and offline tests | **IMPLEMENTED FOR REVIEW**, production connector still **MISSING** |
| Installed Oracle H100 job controller | **NOT VERIFIED / NOT INSTALLED BY THIS PR** |
| True 4-view commercially reviewed engine | **MISSING** |
| Paid V2 H100/Astra invocation | **NOT EXECUTED** |
| Current account points/Stripe billing changes | **NONE** |
| V2 downloadable model and live preview | **NOT GENERATED / NOT PUBLISHED** |

Do not merge a paid-activation flag, restart Oracle worker or production deploy without a separate reviewed release and explicit owner confirmation. Continue recording each milestone in `docs/CONTEST_STATUS.md`.

## Links

- Prior 8K source recovery: https://github.com/teslaeco/WORLDIFACT/actions/runs/39109098891
- Verified original FBX CPU export: https://github.com/teslaeco/WORLDIFACT/actions/runs/39122606518
- Three-source H100 V2 validation: https://github.com/teslaeco/WORLDIFACT/pull/363
- Oracle activation and safety runbook: docs/ORACLE_ACTIVATION_RUNBOOK_20261013.md
- Previous H100 quality and persistence lessons: docs/H100_V2_RECOVERY_CHECKPOINT_20261018.md
