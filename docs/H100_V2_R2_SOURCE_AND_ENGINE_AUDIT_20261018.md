# H100 V2: live private R2 source audit, 2026-10-18

## Known facts before new Production read

- Oracle VM `froge-blender` is running the reviewed durable-admission server, worker and tunnel active, SQLite quick-check PASS, zero active jobs, 42.77 GiB free (creator's 18:35 local Cloud Shell audit).
- Owner reference pack is already stored on the **Oracle VM** as a private 10,552,952-byte ZIP, SHA-256 `4aeae715881d51b3df297a5e54b47aaa318b1ecc54bed986cd9322c08921965e`; this is **not** proof of private R2 upload.
- Original H100 V1 source/output is a different completed job. Never use the V1 job ID, expired transfer manifest, image/engine input or existing public model as a V2 substitute.

## This milestone: exact read-only Production R2 query

`tools/oracle_h100_bridge/r2_v2_source_audit.py` reads **one** immutable candidate key `owner-sources/h100-v2/<archive-sha>/WORLDIFACT_H100_V2_THREE_REFERENCES_PRIVATE_ONLY.zip` from `worldifact-artifacts`.

Within the existing GitHub Production environment, `.github/workflows/h100-v2-r2-source-audit-once.yml`:
1. runs standalone, mock-only safety and negative tests without cloud secrets;
2. after a reviewed PR merge to main **once**, calls scoped R2 HEAD with the existing S3 secrets;
3. if missing, records **MISSING_PRIVATE_SOURCE**, never claiming a successful upload;
4. if present, verifies exact metadata, byte count and streams the **entire** 10,552,952-byte payload to independently recompute SHA-256;
5. treats 403/timeouts/metadata mismatch as **UNKNOWN or BLOCKED**, not missing.

**No R2 writes, no bucket list, no signed URLs, no Oracle reinstall, no GPU/Astra/RunPod request, no customer data, no public reference images.**

## Actual multiview engine audit

Repo production engine `tools/runpod_worker/engine.py` calls `self.pipeline.run(image, ...)[0]` with **a single image** and records Astra's plan as `REVIEW_CRITERIA_NOT_TEXT_CONDITIONING`. It is not a native 4-view generator.

Microsoft's TRELLIS.2 PR #104 (`https://github.com/microsoft/TRELLIS.2/pull/104`) describes stochastic and multidiffusion fusion for 2+ images. As checked on 2026-10-18 it is still **OPEN/unmerged**, and a PR description does not prove its produced geometry, production runtime, model weights or licence compliance. The parent TRELLIS.2 code has an MIT license, but downstream model weights/dependencies need independent auditing. No production V2 multi-view engine has been installed or execution-tested.

Tencent Hunyuan3D-2.1 license specifically excludes EU/UK/South Korea, and **must not** be substituted for a commercial EU WORLDIFACT trial without additional express permission: `https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1/blob/main/LICENSE`.

**Result:** true-four-view engine = **BLOCKED**. No paid H100 is permitted by this audit.

## Next safe operations

- If R2 source is MISSING: use **new**, fresh single-object, create-only scoped presigned transfer generated with protected GitHub R2 credentials, never expose credentials or URL in public logs. The creator's already-staged Oracle ZIP can be moved without new phone upload. Independently verify full-byte R2 readback before paying a provider.
- Build/audit a real commercially licensed multiview engine in a separate pinned image and prove all four consumed input view hashes (not one front + 3 preview references) through a zero-spend test and clear geometry comparison.
- Only when both are VERIFIED: schedule one on-demand H100 80GB job with fixed cost/time, no retries, checkpointed decoder/GLB/BLEND/eight views/QA in R2 before GPU teardown, and independent cleanup/asset hash evidence.
- Update `docs/CONTEST_STATUS.md` with live audit result. Existing WORLDIFACT production remains unchanged by this PR.
