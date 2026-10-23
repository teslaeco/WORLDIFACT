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
steps. Its GET-only forensic run `39916459682` confirms the job claim and provider
acceptance, but no `result.json` or `outputs/game.glb`; the dedicated endpoint
was absent. Actual invoice reconciliation remains outstanding. No duplicate
Earth request is justified by a green test run.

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

## Actual provider and site observations

The encrypted report from GET-only run `39920052159` was successfully retrieved
and decrypted locally. At 2026-10-23T07:46:51Z the supplied endpoint existed with
minimum workers 0, maximum 1, idle timeout 5 seconds, one THROTTLED worker,
zero running workers, and zero queued/in-progress jobs. The catalogue reported
H100 80 GB availability MEDIUM and RTX 4090 24 GB HIGH. These are time-bound
observations, not capacity reservations or proof of image compatibility.
The report's aggregate failure was due to unverified empty billing data for the
legacy endpoint; its endpoint/worker reads succeeded. Empty billing is not zero
cost. Private billing evidence stays outside the repository.

The owner-approved three HTTPS/443 diagnostic domains were saved additively:
`results-receiver.actions.githubusercontent.com`,
`productionresultssa10.blob.core.windows.net`, and
`worldifact.xodobrox.workers.dev`. Subsequent Actions artifact and log downloads
succeeded. WORLDIFACT `/api/studio/status` returns HTTP 403 with Cloudflare error
1010, so the site rejects this client; this is separate from Runpod capacity.
Do not attribute that response solely to the workspace allowlist or disable
site protection globally. The configuration tool still reports that publishing
its saved draft is required for persistence.

GitHub CLI log rendering returned an empty body for some successful commands;
direct authorized Actions log archive retrieval returned actual logs. CI run
`39925115944` on source `bb30e6b` passed all **2733 tests**, HTTP checks, production
build, foundation assembly and Cloudflare deploy dry-run. All six PR checks
passed. This does not represent a live production deployment.

## Multiple GPU profiles

`server/runpodProfiles.ts` selects a compatible, currently quoted deployment
from a server-provided catalogue. The caller supplies independently qualified
engine/image identity, workload support and per-GPU VRAM requirements. It
prefers available capacity within the attempt and remaining budget; low supply
can remain eligible. Unavailable supply, expired prices, insufficient VRAM,
unsupported composed scenes and mismatched images are refused. Two 24 GB GPUs
are not treated as one 48 GB device. Rates must include every GPU in the worker.

A durable owner/job binding prevents concurrent requests or restarts from
moving the same identity to another endpoint. An uncertain submission must be
reconciled on its original endpoint. This binding does not reserve money or
storage: the existing account coordinator still performs those admissions.
Worker minimum remains zero; a catalogue can contain several endpoint profiles
without paying for several permanently idle GPUs. Maximum workers and total
concurrency must be bounded by the existing funding coordinator before dispatch.

The 24/48/80 GB deployments in tests are fictional qualification fixtures, not
live capacity or new deployed endpoints. Neither this selector nor the transport
is connected to customer Studio yet. A single-image worker cannot be declared
qualified for the chess/Paris/desert multi-object scenes merely by adding GPUs.

Local validation: 16 routing/transport tests pass, including concurrent endpoint
selection and immutable binding after restart. The full local application suite
before this extension passed 2726 tests; one ISS test could not load a pinned
vendor file because its hydration host is unavailable here. Full local verify remains blocked by hydration; the complete GitHub CI build
and deployment dry-run are verified as recorded above. Live deployment remains
unperformed. No new five-model output, GPU allocation,
world DEM or customer preview is claimed.

Payments remain governed by existing verified billing code. A voluntary Stripe
support link in SUPPORT.md is not a credit purchase or a newly activated storage
subscription. An AI Earth globe is not a Copernicus DEM or a scientific world map.
