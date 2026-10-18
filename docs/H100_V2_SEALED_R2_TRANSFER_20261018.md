# H100 V2: one-time sealed private R2 source transfer (2026-10-18)

## Why another transfer step is needed

Owner's real Oracle VM stores the exact ZIP `WORLDIFACT_H100_V2_THREE_REFERENCES_PRIVATE_ONLY.zip`: **10,552,952 bytes**, SHA-256 `4aeae715881d51b3df297a5e54b47aaa318b1ecc54bed986cd9322c08921965e`. The actual protected GitHub R2 source check [run 39147870025](https://github.com/teslaeco/WORLDIFACT/actions/runs/39147870025) returned `MISSING_PRIVATE_SOURCE` for its exact private owner key. This is a **real missing upload**, not lost Oracle input.

## Completed development

- `tools/oracle_h100_bridge/seal_one_r2_upload.py` uses R2 secrets **only** in protected GitHub Production. It first performs a HEAD for one SHA-pinned destination. If it already exists or permission is ambiguous, it refuses.
- Only an exact marker-only, no-GPU `main` commit to `ops/H100_V2_R2_GRANT_ONCE_20261018.json` can trigger a capability for one private key and object. No such marker is included in this PR.
- The conditional presigned PUT is signed for `If-None-Match: *`, fixed 10,552,952-byte content length, SHA-256 metadata and one-hour expiration. This is not an R2 administrator key or a reusable session token.
- The capability URL is encrypted to the original **owner RSA-3072 public recipient**, already present in the repository's previous owner-only H100 recovery configuration. GitHub Actions uploads **only** an authenticated RSA-OAEP+AES-256-GCM encrypted packet; logs never contain the URL, raw references, R2 keys or input files. The corresponding private key stays outside GitHub and is not committed.
- `tools/oracle_h100_bridge/upload_staged_v2_to_r2.py` is a public, safe helper for the owner's **original OCI Cloud Shell**. Given the short-lived private URL via environment variable, it downloads the already-staged ZIP over strict-host-key SSH, checks the full SHA and each of the seven reference images, then performs **one** conditional PUT. It refuses unknown/timeout results and does not automatically repeat it.
- A separate **protected** read-only GH workflow, introduced in PR #368, must be invoked again after the user's one-shot upload to independently GET the entire object and compare metadata, size and SHA-256. A signed URL or successful HTTP PUT alone does not establish complete durable ingestion.
- No new telephone upload of source ZIP is necessary. The old Oracle generator, accounts, points and 8K V1 model are preserved.

## GO / NO-GO

| Step | Status |
| --- | --- |
| Original corrected four-view source on Oracle | VERIFIED |
| R2 target initially | **MISSING**, live proof run 39147870025 |
| Sealed-create-only transfer helper | CODE PREPARED; release gated by PR CI and marker |
| One-hour capability minted | NOT YET |
| Owner one-off PUT from Cloud Shell | NOT YET |
| Full R2 source readback | NOT YET |
| Commercially approved TRUE_MULTIVIEW_4 engine installed and tested | **MISSING** |
| Paid on-demand H100 | NOT STARTED |

Only after the real multi-view engine consumes all four camera view hashes, proven provider access/current H100 hardware and quoted rates, and a complete R2 input readback is the paid one-test request permitted. The previous front-only TRELLIS.2 output must not be used in its place. No old Oracle durable admission should be reinstalled or restarted.

This script does NOT claim the owner has transferred a model or that any Blender FBX/OBJ/BLEND V2 output exists.
