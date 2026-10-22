# WORLDIFACT — paid storage quota, profit-risk and print acceptance (2026-10-22)

**SOURCE-ONLY REVIEW**. The pure storage policy and STL checker in this PR are **not connected to paid production storage admission**. This PR does not allocate a paid disk, create a user upload, change Stripe/Supabase, submit any GPU job, or delete a model.

## Storage policy (Cloudflare R2 Standard)

On the verified existing Production R2 bucket `worldifact-artifacts`, a one-time read-only inventory found 912 objects (8,666,913,224 bytes), with 885 objects under `jobs/`. This is **NOT** the number of customer models or accounts; each model commonly occupies many GLB, texture, manifest and checkpoint objects.

Proposed quota based on **a matching, active, provider-verified subscription and payment/points grant**, NOT simply a front-end balance:

| Verified recurring plan | Price / billed period | Points granted | New storage quota, GB decimal | Indicative R2 storage per year at $0.015 GB-month |
|---|---:|---:|---:|---:|
| Creator | $29.99 | 1,500 | 2 GB | $0.36 |
| Pro | $99.99 | 4,500 | 10 GB | $1.80 |
| Studio | $149.99 | 7,500 | 20 GB | $3.60 |

Amounts above are per **12 months of reserved storage liability**, irrespective of whether a subscriber renews every month. This intentionally overfunds potential retention. A separately verified **one-time 1,500 point / $29.99** Stripe/PayPal pack can grant an additional **2 GB for up to 12 months**, with a distinct payment ID and explicit expiry. Up to 10 unique packs = 20 GB of additional storage in the source-only quota estimator. Replayed, disputed, reversed, expired, promotional, administrative, or unmatched points never authorize an extra-storage grant. Subscription-based and top-up-based grants must be consolidated in one atomic per-account R2 storage ledger before activating this policy. Do not deduct points again solely for a quota.

Profit-risk gate reserves:
- up to **$0.008 per point** for provider GPU/API liability based on current 500-points/400-cents ceiling (per full extended Studio request);
- 5% for payments/FX, 15% other infrastructure, 5% promotion, 5% refund/risk;
- **25% targeted gross operational margin**;
- 12 months of quoted R2 Standard object storage at $0.015/GB-month **without assuming the free tier**.

These are planning reserves, not a promise of realized profit. A provider outage, refund, chargeback, higher-than-expected job cost, excessive Workers duration or changing rates can erase profit. **Reject new paid admission** when real-time provider quote, existing liabilities, payment proof or committed storage capacity cannot be verified.

**Before activation**: add an atomic upload reservation on the authenticated account Durable Object, plus a single globally coordinated 1 TB planning ceiling (not an R2 disk limit), charge based on **actual bytes** with stage/commit/release and crash reconciliation, strict owner binding and immutable create-only R2 keys. Existing model revisions remain downloadable during quota expiry and are not silently deleted. Enumerate actual per-account archived object bytes with R2 metadata, not a guessed proportional share of all 885 `jobs/` files. Explicitly disclose service retention and cancellation terms. Integration of this R2 reservation into the actual provider upload is **NOT YET COMPLETE**.

## Printable model acceptance

Each of the five benchmark scenes must yield at least one coherent **physical assembly plan** rather than be designated printable merely because a model has GLB or 8K textures. The Python `tools/print_mesh_preflight.py` accepts an actual binary STL **with explicit mm units** and checks consistent oriented surface edges, nonzero volume and 3D bounds. Nonmanifold/open/degenerate data fails.

Even after a passing STL check the output remains **AWAITING_SLICER_AND_THICKNESS_VALIDATION**, because this check cannot certify real wall thickness, self-intersections, toolpath, supports, overhangs, printer bed fit, printing materials or physical fit. Before `PRINT_READY`: inspect in Blender 3D Print Toolbox for bad topology / thickness / intersections, inspect support strategy; export STL or 3MF with actual mm scale; run PrusaSlicer or equivalent for successful slice/toolpath, verify min features against nozzle/layer settings, record operator QA and preserve original/R2 version. For large Paris/desert/chess scenes, create **separate assembled, printable parts** with toleranced joints and per-part STL/3MF; game visualization geometry is not automatically printable.

## Paid jobs

Five owner-approved topics have GitHub engineering queue issues [#452](https://github.com/teslaeco/WORLDIFACT/issues/452) through [#456](https://github.com/teslaeco/WORLDIFACT/issues/456). They are **not live GPU jobs**. Before first paid text-to-3D submission verify a true text-conditioned commercial engine, Runpod endpoint/worker status, costs, bounded time and one-shot job claim; current verified TRELLIS.2 General3D owner path is **single-image-conditioned** and not native text-to-3D. Cap the first pilot at previously recorded **$6 external spend** pending a new budget, preserve immutable R2 output, print QA and zero-always-on worker checks. Any ambiguity after a charge/POST must enter reconciliation, not a second paid submit.

Official references:
- Cloudflare R2 pricing: https://developers.cloudflare.com/r2/pricing/
- Blender 3D Print Toolbox: https://extensions.blender.org/add-ons/print3d-toolbox/
- Prusa printing design / thin walls: https://help.prusa3d.com/article/modeling-with-3d-printing-in-mind_164135
