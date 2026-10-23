# CODEX — WORLDIFACT + TerraObserver production recovery (23 Oct 2026)

## Mission, ownership and non-negotiable rules

Work **inside the existing repositories**. Do not rebuild, migrate ownership or replace the running site:
- `teslaeco/WORLDIFACT` — customer 3D studio, library, billing, secure storage and Runpod orchestration.
- `Terraforming-Planet/openeo-terra-observation-system-24h-7d` — NEW early-stage openEO integration and scientific workflow coordination.
- `Terraforming-Planet/Polar-Sun-Moon-Analysis` — existing REAL Earth 3D visualization, Copernicus/openEO scripts, agents, verified environmental measurement research.

Preserve all customer-generated models, old failed experiments, texture archives, source projects, owner history and receipts. **No deletion, move-with-delete, DB reset, ledger rewrite, blind retry, double charging, authorization bypass, public private-file URLs, replacing Oracle services, or publishing secrets.** All storage transfers are COPY-ONLY until the entire original GLB/FBX/BLEND/PBR archive has independent R2 GET + full SHA-256 readback.

Read `AGENTS.md`, `docs/CONTEST_STATUS.md`, `docs/NIGHT_SHIFT.md`, `server/importedModelLibrary.ts`, `server/r2QuotaLedger.ts`, `server/storageQuota.ts`, `server/studio.ts`, `server/entitlements.ts`, `tools/general3d/native_text_h100_once.py`, `src/lib/textTo3dPilots.ts`, and all current issue/PR evidence before any changes. Use English for repository changes and Polish for owner updates.

## Evidence we already have — do not rediscover by starting paid jobs

- Oracle Compute `froge-blender`: ONE real physical 100 GB disk (`sda`). Verified owner SSH screenshot 23 Oct: root `/dev/mapper/ocivolume-root` 83G, used 41G, free 43G (49%); another logical 15G `ocivolume-oled` mounted at `/var/oled`. **The 15G LV is on the same 100G disk, not a new physical disk.** Run `df -hT / /var/oled`, `lsblk -f`, `findmnt`, user service checks before claiming additional capacity. Oracle Cloud Shell npm ENOSPC is a separate ephemeral issue. There are full and incremental boot-volume backups; they are NOT independently mountable public model storage.
- Existing GitHub Production maintenance SSH key is forced-command-only. Owner's original key works in authorized Oracle Cloud Shell. Never bypass restricted `authorized_keys` or run unreviewed remote commands via that maintenance key.
- Existing Cloudflare R2 `worldifact-artifacts` is the correct private canonical archive; preserve already stored models and imported previews. Last full inventory (22 Oct): 912 objects, 8,666,913,224 bytes; not 912 users or models.
- Five already-preserved procedural GAME GLBs in R2 at `benchmarks/2026-10-22/five-procedural-game-v1/` (five GLBs + manifest, total 1,121,696 bytes), from PR #470. They do not satisfy premium neural 8K.
- A genuine native Shap-E TEXT→3D Dragon exists from paid corrected H100 job: immutable 426,920 byte `outputs/game.glb`, 21,276 triangles, full SHA `1600d3405c2fef9cdfaa2a031adac7a31dad6db4ba66cadbfbb4ca37d54ccdb6`, verified by CI run 39789566526. PR #487 fixed false-error wrapper handling. **NEVER run a replacement Dragon**; preserve source asset; its high-fidelity/8K acceptance is still OPEN.
- Last authenticated Runpod GET-only inventory run 39829109434: one endpoint with minWorkers=0, no running Pods, no network volumes, H100 80GB $4.79/h availability LOW, A100 $2.72/h LOW, L4 $0.69/h LOW. Pricing is not a historical bill. Actual Runpod/API liability must be reconciled.
- Published Cloudflare account artifacts can encounter intermittent 503 on 149 MB GLB and 83 MB 8K map despite client fallback. Actual complete authenticated download/sha and WebGL viewer acceptance remain unverified.
- Oracle `froge-worker.service`, `froge-tunnel.service`, existing SQLite/queue, site, pricing and point ledgers are production assets. Do NOT reinstall or disable them by default.

## P0-A — make model storage genuinely customer-safe

1. Implement authoritative per-user/private archive under R2 using existing account identity + `OWNER_MODEL_ARTIFACTS` + `r2QuotaLedger` (do not implement a second unrelated quota system). Every stored byte must be mapped to one verified account or designated owner archive; use immutable `accounts/<userUUID>/jobs/<jobUUID>/artifacts/<name>` keys, separate owner-only historical archive prefix. Do not put customer model bytes in public GitHub.
2. Existing `server/storageQuota.ts` proposes paid Creator 5 GB, Pro 10 GB, Studio 20 GB; this is **only a source-side eligibility policy**, not a deployed reservation. Preserve source-verified payment proof and 12-month liability calculation; never derive quota from client points/admin promo. The present GLOBAL guard is 1,000 GB. The 10k-user planning target is 65,000 GB including 30% headroom, **not** an allocation or free disk. Raise actual hard cap only after durable global single-coordinator, provider-cost reconciliation, real full inventory, capacity/cost approval and end-to-end integration.
3. All R2 writers (Oracle export, Runpod output, import, thumbnails, 8K textures, FBX/BLEND ZIP) must pass a consistent transaction-safe admission and storage reservation before PUT; readback can commit only on independently verified exact key, byte count, hash, account. Lost POST/PUT acknowledgements require GET/reconciliation, not another paid job. Ensure concurrent users cannot race the cap. Repair 503 root causes only from bounded evidence; do not silently change integrity or auth checks.
4. Implement resumable, private, immutable 1–4 MiB chunked downloads + full SHA-256; verify actual WebGL 360 preview, correct texture binding and signed-in same-account access. Keep existing user library entries, IDs and receipt behavior; no browser session refresh should abort same-owner transfers. Add cross-account denial tests and 10 concurrent archive-upload race tests.
5. Old Oracle `state/jobs` files: review owner grant before access; inventory historical 92 succeeded rows and failed experiments with source paths, conservative allowlists, size and SHA. Stream COPY-ONLY to private R2, per-object durable manifest; independent GET verify. **Never delete Oracle originals**. If source access or ownership unknown, report BLOCKED, not copied.
6. Run `npm run verify` and `npm run deploy:check`; protected site release only after separately validated import, preview, download, billing, hash, staging canary and rollback.

