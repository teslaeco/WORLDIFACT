# WORLDIFACT — owner price change 23 October 2026 (LIVE PROVIDER EVIDENCE / SAFE PREVIEW)

## What was actually checked

**Verified live Stripe merchant:** Worldifact, one active subscription (`Pro ASTRA`, $99.99 USD/month), 7 existing Prices (4 active historic, 3 inactive drafts). Exactly two historical paid invoices: $29.99 and $99.99 USD, total $129.98 USD; these are **not a single month's recurring revenue**. The main Stripe balance ledger shows two gross card payments with EUR reporting gross €26.16+€88.15=€114.31, directly attached payment fees €1.16+€3.33=€4.49, plus €0.62 Billing + €0.16 Radar + €0.88 Climate + €0.05 Radar + €0.18 Billing + €0.26 Climate = €2.15. Resulting available balance €107.67. **This is not net operating profit** (OpenAI, Runpod, Cloudflare, Oracle, local taxes, customer refunds still unaccounted).

**Supabase connected project:** `cube-chess-512-ai` (not a separately identified WORLDIFACT project), organization `Chess Cube 512 AI` currently on **Free**. No separately billed WORLDIFACT Supabase Pro plan was verified. Project remains free/active; do not assume zero total backend expenses.

**Stripe Tax:** Tax Settings state `active`, head-office country `PL`; verified `GET /v1/tax/registrations` returned **zero active registrations**. Do not enable taxes or new recurring checkouts on the assumption that VAT will be automatically collected. Product currency USD and EUR settlement/foreign-exchange risks must be reviewed by merchant/tax advisor before launch.

**Runpod:** most recent authenticated GET-only inventory action 39829109434 read one scale-to-zero serverless endpoint, no active pods or network volumes at the time, and hourly public serverless GPU H100 $4.79, A100 $2.72, L4 $0.69. This is a **price quote, NOT an account billing invoice**. Actual billed seconds, failures/cold starts and pending charges need the Runpod provider ledger reconciliation. The Runpod MCP tools are not exposed as executable actions in this connected ChatGPT session.

**Oracle:** owner-authenticated VM `froge-blender` single 100 GB boot physical disk, ~83 GiB system partition used ~41/free ~43 GiB on 23 October; separate logical `/var/oled` 15 GiB on the SAME physical disk. The expired Free Trial banner does not prove whether the machine will incur charges. No actual paid Oracle invoice was provided.

**Cloudflare R2:** last verified inventory 8,666,913,224 bytes in `worldifact-artifacts` (22 October), but no Cloudflare invoice inspected. Standard nominal price $0.015/GB-month, $4.50 per million Class A ops, $0.36 per million Class B ops, zero Standard egress; 10 GB/month free tier if eligible. R2 Workers CPU/memory limits, huge-file range 503s and support/backup costs remain separate and may dominate very large worlds.

**OpenAI API (official 23 Oct 2026)** per 1 million Standard short-context input/output tokens: Astra $10/$50, Sol 6.1 $2/$10, Luna $0.10/$0.50 (long context and Fast mode more expensive; tools/image processing may incur additional fees). The WORLDIFACT catalog already caps blueprint model-provider attempts at Luna $0.10, Sol $0.35, Astra $1.75; these are **internal modeled ceilings, not evidence of actual paid provider usage or a completed 3D mesh**.

Sources: https://developers.cloudflare.com/r2/pricing/ ; https://www.runpod.io/pricing ; https://developers.openai.com/api/docs/pricing ; https://stripe.com/en-nl/pricing ; https://supabase.com/pricing .

## Requested storage subscription tiers — staged as clear, disabled preview

Storage points are **monthly capacity units** (80 per 1 GB of total R2 usage), NOT spendable GPU/OpenAI AI generation points and **not** a one-to-one USD currency. The points-to-dollar rate varies by tier. All amounts are extra monthly USD **above an already paid subscription**. Current Creator includes 5 GB; Pro includes 10 GB; Studio includes 20 GB and must not be double-billed for it.

| Total allowed private data | Owner price USD/month ADDON | Monthly capacity points | USD per capacity point | R2 full-tier estimate/month |
| --- | ---: | ---: | ---: | ---: |
| 5 GB Creator | $0 extra | 400 | Included | $0.075 |
| 10 GB | $29.90 | 800 | $0.037375 | $0.15 |
| 100 GB | $99.99 | 8,000 | $0.01249875 | $1.50 |
| 1 TB / 1,000 GB | $499.99 | 80,000 | $0.006249875 | $15.00 |
| 10 TB / 10,000 GB | $4,999.99 | 800,000 | $0.0062499875 | $150.00 |
| 100 TB / 100,000 GB | $49,999.99 | 8,000,000 | $0.00624999875 | $1,500.00 |
| 1,000 TB / 1 PB | **Custom quote** | 80,000,000 | Unknown | $15,000.00 |

User originally wrote **$499,999,999.99/month for 1,000 TB**; this is 1,000× greater than the linear $499,999.99/month extrapolation of the 10–100 TB packages, so no automatic Stripe price is created or displayed for the 1PB tier without explicit reconciliation. At that size the nominal $15k/month R2 figure is not sufficient for a binding enterprise contract (operations, legal exposure, latency, backups and taxes/egress/currency). Also avoid recommending a single checkout at millions of dollars without Stripe enterprise limits and reviewed customer terms.

