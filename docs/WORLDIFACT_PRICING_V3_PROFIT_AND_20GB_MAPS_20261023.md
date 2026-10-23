# WORLDIFACT commercial pricing V3 — 23 October 2026

**SOURCE PROPOSAL ONLY. No live Stripe products/prices, subscriptions, point grants, Runpod jobs, R2 writes or customer data changed.** Keep old paid receipts and model exports immutable.

## Verified sources and assumptions

- Stripe live: four active products and four active prices. Current Creator $29.99/1,500 points per month, Pro $99.99/4,500, Studio $149.99/7,500, and 1,500-point $29.99 top-up. There is one active Pro subscription. Preserve its contract; never silently change its price. Do not publish customer identifiers.
- Supabase: the connected organization is Free and the visible project is Cube Chess, not a separately confirmed WORLDIFACT database. Don't create or mutate databases for pricing without an architecture review.
- R2 Standard: $0.015/GB-month, plus per-request operations. R2 egress is free, but Workers rendering/CPU and other parts of the platform may incur costs.
- Current Runpod Serverless reference GPU rates: H100 $4.79/h, A100 $2.72/h, L4 $0.69/h. Actual job invoices remain unverified.
- OpenAI Standard, per million short input/output tokens: Astra $10/$50, Sol 6.1 $2/$10, Luna $0.10/$0.50. A blueprint isn't a GPU-produced 8K mesh.
- Existing 1,500 points/$29.99 implies a retail point value of $0.0199933, NOT a provider cost. The project's conservative point liability from storageQuota.ts is $0.008 per point. The margin calculation is a modeled fail-safe until real Runpod and token billing are reconciled.

## User-requested storage bundles: financial verification

Assumption for worst-case voluntary retention: the FIRST recurring payment must reserve **12 months at full capacity** for stored originals, even if cancelled after one payment. Also reserve $0.008 per included point, $0.50 fixed and 20% of revenue for payment/operational/FX/risk costs, leaving 25% minimum target profit. This assumption is an internal policy test, not a provider invoice. USD cents used throughout.

Cost floor formula: ceil((12 * GB * 1.5 R2 cents + 0.8 * points cents + 50 cents) / 0.55).

| User proposal | Included bonus points | Minimum modeled safe price | Verdict |
| --- | ---: | ---: | --- |
| 10GB at $29.90/month | 800 | $15.82 | Plausible, still needs live reconciliation |
| 100GB at $99.99/month | 8,000 | $150.00 | Reject at supplied price |
| 1TB (1,000GB) at $499.99/month | 80,000 | $1,491.82 | Reject at supplied price |
| 1,000TB (1,000,000GB) at $34.99/month | 800,000 | $338,910.00 | Enterprise quote only. Storage alone costs ~$15,000 per FULL month on R2 |

**Safer candidate choices, NOT Stripe-live products:** 10GB $29.90 +800 points; 100GB $99.99 +4,000 points OR 100GB $169.99 +8,000 points; 1TB $499.99 +10,000 points OR 1TB $1,699.99 +80,000 points. 1,000TB must have a verified enterprise quote, contract, funded storage reserve, deposits and a capacity/billing approval. Real provider costs, VAT and FX may invalidate these stress-test pass values.

Creator/Pro/Studio existing bundled storage (5GB/10GB/20GB) and monthly 1,500/4,500/7,500 point grants continue unchanged until reviewed replacement. Never bill a Pro or Studio subscriber again for capacity already included in their membership. Do not treat the storage bundle's bonus points as storage GB.

## User-selected model and texture components

| Planner | Model base | Texture base | Combined base |
| --- | ---: | ---: | ---: |
| Astra | 120 pts | 80 pts | 200 pts |
| Sol 6.1 | 50 pts | 30 pts | 80 pts |
| Luna | 15 pts | 10 pts | 25 pts |

These are MINIMUM component points, not guaranteed provider quotes, 8K exports or real GPU throughput. Existing detailed Studio jobs have historical 250/500 point terms: don't mutate previous receipts. A verified provider upper-bound cost may raise the quote. Reject if the provider's maximum exceeds point income after operational/profit reserves.

## Realistic custom game world: model 10GB + 10GB textures

The user's linear world-deliverable floor is **200 points per 300MB** of total files. This is a size floor, not proof GPU execution fits the quote. Results at 1GB=1,000,000,000 bytes:

| Verified artifact combined size | Minimum world points | Retail equivalent at existing top-up |
| --- | ---: | ---: |
| 300 MB | 200 | $4.00 |
| 3 GB | 2,000 | $39.99 |
| 10 GB geometry + 10 GB PBR texture = 20 GB | 13,334 | $266.59 |
| 30 GB | 20,000 | $399.87 |

Quote = MAX(model+texture component minimum, size minimum for game worlds, fully verified provider MAX including GPU+OpenAI+Blender+storage divided by spendable point revenue). Real GPU + Astra/Sol/Luna API costs and R2 retention MUST be bounded before holding any points; no paid POST until exact quote signed/accepted by the customer and one atomic owner-scoped R2 reservation is verified. A custom 20GB world and any 20–30GB job require explicit human review. Quote expires quickly; no automatic paid retry.

For 10GB+ assets, use Cloudflare R2 multipart uploads and resumable storage rather than a single Cloudflare Worker request. R2 single PUT maximum 5GiB, multipart 5TiB, min nonterminal part 5MiB and max 10,000 parts. Implement unique immutable owner-scoped key + limited, temporary multipart credentials, verified completed-part manifest, atomic size/quota reservation, full SHA256 readback, and indefinite preservation of historical originals subject to funded retention rules. Existing R2QuotaLedger max per-artifact claim 256MiB is a **current blocker**; no fake support for 20GB uploads in the live site.

Browser and mobile preview must be much smaller than originals (LOD, streamed UV/texture tiles, derived glTF), but original files remain downloadable through authenticated range support. Never load a full 20GB asset into WebGL RAM.

## Before live subscriptions are updated

1. Reconcile real Runpod GPU billed seconds and failed jobs, OpenAI API usage, Cloudflare R2/Workers ops, Oracle boot volume/backups, Supabase growth and Stripe actual transaction fees. Some historical costs are still UNKNOWN.
2. Decide whether offered 100GB/1TB packages keep the owner's requested price or full bonus point quantity; the original combination fails the modeled profit floor.
3. Add entirely NEW Stripe Product and Price objects in a sandbox first; no overwrite on existing subscriber contracts. For usage billing use recurring price items + reviewed metering, invoice.paid/payment_failed and customer.subscription.* webhooks; require approved explicit opt-in. Confirm Stripe Tax registrations, correct product tax code and customer location for VAT.
4. Authorize atomic R2 per-account quota and multipart upload only after paid invoice, reconciled global capacity, SHA manifest and owner proof, with no public S3 keys.
5. Run application CI, dry-run deployment, customer-viewer/download tests and one limited paid GPU model before commercial release. Existing Cloudflare deployment release gates MUST not be bypassed.

Official sources: https://developers.cloudflare.com/r2/pricing/ ; https://developers.cloudflare.com/r2/objects/upload-objects/ ; https://www.runpod.io/pricing ; https://developers.openai.com/api/docs/pricing ; https://stripe.com/en-nl/pricing ; https://docs.stripe.com/billing/subscriptions/webhooks ; https://supabase.com/pricing
