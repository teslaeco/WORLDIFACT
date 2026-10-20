# WORLDIFACT GENERAL3D — universal geometry + separate PBR pipeline

**Source state:** reviewed PR; not evidence of production H100 execution, a model, four-camera conditioning or an 8K customer deliverable.

## What this adds

General purpose object types **person, robot, prop, vehicle, building**, instead of the two fixed 2026-10-17 robot/Halloween requests. A new, separate `worldifact-general-3d-pbr-v1` worker revision preserves all old signed revision identities. It uses the existing *single-image* Microsoft TRELLIS.2 native inference, pinned weight bundle and commercial dependency review. Other viewpoints on generated models are inferred, not truly conditioned by four input cameras; this must be displayed honestly.

A qualified GPU job exports its native GLB and persistent Blender source, renders four real camera views and immediately splits the full textured GLB into:

```text
outputs/separate/
  model.geometry.glb     # indexed meshes, normals and UV, NO embedded image bytes
  model.textured.gltf    # physically references the separate binary and PBR images
  geometry.bin           # same geometry bytes as the geometry-only GLB
  textures/<SHA-256>.png / .jpg
  manifest.json          # every actual encoded image resolution and SHA-256
```

Identical PBR images are reused across materials by SHA-256 (instead of charging memory or data traffic per mesh). A model with hundreds of meshes may legitimately share fewer material atlases; triangle count, mesh count and texture count remain distinct metrics. A request for 8K **fails** unless a real baked map has encoded dimensions of at least **8192×8192**, and even that is not proof of photographic detail. Actual images are not recompressed or resized by the splitter. Results stay `REVIEW_REQUIRED` until side/back and likeness are approved.

## Execution and durable storage

1. Privately put a real masked PNG reference and a separate foreground mask on a **trusted authenticated operator device**. The current source owner archive is not an approved Runpod request or a stored R2 model by itself. If the reference is opaque with studio background, create a real foreground mask first. Do not make a mask by marking the whole image white.
2. Call `tools/general3d/prepare_private.py` from the trusted R2-enabled operator, passing the **real authenticated owner scope SHA-256, a new one-time UUID, reference, mask, subject and review description**. It checks masks and pixels, PUTs the two independent PNGs with exact hashes under `jobs/<scope>/<jobId>/`, then atomically creates the immutable `prepared-general3d.json`. It makes **zero paid provider calls**. A failed or ambiguous upload must be reconciled, not blindly retried.
3. On the single reviewed, exact-path **source-only squash merge**, `.github/workflows/general3d-private-image.yml` runs a protected one-time CPU image build from the previously verified private H100 base digest `sha256:cba3ac8b5cd53f12cbfa0dc76cb25e35584c26c1595e78ca62ec1c575dd046fc`. A changed base commit/marker/diff fails closed. Manual `BUILD-GENERAL3D-PRIVATE-V1` remains available with separately approved base/permissions. The safe receipt publishes the derived private digest without user source images, GPU provisioning or paid provider calls. Running the image does **not** follow automatically.
4. Review the produced image identity and actual SM90 / native H100 compatibility in a qualification. The protected GitHub Production variables `GENERAL3D_APPROVED_IMAGE`, `GENERAL3D_APPROVED_LICENSES=true`, `GENERAL3D_SM90_QUALIFIED=true`, and `GENERAL3D_APPROVED_DISPATCH_SCRIPT_SHA` must be set to **genuinely verified values**, not guessed or blanket-activated.
5. From a single manual GitHub Actions `.github/workflows/general3d-h100-once.yml` run on reviewed `main`, select `ONE-GENERAL3D-H100-MAX-6USD`, exact `job_id` and real authenticated `owner_scope_sha256`. The runner does GET-only provider inventory/catalog, checks full-byte SHA-256 and actual dimensions of **both** private source PNGs before any GPU resource, then creates **at most one** ephemeral H100 Serverless endpoint with min workers 0/max 1 and a 6 USD modelled spend ceiling. It stores an immutable run claim before CREATE and dispatch claim before the **single** POST. Do not rerun on an ambiguous POST ACK.
6. The GPU worker durably uploads raw decoder, original GLB, Blender model and renders first; then separated geometry, PBR maps and manifest with **per-object private R2 write+HEAD SHA checks**; only then commits the final job receipt. The dispatcher verifies final R2 receipt, deletes its own endpoint and writes cleanup evidence. A Runpod scratch disk is never the only copy.
7. Only after visual QA and independent full-byte storage readback, publish hostable binaries through authenticated WORLDIFACT asset delivery. The existing `/experiments/rapper-v6` is a real site but its current local file importer is **not** proof assets are remotely hosted.

## Explicit boundaries

- This engine uses **one image** for actual geometry conditioning. No fake true-multiview claims. It is a reusable first GPU engine, not yet Meshy-level four-view fidelity.
- This PR itself does **not** start Runpod, reserve credits, upload protected owner images, create a Pod, provision or alter volumes, create a paid endpoint, or change Cloudflare billing.
- The protected launcher requires the **actual** generic derivative private image and an already-prepared private R2 job. Existing **H100 PRINT** identities/receipts are not reused.
- Current CIs run only local synthetic geometry, image and mock-provider tests. A green CI alone cannot establish production GPU availability or real owner material fidelity.
- **Never** publish `RUNPOD_API_KEY`, private S3 keys, user image bytes or presigned URLs to the repo or workflow artifacts. Do not expose new usage charges without the user's explicit approved per-run ceiling and provider price evidence.

## Fast offline test and verified non-paid separation

```bash
python -m unittest discover -s tests -p 'test_general3d_split.py' -v
python -m unittest discover -s tests -p 'test_general3d_worker_contract.py' -v
python -m unittest discover -s tests -p 'test_general3d_runpod_once.py' -v

python tools/general3d/split_assets.py existing_model.glb output_directory --require-8k
```

The last command transforms an **already existing verified textured GLB** into a new geometry-only GLB and separate original PBR image files. It does not generate a new neural model or invent 8K if the GLB has smaller images.
