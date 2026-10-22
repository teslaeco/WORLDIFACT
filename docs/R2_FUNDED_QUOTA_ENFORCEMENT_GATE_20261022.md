# WORLDIFACT — verified paid storage quotas: atomic admission gate

**SOURCE-ONLY, NO LIVE USER UPLOAD ROUTE.** This patch does not mutate Cloudflare R2, subscriptions, customer balances, Runpod, Supabase, production DB, or live queues. It is NOT a commercial launch. Existing user models remain preserved.

## Source of truth
- Existing `server/storageQuota.ts` allows new paid storage: Creator $29.99/1,500 verified points → 2 GB, Pro $99.99/4,500 → 10 GB, Studio $149.99/7,500 → 20 GB; verified $29.99 top-up 1,500 points → +2 GB with finite 12-month lease. No storage based on an arbitrary front-end balance, admin code or a bare display of points.
- Plan quote reserves $0.008 per point worst case for provider calls, payment/FX/refund/promotional/infrastructure budget and 25% target operational margin, plus 12 months of storage liabilities. A positive theoretical margin is **not** guaranteed actual profit: live provider rates, R2 operation counts, payment fees, tax, disputes, and Worker CPU vary. Admission must **fail closed** when actual liability cannot be reconciled.
- R2 Standard charges $0.015/GB-month, plus read/write operations. There is no prepaid 1 TB fixed disk; the 1 TB number is **our internal planning ceiling**, not an enforced Cloudflare bucket quota.

## New immutable transactions
`server/r2QuotaLedger.ts` defines a **single-coordinator Durable Object transaction** contract:
1. Require verified **complete current R2 inventory** as baseline; 2026-10-22 historical read showed 8,666,913,224 bytes/912 objects, but cannot be trusted as a fresh live baseline indefinitely.
2. Require a separately verified per-account existing-object inventory. Do NOT infer it from aggregate `jobs/` objects or pretend each object is a distinct model.
3. Reserve a new immutable artifact's claimed size **before its provider PUT**, atomically against owner GB ceiling and shared 1,000,000,000,000-byte planning ceiling. New private object paths begin `accounts/<owner-uuid>/jobs/<job-uuid>/artifacts/`. Existing historical R2 prefixes remain unchanged.
4. Repeat reservation with same immutable ID is idempotent; released reservations cannot be reused for another paid write. Charge no points inside storage ledger.
5. Mark **committed** only after server-side HEAD + SHA metadata equality. On an ambiguous provider failure, KEEP held bytes; release only with externally verified nonexistent exact R2 object. No automatic timeout unlocking, no DELETE.
6. Expired membership can refuse **new** storage while keeping already completed originals privately retrievable; retention/deletion terms require separate user-approved policy.

## Before production activation — non-negotiable

- Build a production coordinator on a single GLOBAL Durable Object namespace. Per-account Durable Objects cannot independently reserve a shared 1 TB cap without a global serializable barrier. Do not call this helper directly on scattered instances.
- Pipe **authoritative** Stripe/PayPal webhooks, actual paid points grant, subscription expiry, refunds and chargebacks into the server-side VerifiedStoragePayment receipt. Client JSON/proposed points are never authority. Do not treat this source helper's literal string discriminants as cryptographic proof.
- Pin authenticated account context to verified account UUID and server-selected immutable object key; never accept arbitrary browser `owner`, `objectKey`, size, or SHA.
- Inventory and reconcile old R2 writes and any independent operator/Runpod uploader **before** opening this coordinator. Each write path must be fenced into atomic reserve/commit/release, otherwise the global cap can be exceeded.
- Implement atomic job manifest release from verified private R2 objects, 2K color preview and 8K original as distinct objects, validated download and SHA readback, quotas/usage display, no cross-tenant access and billing observability.
- Validate against real Worker + R2 + provider mock and Cloudflare environment; test one owner-only print pilot with a trusted slicer proof before general launch. The existing TRELLIS.2 image-conditioned model does not certify true text-to-3D and does not certify STL/3MF printability.

## Acceptance
- Serial concurrent same-user and different-account reservations, global capacity, expired/unpaid plans, tampered owner or R2 key, duplicate jobs, ambiguous uploads, explicit nonexistent HEAD and full-file SHA-256 must be verified under race tests.
- Before customer launch, restore all five owner demonstration models' independent test/print-acceptance evidence. GAME geometry is not `PRINT_READY` without manifold, thickness, bed fit, and verified slicer toolpaths.
