# WORLDIFACT — opt-in monthly 5–100 GB user archive and unit economics

**Status: SOURCE POLICY / NO LIVE AUTO-BILLING / NO PROVIDER CHARGES — 23 Oct 2026.**

## Purpose

Clients generating many FBX/GLB/BLEND and PBR 4K/8K artifacts must be able to grow their private library without losing previews. Each verified paid membership includes the existing 5/10/20 GB policy, depending on plan, but a **separately priced total-storage tier** can offer 10, 25, 50 or 100 GB. As storage demand increases over a month, quote the smallest tier that fits forecast demand with 15% capacity headroom.

**Never silently bill or discard models.** An **explicit, revocable, signed opt-in** can permit one pre-approved ceiling for future automatic billing; the client sees the *maximum total monthly surcharge* and *maximum total GB* before giving consent. A valid invoice/webhook and atomic owner-scoped entitlement adjustment are required before any additional storage becomes usable. Without a valid recurring payment, keep already stored models available per retention terms, show usage/upgrade notice and block only NEW uploads that exceed the paid quota. No direct debit on an AI suggestion.

## Provisional monthly add-on catalogue (USD, above underlying subscription)

| Total allowed private storage | Extra recurring amount above base plan | Worst-case FULL tier R2-only 12-month storage liability |
| --- | ---: | ---: |
| 5 GB base Creator | $0 | Funded by base Creator membership |
| 10 GB | $4.99/month | $1.80 |
| 25 GB | $9.99/month | $4.50 |
| 50 GB | $17.99/month | $9.00 |
| 100 GB | $34.99/month | $18.00 |

**Plan awareness:** Creator already includes 5 GB, Pro 10 GB and Studio 20 GB. The module treats those included amounts as prepaid by the underlying membership: Pro users are **not** charged $4.99 for their included 10 GB and Studio users are **not** charged an archive surcharge for their included 20 GB. The displayed quote is only the proposed extra recurring add-on for a higher target tier, and no charge is made before signed consent and a verified payment.

These are **proposed commercial prices, not Stripe products, not tax-inclusive final offers**, and may need regional currency/tax adjustments before use. The cost stress is intentionally conservative: it reserves for **12 months of the full tier at $0.015/GB-month even if the buyer stops after one month**, plus simulated 5% FX/payment variable, $0.50 fixed processing, 6% Oracle/infra, 4% Supabase, 3% R2 reads/operations/Workers, 2% dispute/refund and a 25% minimum targeted gross margin. All tier quotes pass that deterministic calculation at these *assumptions*.

### What these tariffs do NOT include

- **Paid AI and GPU generations are separate** (Runpod H100/A100/L4 by time + model loading; OpenAI Astra, Sol, Luna by tokens/tools). Do not issue free GPU credits as a side effect of buying more storage.
- Actual platform overhead for Oracle, Cloudflare Workers, Supabase Auth/Postgres, backups/logging, email and support needs monthly reconciliation and allocation before launching customer billing.
- Stripe EEA standard cards currently publish 1.5% + €0.25, while cross-border/FX, premium cards, subscriptions and taxation can differ. The simulated 5% + $0.50 is a *nominal stress assumption*, not a guaranteed upper bound; fetch the final merchant quote from trusted backend and apply currency conversion and VAT correctly.
- Server-side records must retain committed provider liabilities, hold/refund balances, retention obligations and user request IDs. Never assume R2 "unlimited" means zero cost.
- Stripe/Supabase/Oracle/Runpod/OpenAI **provider invoices/contract terms take precedence** over illustrative unit economics. If actual provider cost or FX invalidates target margin, stop new upgrade offers and present an explicit revised price.
- Pricing a storage plan at break-even while GPUs consume unlimited points would bankrupt the platform; provider requests need separate per-job budget guards, accurate point settlement and idempotent paid claims.

## Planned account behavior

1. **Daily or on each owner page visit**, read actual verified R2 bytes (including textures and derivative exports), reserved/in-flight bytes and rolling 30-day growth. If at **80%**, warn; if projected 30-day load reaches **85%**, prepare an upgrade quote.
2. Pick the smallest suitable tier in 5→10→25→50→100 GB, leaving a 15% buffer. Example: 4.2 GB stored + 2 GB projected + 0.01 GB held → 10 GB recommendation. Users can instead delete/export *their own* revisions only through separately approved retention controls, never because the platform is short of funds.
3. Show current limit, actual bytes, projected need, new GB, exact additional monthly price and any prorated difference. No surprise charges; explicit enable/disable auto-upgrades and a maximum payable add-on per billing cycle.
4. Once an authenticated, idempotently reconciled **Stripe recurring invoice** is confirmed and the global R2 ledger has enough verified headroom, reserve/commit the additional account quota. Multiple webhook deliveries cannot double-upgrade or double-charge. Status must distinguish OFFERED, CUSTOMER_CONSENTED, PAYMENT_PENDING, VERIFIED_PAID, QUOTA_COMMITTED and RECONCILIATION_REQUIRED.
5. On failed/declined payment, pause *new excess-size writes* but maintain previously committed artifacts, account receipt access, historical previews, user rights and applicable retention. Notify owner; do not downgrade or delete originals.
6. At 100 GB or if monthly growth exceeds that tier, **custom quoted storage plan** after real cost and capacity review. Never create 1 TB automatically based only on a frontend estimate.
7. Logs contain sanitized category, quota revision, owner ID, consent/price catalog revision, invoice ID (restricted), storage bytes, reservation identifiers and SHA-256. They must never contain R2 credentials, raw provider tokens or another account's model.

## Implementation and current limit

- New **pure** module: \`server/storageAutoScale.ts\` with \`priceStress()\` and \`proposeStorageAutoScale()\`. Tests: \`tests/storage-auto-scale.test.ts\`. It **does not charge**, create Stripe prices, reserve R2, mutate customer points, or increase a real customer's quota. Explicit \`autoChargeExecuted=false\` and \`actualStorageIncreased=false\` prevent fake live success claims.
- Reuse \`server/storageQuota.ts\` membership financing and \`server/r2QuotaLedger.ts\` global/account atomic reservations, using a single globally coordinated Durable Object or serializable transaction. The current **1 TB global planning cap must NOT be blindly increased**.
- Production blockers: backend linkage of real subscription provider ledger, verified auto-upgrade consent, product catalog and VAT/currency, payment verification/webhook idempotency, cross-account isolation, global capacity/account reservation, expiry/retention communication, private R2 storage readback and real WebGL download QA, exact source CI and protected deploy.
- At 10,000 active accounts × 5 GB each, full allocation is **50 TB** and 30% planning headroom suggests **65 TB**. This is a forecasting target, not an R2 pre-purchase, nor evidence of 10,000 paying users. If every member has 100 GB, potential liability is 1 PB before headroom; manage aggregate quotas and available funding.

## Official sources verified 23 October 2026

- Cloudflare R2 Standard storage/requests and Infrequent Access retrieval: https://developers.cloudflare.com/r2/pricing/
- Stripe Netherlands actual card fees: https://stripe.com/en-nl/pricing
- Supabase plans, MAU/DB/storage limits: https://supabase.com/pricing
- Runpod Serverless metered GPU pricing: https://www.runpod.io/pricing
- OpenAI Astra / Sol / Luna API token prices: https://developers.openai.com/api/docs/pricing
- Oracle Always Free boot/block combined volume limits: https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm
