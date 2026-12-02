# Full-detail masters and bounded previews

The existing generator still has a file-size barrier. This change documents the exact migration boundary; it does not claim that the live generator limit has been removed. The separate test gallery serves the unmodified 61,133,364-byte textile GLB without sending it through that generator route.

## Observed limits

| Source inspected | Current behavior |
| --- | --- |
| GitLab `recovery/production-20261101/backend/server.py`, generation and model-download handlers | Rejects an otherwise produced model above 48 MiB |
| GitLab `repairs/combined-oracle-release-20261111/candidate/server.py` | Contains the same generation and download gates |
| GitLab recovered runtime `imported_asset.py` | Separate 48 MiB preview limit |
| GitHub `server/oracle-jobs.ts` | Buffers the model proxy response, with a separate 12 MiB limit |
| GitHub `src/lib/studioProtocol.ts`, `server/avatar.ts` and browser preview code | Bounded preview/model paths; increasing the generator constant would not fix every consumer |
| GitHub `tools/runpod_worker/storage.py` | 256 MiB ordinary artifact quota; upload and hashing stream from disk, but `validate_glb` reads the whole GLB into memory |

These are byte limits, not triangle limits. Embedded textures also contribute to them. Removing only the 48 MiB constant would leave other rejection paths and increase memory pressure in buffered consumers. The current reviewed capture tools impose no triangle ceiling and validate binary buffers in bounded batches.

## Required migration

1. Preserve the full `.blend`, original GLB and texture sources before generating any presentation derivative. Store immutable, owner-scoped artifact records containing exact bytes, SHA-256, content type and source geometry revision. A large original can be archived successfully even when a preview exceeds its browser budget.
2. Separate `original` from `preview` in the job result. Record preview states such as `pending`, `ready` and `over_budget`; never substitute a reduced preview for the original download. Under the owner's current request, prefer rendered-image previews when full geometry is too large for the browser. Do not silently decimate geometry or replace the original textures.
3. Replace whole-file buffering in original validation, proxying and readback with fixed-size streaming, bounded JSON metadata and bounded accessor/index batches. Stream the original to authenticated storage/download routes or use server-controlled multipart transfer. Check actual bytes against a pre-admitted per-job storage quota and available capacity; reject overflow or truncation while preserving existing complete originals. GLB itself uses a 32-bit file-length field; larger projects need a suitable source/interchange container, not a forged GLB length.
4. Keep ownership, same-origin checks, fixed provider/storage origins, job-key allowlists, content-type and GLB validation, source-root/symlink containment, immutable create-only semantics, SHA-256 readback, rate limits and provider-cost accounting. Request parameters must not select arbitrary filesystem paths, remote hosts, buckets or limits. Per-job byte/time/storage quotas remain operational safeguards, separate from a triangle ceiling.
5. Update generator completion and recovery so an archived full master remains available when preview generation fails. Preserve actual paid-job accounting and idempotency; a preview retry must not run or charge the model generator again. An archive write is complete only after independent storage verification.
6. Add separate authenticated original downloads and bounded interactive previews to the frontend. Display original size and its exact hash; let users choose a full download deliberately. Avoid loading large masters automatically on constrained devices. The gallery's rendered-view fallback demonstrates this separation but is not a migration of the generator.

## Acceptance before live rollout

Exercise a real artifact above 48 MiB through staging, including stream overflow, interrupted upload, lost acknowledgement, hash mismatch, traversal/symlink attempts, unauthorized reads, range behavior and preview failure after a successful archive. Confirm that maximum resident memory stays bounded as file size grows. Verify original bytes before and after transfer and prove that the existing ownership/budget/rate-limit tests still pass. Roll out to an isolated owner-only route first, retain the previous route for rollback, then test the complete deployed path.

No existing size guard was weakened in this PR. No private recovered server implementation was copied into the public repository. The live connector must be reconciled with its deployed revision before this migration is implemented there.
