# WORLDIFACT P0 — Execute GPU readiness, queue, reconstruction, PBR and delivery

**Operator:** Codex / GitHub Actions engineer
**Date:** 2026-10-20
**Scope:** tasks 2–5 for the original owner Rapper four-view reference.
**Current gate:** NO-GO for paid operations until requirements below are proved.
**Repository:** teslaeco/WORLDIFACT; review source PR #426. No unreviewed production deployment.

## Objective and immutable identity

Complete the existing four-view Rapper model into a real geometry candidate and independently baked PBR GLB, linked to the authenticated owner account. Never regenerate or recharge for the existing text-only Astra plan. Preserve its signed idempotency identity and R2 receipt. Maintain original synthetic, uncalibrated input classification and AI-reviewed-not-manufacturing-approved masks.

Sources:
- Rapper four-view source ZIP SHA-256: `80571d593471f06e52635f544b280c2a63e9c490213c2473050fa89742e15e42`.
- AI visual-QA mask ZIP SHA-256: `fc2e5fcdd1af20439d2be6b5a72633c3669d13a4a916abc8a3fa7f498d9fc610`.
- Encrypted transport ZIP expected SHA-256: `2e7240cf785aab2ffd8bc81d31fcc01d3e145036c038351a3c630266f9e3f5df`.
- Owner encrypted GitHub upload commit: `8e4f89ec95d193e4b176c3884792db901986cbee`.
- Existing paid Astra plan receipt: GitHub Actions run `39448497927`, private R2 SHA-256 `6dcbf081eac8029cd7c8ad4537716f0a088811cec9098221e470625db5c1252b`.
- Use no publicly accessible plaintext references. Source is GENERATED_SYNTHETIC_UNCALIBRATED.

## STEP 0: exact private R2 ingest receipt

Inspect the existing `.github/workflows/rapper-sealed-private-r2-ingest.yml` production job for the exact upload commit. Require a successful ephemeral decrypt + conditional create-only R2 writes + full byte SHA-256 GET verification for BOTH private source and QA mask objects. Confirm package is ciphertext (not a falsely renamed plaintext ZIP), its exact SHA-256, sole-path commit guard and correct secret environment. If workflow is absent, skipped, failed, or ambiguous, stop all paid actions. Do not silently retry R2 PUT; inspect safe log codes and repair only on an isolated branch. Never leak references, plaintext ZIP or RSA key to GitHub logs/artifacts.

## STEP 2: immutable GPU model and license audit

Review the upstream `facebook/map-anything-apache` license and exact model revision, file tree, model card, weights and all dependencies. Apache-2.0 metadata alone does not verify all third-party checkpoints and redistribution. Resolve the exact immutable commit revision of `model.safetensors`, obtain SHA-256 of downloaded file and verify checkpoint loading on the intended GPU with an offline smoke using a synthetic fixture. Build and publish a dedicated image `ghcr.io/teslaeco/worldifact-native-mv@sha256:<64hex>` only after dependency SBOM, CVE review, attribution/license approval, non-root runtime, bounded filesystem and reproducible pinned image digest. Store approved image, checkpoint SHA and explicit license approval as protected variables only with owner-reviewed change; never guess/publish flags to force a GO verdict. Read-only check H100/A100 80GB pricing, capacity, autoscale-to-zero and resource state before provisioning.

## STEP 3: queue durability and no-cost admission

Before any paid job fix and prove Oracle ULTRA same-job admission through STAGE → reserve → dispatch authorization → START acknowledged → QUEUED. Existing public issue #391 reports STAGE without START and uncertain 250-point holds. Test a real durable SQLite staging inbox and authenticated zero-provider dry-run, lost ACK, restart, duplicate customer request, expiry, failed budget reserve, provider uncertainty and exact-id replay. Separate provider cost receipts and customer ledger; never auto-release held points on inference from missing job row. Do not send any OpenAI/Runpod GPU POST for the dry-run. Show exact timestamped transitions and queue latency report. Preserve original receipts and idempotency, no automatic paid retries.

## STEP 4: at most one tightly controlled paid multiview geometry attempt

Proceed only after verified owner source R2 readback, complete licensed runtime/image/checkpoint checksum, successful no-cost queue trial and green CI. Before any paid call obtain a *fresh* owner-confirmed exact USD ceiling and point treatment for this attempt; historic approval is not reusable. Estimate runtime from live GPU hourly rate, enforce maximum spend and cutoff, and use exactly one immutable owner-bound job ID. Provision on demand A100/H100 only if capacity and pinned GPU image qualify; automatic targeted teardown in finally/deadline, and report resource deletion evidence. Load four labelled references and all four validated masks from private R2; never use a single-view fallback as a claimed four-view result. Produce actual GLB geometry and SHA-256, optional PLY diagnostics, four orthographic inspection renders and durable private artifact receipts. On uncertain upstream acceptance, reconcile by original job ID via read-only GET; do not automatically replay provider POST.

## STEP 5: independently validated PBR and owner library delivery

Only after successful geometry GLB and readback: validate glTF magic, parser compatibility, mesh/triangle counts, normals, bounds, empty/degenerate geometry, non-planar 3D volume, silhouette from front/side/back and reference discrepancy. Generate actual UVs and 4K or 8K detached PBR maps (base color, metallic, roughness, normals, AO only if genuinely produced), independently check pixel dimensions and map channels, retain original untextured candidate and provide actual combined textured GLB with verified geometry identity. Do not label a 2K map as 8K. Store both sets in owner-private R2, atomic account-linked library receipt and authenticated exact model retrieval independent of gallery cursor pagination. Test authorized download, reload and wrong-account denial. MAKE remains NOT VALIDATED until physical mesh and vendor review; no claim of print-ready 200mm, quote, manufacturer order or true-real-person resemblance.

## Release evidence and stop conditions

Record in `docs/CONTEST_STATUS.md` after each milestone: VERIFIED, UNKNOWN or BLOCKED with links to immutable hosted run IDs and sanitized receipts. Add failing-before/passing-after unit, mocked integration and live zero-paid admission tests; execute lint, typecheck, npm test, build, Worker dry-run and public read-only smoke. Open draft PR and display GO/NO-GO. No merge or production deploy until explicit owner approval after green hosted CI. Do not create paid Runpod resources, charge points, mutate historical holds or repeat Astra plan in an unsupported state. If a gate fails, finish useful free diagnostics and report exactly what failed, rather than fabricating successful 3D output.