## P0-B — exactly five canonical quality-scene subjects

Read exact full prompts from `src/lib/textTo3dPilots.ts`: #452 globe Earth with separated ocean/land/cloud/atmosphere; #453 Dragon (already paid + saved; no duplicate); #454 exactly 64 LED chess squares / 32 separately addressable pieces; #455 Paris runway with five fictional adult figures and distinct scenery; #456 desert solar excavation with tracked machines and physically anchored PV collectors.

1. First qualify the **actual** fully text-conditioned, licensable neural or explicitly labeled text→image→3D engine. `TRELLIS.2` existing General3D is single-image-conditioned. Shap-E pilot demonstrates genuine text but only experimental GAME geometry and no 8K maps. Do not claim multi-object photorealism with current engine.
2. Check provider credits/billing, current quote, GPU VRAM/time and private GHCR digest; one unique immutable owner UUID+prompt fingerprint per actual new job, create-only R2 claim, capped GPU/provider spend, no recurring idle GPU. Do not infer free capacity from Oracle disk.
3. For remaining **four** scenes, only after non-paid contract/fixture proves intended scene support and funding is checked: sequential one-shot GPU requests, no automatic paid retries, worker scale-to-zero after verified outputs and targeted endpoint cleanup. If any fails, halt queue, retain paid job receipt and state, do not create replacement.
4. Collect high-poly GLB + separate 4K/8K source/normal/roughness/metallic maps only if actually produced, full UV and manifold/scene checks, orbit previews and per-subject geometry QA. GAME ≠ MAKE/print-ready. Publish into authenticated owner's library only after immutable R2 SHA and actual live private download. Do not double-bill or fabricate progress.
5. The owner asked for Astra/Sol planning only as server-side API work, with priced token quote and actual provider usage. Reuse previously accepted Astra planning receipts, avoid duplicate paid planning. A successful LLM description is NOT geometry.

## P0-C — integrate a real TerraObserver Earth research world without false science claims

Read new `openeo-terra-observation-system-24h-7d/README.md`, `terra_observer_s1_pilot.md`, `docs/VALIDATION_RULES.md`, and existing upstream `Polar-Sun-Moon-Analysis` science code and 3D viewer. Preserve existing Globe instead of rebuilding an unverified map.

- openEO/CDSE / Sentinel-1/2 + Landsat + official sources; metadata-first collection & orbit discovery, actual acquisition and retrieval dates, measured coverage, provenance, hashes, uncertainty, human review and evidence taxonomy OBSERVED/DERIVED/MODEL_ESTIMATE/HYPOTHESIS/UNKNOWN/CONFIRMED.
- A documented real incident processed an over-large Sahara request, lost an executor and spent 76 credits. Enforce Python/server-side **pre-submission** AOI/resolution/bands/acquisitions upper-bound estimated pixels (e.g. 50M/tile), realistic size→min resolution rules, date validation, capped spend & time, auto tiling, bounded concurrency and early-failure stop. No arbitrary "whole Earth @10m" batch.
- New TerraObserver safety planner is dry-run only: source code `terraobserver/safety.py`, tests and CI. Expand to authenticated collection discovery, OIDC, verifiable job ID/status/credits and one small Sentinel-1 test before enabling paid scheduling. Limit cadence to what satellite products actually publish, never "live video".
- Add a 3D Earth experience with 6 optional environmental spheres/layers, accurate coastlines, clouds, water, glacier, forest, hazard and historical comparison; data sources with timestamps; mobile-safe LOD/streaming. AI only explains measured evidence and suggests restoration for human approval. No exact earthquake prediction or ESA endorsement.
- Stage any cross-repo integration through clean API contracts, not copying gigabytes of research tiles into WORLDIFACT source tree or presenting R2 model library as the EO science backend.

## Release and evidence contract

Open narrowly scoped PRs with actual tests; do not "merge green" merely because code compiles. No service/financial/secret mutations on PR. Run CI, source pinning, cost cap and real same-owner acceptance; merge only verified safe source. Production deployment must pass existing protected release gates. Report separate values for SOURCE_MERGED, PROVIDER_PAID_JOB_ACCEPTED, R2_OBJECTS_VERIFIED, CUSTOMER_PREVIEW_VERIFIED, OPENEO_BATCH_JOB_COMPLETED, PUBLIC_SITE_DEPLOYED. Unknown means UNKNOWN. Never conflate them.

### Acceptance artifact
A truth table with actual dates, branch/SHA, Test/CI URLs, provider job IDs (private in secure receipts), cost quotes vs invoices, objects/hashes, viewer results, retention guarantees, known 503/SSH/OIDC blockers and clean rollback/restore plan.
