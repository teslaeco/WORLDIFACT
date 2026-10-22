# WORLDIFACT native text-to-3D H100 candidate — 2026-10-22

**Stage:** source-only candidate until a successful private image build with pinned weights and full CUDA/SM90 qualification. It does NOT enable customer requests, debit points, allocate GPU, submit paid Runpod jobs, deploy the Cloudflare Worker, or claim five generated neural models.

## Provenance and why this does not use input images

- Official [OpenAI Shap-E](https://github.com/openai/shap-e), commit `50131012ee11c9d2617f3886c10f000d3c7a3b43`; [CLIP](https://github.com/openai/CLIP), commit `d05afc436d78f1c48dc0dbf8e5980a9d471f35f6`; original repos MIT licensed. Full transitive dependencies and commercial runtime still need verification before monetized admission.
- The existing private owned Runpod image is a **base only**. A separate `Dockerfile.native-text-shap-e` installs and pins source and weights offline; keeps legacy TRELLIS.2 runtime unmodified.
- The Shap-E direct text conditional `text300M` pipeline uses `sample_latents(...,model_kwargs={'texts':[prompt]})` and `decode_latent_mesh`, exports OBJ→GLB with genuine neural geometry and no source PNG or intermediate image. These calls happen only on actual CUDA. A model build is **not proof** inference succeeded.
- Official weight SHA-256 values are exact from [Shap-E's own model manifest](https://github.com/openai/shap-e/blob/main/shap_e/models/download.py); `verify_weights` runs before every GPU job. Runtime downloads are refused by the preflight. A destroyed/incomplete job claim is never paid-retried automatically.
- Input contract requires authenticated 1:1 owner scope/job ID, bounded prompt and seed, job expiration, no reference-image fields, and durable create-only private R2 claim before inference. Runpod worker returns sanitized statuses, immutable GLB metadata and GAME/EXPERIMENTAL/NOT_VALIDATED; never PRINT_READY.
- OpenAI's 2023 Shap-E has notably lower detail than contemporary premium commercial pipelines and does not produce high-resolution PBR texture output. Passing a smoke generation is **not equivalent** to Meshy quality, 8K PBR or a customer-ready model.

## Gates before any paid POST

1. CPU unit tests against mocked GPU+R2 and known weights SHA must pass.
2. Private Docker image with full model weights verified, GHCR privacy read back and immutable image digest published in protected GitHub Actions receipt.
3. Separate H100 paid operator budget, current GPU quote, exact owner identity, one-shot R2 fingerprint and provider dispatch/cleanup; 6 USD maximum GPU spending per one distinct authorized pilot; fully reconciled previous provider charge.
4. CUDA/SM90 inference validation on a real H100, complete GLB re-download & SHA match, preview and mesh QA. On failure no automatic retry.
5. Account-isolated customer backend and private gallery, safe points ledger, separate GAME/MAKE, 8K file delivery and full print validation; until then public feature label remains BLOCKED.

**Do not label this model high fidelity or production ready merely because source tests and Docker build pass.**
