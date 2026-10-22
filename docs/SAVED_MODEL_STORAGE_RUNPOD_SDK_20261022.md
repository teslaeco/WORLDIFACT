# WORLDIFACT saved-model storage & Runpod SDK 2.0 adoption assessment — 2026-10-22

Status: **SOURCE-ONLY / NO LIVE ACCEPTANCE**. Read-only design and a guarded download fallback are proposed by this PR. No Runpod, Oracle, R2, production billing, provider or customer data was changed by this source patch.

## Existing facts from this repository

- The owner-imported finished model remains in the private Cloudflare R2 binding `OWNER_MODEL_ARTIFACTS`, currently released as bucket `worldifact-artifacts`. The backend checks the authenticated account, immutable artifact identity, owner receipt, and SHA-256 before returning a saved file.
- `tools/general3d/runpod_once.py`, `tools/runpod_owner_v3/execute.py` and `tools/runpod_h100_print/execute.py` explicitly configure `mounts: {network: [], global: []}`. Their GPU pods/endpoints are temporary; the existing Runpod network-volume inventory may contain separately paid volumes **not yet attached to these jobs**. Do not equate `mounts=[]` with no volume on the user's Runpod account.
- Historical authenticated Runpod inventory dated 2026-10-16 found zero network volumes at that date in workflow 38818010309. **Current paid inventory and cost remain UNKNOWN** pending new authenticated management GET.
- Oracle's actual secondary volume, its mount point and free capacity remain UNKNOWN. A code path checks disk space; that alone does not establish a mounted block volume.
- Full owner original is 149,081,120 bytes and one 8K texture is 83,414,076 bytes. Last observed cloud download attempts failed intermittently with non-JSON HTTP 503 responses after 4 MiB reads. Aggregate Cloudflare outcome `exceededResources` does not distinguish CPU, memory, or individual file call.

## Implementation in this PR

The client continues at 4 MiB on success. Only after exactly three non-JSON HTTP 503 responses for the same authenticated immutable range will it switch **once** to 1 MiB chunks for the same still-unchanged file. Existing 4 MiB clients remain supported by the server. The server enforces 1 MiB-aligned offsets and a 4 MiB maximum per range, validates object key/size/mime/hash metadata and `If-Match`; the client validates exact 206 `Content-Range`, `ETag`, every chunk size and final entire-file SHA-256. No generation, provider call, points allocation or new storage write occurs. This is a mitigation candidate, NOT verified to fix production 503 until the full original and 8K texture both download and hash correctly on the account.

## Storage separation for customer scale

1. **Durable per-account canonical artifacts: Cloudflare R2.** Store private completed GLB/FBX/BLEND and texture objects with immutable SHA-256, generation provenance, version, owner scope, MIME, byte length, and an atomic manifest. Account authorization belongs on the backend. Never expose bucket write keys or allow a client to choose arbitrary R2 keys. Store *only verified successful* artifacts, and do not delete old revisions while a new version is pending. Retention/purge requires an explicit user or policy operation; preserve the existing imported model and its original.
2. **Runpod paid network volume: GPU-local cache/checkpoints and model weights.** Read the existing volume IDs, region, tier, sizes and current spend via authenticated Runpod GET (do not echo keys). A serverless worker's mount is `/runpod-volume` and must match a compatible datacenter. A Pod uses `/workspace`. SDK 2.0 supports `NetworkVolume(name_or_id, create=False)` to attach an **existing** volume and `@app.queue(..., mounts={"/runpod-volume": volume})`; do not migrate old workers or create a new volume until official 2.0 API support and actual owner volumes are verified. Shared volume writers require locking. On a single-datacenter outage workers may not fail over. Cached weights are not a substitute for the private R2 customer library.
3. **Oracle VM/attached block volume: only after read-only `lsblk -f`, `df -hT`, `findmnt`, mount permissions, backups and encryption are confirmed.** It can store an independent backup/scratch store and recovery manifests; do not present unmounted space as available. Never move or unlink current model artifacts without checksum-verified double-copy and owner-approved retention.
4. **Capacity and quotas:** Track aggregate stored bytes and completed model count separately per verified account ID, not an email string or a universal promo code. Check minimum 2x staging headroom for generation and map extraction; reserve space at admission, account for preview derivative and 8K maps, reconcile after immutable write. Limit concurrent per-account workloads and show free/used space in the owner UI when actual volume capacities are known. Capacity numbers and price plans are **not yet configured**.

## Official documents consulted on 2026-10-22

- Runpod SDK 2.0 beta: https://docs.runpod.io/sdk/overview — `runpod==2.0.0rc1` until general release; `NetworkVolume(..., create=False)`, `@app.queue`, `@app.task`, new CLI `rp`.
- Runpod volumes: https://docs.runpod.io/storage/network-volumes — standard first 1 TB costs $0.07/GB-month; persistent charges accrue without active GPU; attach to serverless via `/runpod-volume`; avoid concurrent writes.
- Network-volume S3-compatible endpoint: https://docs.runpod.io/storage/s3-api — list/read/update volume without launching a GPU; S3 credentials are distinct from RUNPOD_API_KEY and must remain server-side.
- Official Runpod Terraform provider resource: https://registry.terraform.io/providers/runpod/runpod/latest/docs/resources/network_volume — 2.0.0-rc.2 `runpod_network_volume`; existing volumes must be imported into Terraform state before any `plan/apply`. Never `apply` a declaration for an existing but unimported volume; it could create a duplicate.

## Deployment/acceptance gates

- Exact-head CI and exact-main CI; do not weaken tests or static analysis.
- Review protected release configuration and rollback; no changes to billing, live env secrets, storage contents or production settings without authorization.
- On account with real WebGL and a verified owner receipt, download original GLB and 8K texture completely; SHA-256 and recorded bytes must match R2 manifests. Check that adaptive fallback occurs at most once and no cross-account access is possible.
- Before paid text-to-3D: verify model is **text-conditioned** on existing Runpod GPU (the current TRELLIS.2 General3D owner proof was image-conditioned), available balance, actual per-job ceiling, provider/job IDempotency and licensed weights; test one bounded result before a five-job queue.
- Never imply that existing Runpod network volume or Oracle second disk is actually attached before authenticated infrastructure inspection.
