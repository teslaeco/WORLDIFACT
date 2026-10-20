# Live Oracle P0 incident audit — 2026-10-19

**Mode: VERIFIED READ-ONLY.** The owner reconnected Desktop Commander 0.3.0 to the original `eu-amsterdam-1` Cloud Shell. The resident `cloud_shell_incident_probe.py` and `incident_probe.py` were byte-compared with reviewed GitHub sources (trailing newline only differed). The exact-UUID probes used the existing trusted SSH key, read-only SQLite, schema checks and `quick_check`. The original IDs remain private; no customer prompt, reference, owner identity, signed ticket or token is committed here.

## Oracle evidence

| Finding | Earlier incident | Later incident |
| --- | --- | --- |
| `admissions.phase` | `blocked` | `staged` |
| `admissions.preparations` | 0 | 0 |
| Exact `jobs` row | NOT_FOUND | NOT_FOUND |
| SQLite `quick_check` | PASS | PASS |
| Authenticated Oracle `GET /v1/jobs/{id}` | HTTP 200; `failed` / `blocked` | HTTP 200; `pending` / `staged` |
| `GET /v1/jobs/{id}/budget` | HTTP 404 | HTTP 404 |

Both SQLite schemas MATCH, the worker and tunnel are active, and free space is ~42.76 GiB. **HTTP 404 for terminal budget receipts does not prove $0 upstream provider spend, refund eligibility or complete account settlement.** The exact per-account and global-budget commitments remain UNKNOWN.

## Installed version provenance

A new installed `server.py` SHA-256 was observed: `2ee373e7c7e1c9732d13c8bfd6fe87dbc443da5f12cb29cab7a6b8f3a1968312`. It differs from the previously reviewed `c3e6b1e2894515ceabb4ec6570b8e68a5398664743212a36ba16a77be8200150`. Independent, scoped, no-write readback verified the installed `.worldifact-durable-standard-admission-runtime.json` revision `oracle-durable-standard-admission-v1` and SHA-256 identity of **17/17 installed source files and 9/9 chained receipt files**, including `server.py` and `durable_admission.py`. The new version is therefore the attested STANDARD successor: **do not reinstall the old durable helper or overwrite this version**.

The successor installation receipt records `paidGenerationRequested=false`, `jobRowsChanged=false` and `providerLimitsChanged=false` **for that installation**. This says nothing about earlier or later customer provider usage.

## Remaining root-cause and financial unknowns

Cloudflare presently chains non-atomic actions `STAGE → account reserve → global budget reserve → one-use dispatch claim → START` inside a request lifetime. Source review identifies early `recoveryOnly` returns for an existing account reservation or duplicate budget reservation before `START`; a lost HTTP acknowledgement/Worker termination can also interrupt the chain. The two Oracle records prove no queue materialization, **not which particular Cloudflare step failed**. An ordinary `waitUntil` promise is not a durable outbox.

Required repair: install a source-reviewed durable, account-bound same-ID controller/outbox with persisted checkpoints and strict idempotency, bounded dispatch deadlines and read-before-replay. Validate restart, delayed START ACK, duplicate reserve, timeout and account-provider uncertainty against real test SQLite without GPU/API. Do not repeat an ambiguous provider call, fabricate terminal usage, settle points or activate codes without exact signed evidence and owner-approved budget. Preserve historical 9–10 October ledger records.

**Delivery:** source-only PR diagnostics; cross-system handoff NOT FIXED, CI and deployment separate, paid trials NO-GO. No Oracle database write, service restart, GPU/provider call, user points edit or coupon activation was performed in this audit.

[Incident #391](https://github.com/teslaeco/WORLDIFACT/issues/391) · [Two-stage brief](CODEX_WORLDIFACT_ULTRA_TWO_STAGE_P0_20261019.md)

## Additional inert resilience / asset tests (not a production deployment)

A separate owner-authorized Oracle Cloud Shell check confirmed worker and tunnel `active` even though the Android browser/remote Desktop Commander session had disconnected and later reconnected. A temporary, non-provider task launched as a detached process under a unique `/tmp/worldifact-offline-probe-20261019-v1` directory completed after the SSH session returned. Independent SSH readback yielded `OFFLINE_RESUME_TEST_PASS`. This verifies **process independence of the remote shell** only; it does not prove that the existing Cloudflare STAGE→START handoff survives HTTP interruptions or that jobs survive a VM crash.

A separate local no-provider CPU benchmark generated three procedural 360° demo meshes (Chess Cube 512 rook, industrial valve and sandstone hoodie character): 87 mesh parts, 59,520 total triangles. Each model has a geometry-only GLB and a textured PBR GLB (512-pixel maps: baseColor, normal, metallicRoughness). Independent GLB reimport/parser checks passed 3/3 and exact vertex/face equality between each geometry and PBR variant. Asset deliverable is provided directly to the owner as a conversation ZIP, not committed to the public repo, not uploaded to R2 or the signed account library. This is **not evidence of Astra/H100 generation, manufacturing readiness, production reliability or customer point settlement**. Zero provider/billing calls were made by this offline asset test.
