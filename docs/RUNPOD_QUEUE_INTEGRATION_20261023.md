# Runpod queue integration — 23 October 2026

Status: server transport implemented and tested with fixtures; **not wired to
customer generation or deployed**. No new inference was requested by this change.

## Verified integration gap

The owner's endpoint is `s461jvmhr256g3` (WORLDIFACT-3D-FLEX). Its screenshot
identifies image digest beginning `d303d66`, zero running workers and requests,
one throttled worker, minimum workers 0, maximum workers 1, idle timeout 5 seconds.
The screenshot is an observation at its capture time, not a current API read.

Repository provisioning sets `ENABLE_RUNPOD_WORKER=false`. The worker contract
requires an account/job identity, immutable private reference PNG and mask,
planner evidence, settings and bounded budget. The console's generic
`{"input":{"prompt":"Your prompt"}}` example does not satisfy that contract.
Current customer Studio POST routes still call Oracle; the presence of a Runpod
endpoint does not connect it to the customer application.

The requested new Dragon is explicitly authorized by the owner and supersedes
the earlier instruction against regeneration. Preserve the original and use a
distinct immutable revision. The earlier native Dragon used H100; describing
another run of the same Shap-E image as an upgraded engine is unsupported.

Latest inspected main `621c563ba921cc3b3ec539530f8f1102c8793376` also contains a
separate paid Earth attempt, run `39912935397`, with failed inference and cleanup
steps. That run must be reconciled before any duplicate Earth request or budget
availability assertion. Later green test runs are not proof of another inference.

## Implemented transport

`server/runpodQueue.ts` is an internal server primitive. It provides:

- fixed Runpod API origin; server-only credentials; no cross-host redirects;
- bounded `GET /health`, asynchronous `POST /run`, and `GET /status/{id}`;
- durable transactional one-POST claims bound to owner, request, endpoint and
  input fingerprint, including safe handling of simultaneous submissions;
- at most USD 6 modeled GPU admission per attempt, checked against an externally
  reconciled remaining allowance; provider timeout and TTL attached to the job;
- no paid retry after a lost acknowledgement, process restart or provider error;
- original source and budget identity checks, immutable caller snapshots;
- `COMPLETED` kept separate from artifact verification and gallery acceptance.

This is not a public route or a replacement payment ledger. The caller must
first use the existing account entitlement/budget coordinator, validate the full
worker-specific contract, reserve output storage and verify the input hashes.
The caller must supply a current provider rate and reconciled remaining budget.
The numeric modeled cap is not a guaranteed provider invoice ceiling.
Do not enable an alternate unmetered submission route or bypass existing
generation reservations. Polling cannot mint funds or release uncertain costs.

## Remaining connection work

1. Read live endpoint health, settings, image identity, compatible GPU supply and
   current prices; verify retained paid Earth results and endpoint cleanup.
2. Qualify the actual inference path. TRELLIS.2 is image-conditioned; a
   text-to-image-to-3D workflow must disclose that fact. The existing Shap-E text
   worker is experimental and does not establish complex-scene/8K acceptance.
3. Wire prepared GPU input into existing Studio admission, persistent scheduling,
   quota reservation and private R2 result verification. Keep minimum workers 0
   for scale-to-zero; GPU use for inference does not require always-on workers.
4. Only after actual size/hash/GLB/material checks, import a separate owner model
   and preview into the existing library. Preserve prior models and point records.
5. Verify private same-account download and cross-account denial, then protected
   site rollout and actual request acceptance. Do not label an HTTP health response
   or an offline fixture as a completed model.

An authenticated GET-only observation was dispatched as run `39920052159`.
Its source/CI checks passed; provider observation failed and an encrypted report
was retained. The cloud workspace currently cannot retrieve the Actions log or
artifact hosts. No provider mutation was performed by that observation.
The owner was asked to allow only the three exact HTTPS/443 hosts needed for
log/artifact reads and live site checks; no network change has been applied.

Payments remain governed by existing verified billing code. A voluntary Stripe
support link in SUPPORT.md is not a credit purchase or a newly activated storage
subscription. An AI Earth globe is not a Copernicus DEM or a scientific world map.
