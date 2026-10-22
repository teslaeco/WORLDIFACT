# WORLDIFACT H100 recovery evidence — 2026-10-22

**Scope:** read-only reconstruction of existing production/GPU history. This document does not dispatch inference, deploy code, change entitlements, read or modify user models, or claim that five new models exist. Evidence is from the linked GitHub workflow run/job logs and current `main`.

## Source of truth

- Audited `main`: `06743d532c55f77163b02fb0e6a6ae36ac818063` on 2026-10-22.
- P0 scope and unresolved gates: [#445](https://github.com/teslaeco/WORLDIFACT/issues/445).
- Five pending **text-only** acceptance jobs: [#452](https://github.com/teslaeco/WORLDIFACT/issues/452), [#453](https://github.com/teslaeco/WORLDIFACT/issues/453), [#454](https://github.com/teslaeco/WORLDIFACT/issues/454), [#455](https://github.com/teslaeco/WORLDIFACT/issues/455), [#456](https://github.com/teslaeco/WORLDIFACT/issues/456). These are GitHub issues, **not provider submissions**.
- Current storage groundwork: [PR #463](https://github.com/teslaeco/WORLDIFACT/pull/463) and [PR #464](https://github.com/teslaeco/WORLDIFACT/pull/464) are merged, but do **not** prove that R2 admission is enabled on every production writer.

## Verified H100 lifecycle

| Stage | Evidence | Observation |
| --- | --- | --- |
| Early H100 execution | [run 39069183817](https://github.com/teslaeco/WORLDIFACT/actions/runs/39069183817) | Execute, cleanup and collect jobs succeeded on 2026-10-17. Does not prove current customer text-to-3D. |
| Existing operator + library release | [run 39557987118](https://github.com/teslaeco/WORLDIFACT/actions/runs/39557987118) | `reviewed_head` and `release` succeeded on 2026-10-21. |
| General3D pilot | [run 39560615327](https://github.com/teslaeco/WORLDIFACT/actions/runs/39560615327), job `119090752835` | `COMPLETED`, 23 output artifacts, durable receipt, no automatic paid retry. |
| Independent cleanup | Same run, job `119099000299` | `deleted=true`, `alreadyAbsent=true`, `identityLookup=true`. |
| Existing result recovery | [run 39563410137](https://github.com/teslaeco/WORLDIFACT/actions/runs/39563410137), job `119099907306` | `EXISTING_RESULT_VERIFIED_AND_SEALED`, 18 files, 335,075,541 bytes, `providerCalls=0`, `r2Writes=0`. |
| Current pipeline publish | [run 39739172664](https://github.com/teslaeco/WORLDIFACT/actions/runs/39739172664), job `119692055849` | **Failure**: `PIPELINE_RELEASE_SCOPE_NOT_VERIFIED` before credential setup; this did not prove a new deployment. Preserve the one-time release guard. |

### Exact one-shot receipt (safe identifiers only)

```json
{
  "githubRunId": "39560615327",
  "jobId": "d36f2ef3-0dc8-4a60-bcec-8362b4cab896",
  "providerId": "219e4e42-c3ea-4c8d-92d8-87e0b91d5473-u1",
  "providerStatus": "COMPLETED",
  "status": "MODEL_SAVED_REVIEW_REQUIRED",
  "resultSha256": "7deb9d30f60b2caf0ed703c5e146827413fa9ec31b2b57c1cab72c0245393ccb",
  "artifactCount": 23,
  "observedGpuPool": "ADA_80_PRO",
  "historicalQuotedRateUsdPerHour": 4.79,
  "maxModeledGpuUsd": 6,
  "operatorReservationCents": 2000,
  "actualProviderInvoiceUsd": null,
  "automaticPaidRetry": false,
  "cleanup": {"deleted": true}
}
```

The price is a **historical quote, not today's price and not an invoice**. The run's budget reserved $20 total ($6 GPU, $14 storage); the actual Runpod provider invoice remains unknown. The operator's `runpod_once.py` checks a pinned image, GPU catalogue rate, existing pods/endpoints, `min=0/max=1` worker policy, private R2 source and mask bytes, immutable R2 claims, returned provider ID and explicit cleanup. Container was `ghcr.io/teslaeco/worldifact-runpod3d@sha256:71ef1ee205d5ca4704650a73b6a463323d20b261dd578e15170a93fc9a991299`. Do not provision that old image for new native text-only requests without independently verifying installed model/version/license and source semantics.

### Actual generation route, not an assumed one

`tools/general3d/runpod_once.py` loads a prepared immutable job from private R2, verifies actual `reference.png` and `mask.png` bytes and their hashes, reserves the operator budget, creates a temporary Runpod Serverless endpoint, submits **once** and polls by acknowledged provider ID. Worker retains artifacts in R2 before endpoint deletion. This is an image-conditioned workflow. The imported gallery record explicitly states `geometryEngine: microsoft/TRELLIS.2-4B`, `conditioning: single-image` and `planner: no-astra-image-conditioned` in `server/importedModelLibrary.ts`. It **cannot** be relabeled native TEXT → 3D. The official Microsoft TRELLIS.2 model card reports MIT for the model, but transitive dependency licenses and any replacement text-native engine need individual clearance.

### Original download: still open

- Imported original GLB: 149,081,120 bytes; one original 8K map: 83,414,076 bytes.
- [PR #446](https://github.com/teslaeco/WORLDIFACT/pull/446) introduced **source-only** 4 MiB ranged download with one-time 1 MiB downgrade after repeated non-JSON 503s. Merged does not imply deployed and verified.
- Prior authenticated tests could complete a subset of original ranges but not full-file download. Cloudflare aggregate `exceededResources` is not evidence of which limit an individual request exceeded.
- **Acceptance gate:** authenticated owner download of each original through production, complete streamed SHA-256 equal to its R2 manifest, 8K texture pixel size verification, preserved small-preview functionality, denied cross-owner requests, and a recorded production Worker version/SHA. Do not regenerate or rewrite the originals to treat HTTP 503.

### Quota and PRINT safety

- R2 planning target is **1000 GB decimal**. Historical audit finding of 912 objects / approximately 8.67 GB is user-provided/previously reported and **not independently re-inventoried in this session**.
- Funded quota groundwork exists in `server/storageQuota.ts` and `server/r2QuotaLedger.ts`; admission must be fenced against **all** existing storage writers and initialized with complete verified inventory before enabling real entitlements. Creator 2 GB, Pro 10 GB, Studio 20 GB, paid 1500-point top-up +2 GB for no longer than twelve months. Promotional/admin points are not funded evidence.
- `server/printReleaseGate.ts` returns `printReady: false` even for geometry/slicer candidates pending independent review. No 3D print-ready claim without Blender manifold/intersection/wall-thickness checks, true millimetre-scale STL/3MF and actual slicer results with R2 evidence.
- The connected Supabase integration currently enumerates only `cube-chess-512-ai`. **No WORLDIFACT schema or entitlement writes are authorized there.**

## GO / NO-GO matrix, 2026-10-22

| Operation | Gate | State |
| --- | --- | --- |
| Reuse historical source, operator, worker, R2 naming | Source and run logs above | **VERIFIED for audit/reuse; no source rebuild needed** |
| Retry historical job ID/provider POST | Unique old ID + durable completion | **NO-GO: forbidden duplicate** |
| First new paid native text-to-3D pilot | Verified text-conditioned engine + licenses, accurate **current** Runpod price, reconciled prior operator reservation/invoice, owned account, idempotent claim, fresh distinct maximum $6 authorization | **BLOCKED** |
| Remaining four new paid jobs | Successful first pilot, observed true cost/quality, independent fresh per-job caps | **BLOCKED** |
| Original GLB / 8K production download closed | Actual signed production complete-byte hash | **MISSING** |
| Customer quota allocations | Live verified paid receipts, complete R2 inventory, all writers fenced, transaction/global headroom | **MISSING** |
| Full production release | Reviewed new head, exact CI, accepted safety gates, approved guarded release path, external smoke and rollback | **BLOCKED** |
| Five MAKE / PRINT_READY assets | Independent measured geometry/slicing/owner approval | **MISSING** |

**Safe next sequence:** Reconcile actual Runpod invoice and current inventory **read-only**; identify a licensed native text-conditioned implementation on existing GPU without POST; reproduce original download 503 and collect per-invocation outcome; then use a separate approved one-shot $6 maximum only when preflight passes. Never automatically retry an ambiguous paid POST, delete existing assets, or treat green CI as end-to-end production proof.

**This report is audit evidence, not deployment evidence.** No paid Runpod or OpenAI calls, R2 writes/deletes or production releases were initiated by this report.

## Live authenticated Runpod inventory — follow-up 2026-10-22

The owner approved recovery of the existing Runpod account connection, and [PR #467](https://github.com/teslaeco/WORLDIFACT/pull/467) was safely squash-merged to `main` as `e7efe1992af27fadeeb55691ed599cc22c634801` after successful PR CI. Its [Production GitHub Actions job 39744811281](https://github.com/teslaeco/WORLDIFACT/actions/runs/39744811281) completed with `verified=true`, **only four allowed GET requests** and `GPUWorkerCreated=0,paidInference=0`, using the existing protected `RUNPOD_API_KEY` secret. No other provider mutation was attempted.

| Live 2026-10-22 Runpod field | Authenticated observed value |
| --- | --- |
| H100, 80 GB Serverless | **$4.79/GPU-hour**; MEDIUM (separate H100 80 GB entry LOW) |
| A100, 80 GB Serverless | **$2.72/GPU-hour**; LOW |
| L4, 24 GB Serverless | **$0.69/GPU-hour**; LOW |
| Existing serverless endpoints | **1**, scale-to-zero, zero always-on workers |
| Existing Pods | **0**, running **0** |
| Existing network volumes | **0** |
| New GPU / billable inference from this observation | **0** |

A 40-minute H100 ceiling at this **quoted GPU rate alone** is $3.1933 before any other provider/storage/billing overhead. It is **not an invoice**, not a 40-minute price guarantee and not proof of an installed text-capable container. The previous paid pilot's actual provider invoice remains unknown. Account ownership and private storage secrets were not copied out.

**Verified native TEXT→3D candidate:** Microsoft's original [TRELLIS](https://github.com/microsoft/TRELLIS) explicitly publishes `TrellisTextTo3DPipeline` and [TRELLIS-text-large](https://huggingface.co/microsoft/TRELLIS-text-large), with MIT-listed model weights. This is distinct from installed **image-conditioned TRELLIS.2**. Microsoft explicitly cautions that its native text variant is generally less creative/detailed than image-conditioned generation. Also, optional/runtime CUDA rasterization modules have **different licenses**: e.g., NVIDIA `nvdiffrast` license restricts commercial use, so no new commercial native-text runtime is declared qualified until the full export dependency graph and its alternatives are audited. None of the five private models has been generated by this discovery.


## Actual Runpod Serverless billing GET — 2026-10-22

The official GraphQL billing query attempted in protected [run 39747018262](https://github.com/teslaeco/WORLDIFACT/actions/runs/39747018262) failed with sanitized `RUNPOD_BILLING_READ_UNAVAILABLE_OR_UNSUPPORTED`; no GPU or resource changes.

We switched to Runpod's documented **REST v1** endpoint `GET /billing/endpoints` with `startTime=2026-10-21T00:00:00Z`, `endTime=2026-10-22T00:00:00Z`, `bucketSize=hour` and `grouping=endpointId`. [PR #469](https://github.com/teslaeco/WORLDIFACT/pull/469) passed CI, squash-merged as `fee10c81982c6faadf2c9aee61ec0662718e7245`, and GitHub [Production action 39747869490](https://github.com/teslaeco/WORLDIFACT/actions/runs/39747869490) succeeded with `RUNPOD_API_KEY` secret:

| Provider-returned daily Serverless summary | Value |
| --- | --- |
| Date and timezone | 2026-10-21 UTC |
| Hour-bucket billing rows for date | **1** |
| Total charge across ALL Serverless endpoints for date | **USD 0.525119** |
| Total billed worker time | **393 seconds** |
| GPU jobs created and resource/R2 mutations | **0** |
| Exact prior H100 job's invoice proven? | **NO** |

The earlier H100 provider receipt says `executionTime=651447ms`, `delayTime=590809ms`; those cannot directly be reconciled to 393 charged seconds without separately correlating the billed endpoint/worker and date cutoffs. **Never present USD 0.525119 as the proven individual job invoice or as the cost of one proposed native TEXT→3D generation.** Historical approved operator budget USD 20 is a reservation, not an invoice.

Runpod REST v1 deprecation deadline is 2026-11-15, so use REST v2 after source verification for ongoing billing. The newer 2026-10-22 H100 catalogue quote remains USD 4.79/hour, with one scale-to-zero endpoint, no pods and no network volumes; no new paid work.