**Existing live Stripe drafts checked:** products 10GB $29.90, 100GB $99.99 and 1TB $499.99 already exist but remain **inactive**. Their former product descriptions bundled potentially spendable AI credits; new page deliberately treats storage capacity units separately, without claiming those existing draft descriptions create entitlements. On 23 October, the merchant catalog was updated with a **new inactive** 10TB product and recurring USD $4,999.99 Price (`prod_VUYHHI4UGUkzP6` / `price_1UTZBXBrIVB6dkxNGAFJRMyD`, `active=false`) and a **new inactive 100TB custom-quote Product without a Price** (`prod_VUYIP70PJrheaH`). Pre-existing inactive 10GB, 100GB and 1TB products were relabelled as capacity-only and their misleading monthly AI credit metadata cleared; their original Price records remain inactive. Exactly one historical Pro subscription is still active at USD $99.99/mo. NO live charge, no price activated, no paid entitlement or new checkout was created. 1PB and custom world purchases still have no Stripe price.

### Full-tier scenario reserves, not verified costs or accounting profit

For an illustrative USD-only *future monthly billing* scenario, assume 100% of the stated storage capacity is consumed, no R2 free tier, 5% + $0.50 Stripe/FX allowance, 10% operational reserve (Oracle/Supabase/Cloudflare support, **not proven sufficient**), 5% refunds/risk allowance and a **30% of gross target profit reserve**. The residual below is **unallocated contingency**, not actual cash profit; actual supplier/provider invoices, GPU, VAT/tax, human support and different FX can exhaust it.

| Tier | Gross USD | R2 storage | Stripe/FX reserve | Operations reserve | Risk reserve | 30% target | Extra unallocated buffer |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10 GB | 29.90 | 0.15 | 2.00 | 2.99 | 1.50 | 8.97 | 14.30 |
| 100 GB | 99.99 | 1.50 | 5.50 | 10.00 | 5.00 | 30.00 | 48.00 |
| 1 TB | 499.99 | 15.00 | 25.50 | 50.00 | 25.00 | 150.00 | 234.49 |
| 10 TB | 4,999.99 | 150.00 | 250.50 | 500.00 | 250.00 | 1,500.00 | 2,349.50 |
| 100 TB | 49,999.99 | 1,500.00 | 2,500.50 | 5,000.00 | 2,500.00 | 15,000.00 | 23,499.50 |

The 5GB included membership storage remains funded from the underlying subscription; never market a $0 addon as independently profitable. Large storage is affordable in R2 at nominal GB-month rates, but this is not proof that a production 100TB/1PB single-owner reservation, WebGL viewer, per-account tenancy or payment contract can be supported. The existing `r2QuotaLedger.ts` global safety planning limit is just **1 TB**; do not increase it without verified inventory, real revenue, and a single atomic coordinator.

## Proposed point economics for 3D generation — NOT yet live billing

| Provider/model | Model 3D starting points | Texture starting points | Combined starting points |
| --- | ---: | ---: | ---: |
| Astra | 120 | 80 | 200 |
| Sol 6.1 | 50 | 30 | 80 |
| Luna | 15 | 10 | 25 |

The paid membership Creator sells 1,500 AI credits for $29.99 ($0.019993 gross per credit); Studio 7,500 for $149.99 ($0.019999 gross per credit). These are **nominal prepaid revenue ratios, not a guaranteed cash redemption**. At about $0.02 gross/credit, Astra-only 120 points grosses $2.40. An existing Astra provider reserve ceiling of $1.75 leaves only $0.65 BEFORE GPU, Stripe, support and target profit. Thus **120 points cannot be promised for any GPU-intensive/high-provider-cost job**; a server-enforced real cost-based floor and customer-approved final quote must prevent loss. Sol/Luna also require independently verified cost per job; the model identifier is a blueprint planner and not a proven realistic multi-object 3D generator.

### Special-world size and texture output

A proposed *one-time* **size component**, separate from monthly capacity, scales **200 AI points / 300 MB** output, before the dynamic provider-cost guard:

| Combined output | Illustrative size points | Revenue at $0.02 gross/credit |
| --- | ---: | ---: |
| 300 MB | 200 | $4.00 |
| 3 GB | 2,000 | $40.00 |
| 10 GB | 6,667 | $133.34 |
| **20 GB (10 GB map + 10 GB textures)** | **13,334** | **$266.68** |
| 30 GB (multi-file enterprise) | 20,000 | $400.00 |

These are decimal GB, and `Math.ceil(200 * bytes / 300_000_000)`. The final quote is the **higher** of model+texture starting points and size points, **then increased if necessary** to cover token, GPU seconds, Blender/export cost, retained storage, real invoice currency and target margin; final quote is not accepted without customer approval, explicit provider budget and immutable receipt. No cross-account credits/archival. 30GB above the requested 20GB one-shot planning ceiling is handled only after custom enterprise evaluation.

**Operational limits:** current WebGL/account download still has unresolved 503 on ~149MB model and ~83MB 8K texture; existing R2 funded ledger max file ~256MiB. Therefore **20GB cannot currently be truthfully claimed functional or sold**. Implement direct-to-private R2 multipart uploads, checksum per part and full-object hash, verified same-owner manifest, resume/recover, batch exports, streaming LOD previews, tested R2/Cloudflare Worker limits and clean rollback BEFORE accepting such an order. Never POST one 20GB body through the current Worker.

## Actual release status

The public UI may display clearly marked **PROPOSAL / NOT FOR SALE** tables sourced from `src/lib/worldifactEnterprisePrices.ts`. It does not call Stripe, change the old historical price IDs, settle points, change customer subscription or create paid Runpod jobs. Stripe Tax registration list currently empty; do not enable new paid checkout until merchant VAT/tax registration, chargeback/fraud checks, exact provider costs, verified high-size pipeline, price IDs/webhook reconciliation, global R2 quota and test-mode payments all pass.

A safe production PR is only source + tests. Even when merged, protected Cloudflare release has historically refused unrelated code via release-scope gate; do not bypass. An inactive draft in Stripe is not a published service.
