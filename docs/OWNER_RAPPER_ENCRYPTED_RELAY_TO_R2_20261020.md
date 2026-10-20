# WORLDIFACT Rapper — encrypted source relay to private Cloudflare R2

**2026-10-20 — Source candidate / no GPU and no provider API.**

This is an actionable transfer for the EXACT current Rapper input; it does not
substitute an image-conditioned 3D model or leak source images into a public GitHub repo.

## Local verified owner material

The encrypted upload package, `WORLDIFACT_RAPPER_PRIVATE_R2_SEALED_TRANSFER_20261020.zip`,
was created locally from TWO previously SHA-verified ZIP archives:

| Original owner-only input | Bytes | SHA-256 |
| --- | ---: | --- |
| `WORLDIFACT_RAPPER_4VIEWS_PRIVATE_READY_20261020.zip` | 5,190,569 | `80571d593471f06e52635f544b280c2a63e9c490213c2473050fa89742e15e42` |
| `WORLDIFACT_RAPPER_FOUR_MASKS_AI_QA_REVIEWED_20261020.zip` | 24,614 | `fc2e5fcdd1af20439d2be6b5a72633c3669d13a4a916abc8a3fa7f498d9fc610` |

The two source archives in `WORLDIFACT_RAPPER_SINGLE_R2_TRANSFER_20261020.zip`
are 5,216,291 bytes, SHA-256
`e7dd5ecd88773d624cbcb1a10be030ef82ccf696dd60359cc2e7b9b850f3bdc9`.

The actual transport package is 5,217,760 bytes, SHA-256:
`2e7240cf785aab2ffd8bc81d31fcc01d3e145036c038351a3c630266f9e3f5df`.

Its ciphertext SHA-256 is
`51df10971dc9873c6362fd12675eee0dbf36f5455b197d7815f893448da03a6b`.
No plaintext references are included in this uploaded package. AES-256-GCM encrypts
the private bundle; the one-time AES key is wrapped with RSA-3072 OAEP/SHA-256,
using the already created WORLDIFACT public relay key with fingerprint
`b53f77da41507acff31f9456c0053b6226992d14d8549089256354af4c34788a`.
The corresponding RSA private key must exist in the existing private R2 object;
it is never copied into GitHub, committed or printed.

## ONE remaining external transfer action

The GitHub connector can write UTF-8 source code but cannot upload local
binary conversation attachments to GitHub or R2. The current terminal cannot
reach public HTTPS hosts. Thus **do not pretend that the sealed ZIP is uploaded**.

After reviewing/merging this source PR, the owner can upload the SINGLE
encrypted ZIP file (not the two private plaintext ZIP files) as the **only
file in a new main commit** to this exact GitHub path:

`ops/private-relay/WORLDIFACT_RAPPER_PRIVATE_R2_SEALED_TRANSFER_20261020.zip`

The repository Actions workflow
`.github/workflows/rapper-sealed-private-r2-ingest.yml`
triggers automatically on that path. It requires a first-attempt,
single-file exact SHA-matching commit on main and protected Production
credentials; otherwise it refuses before reading secrets.

The workflow reads the existing private RSA recipient from Cloudflare R2,
decrypts in an ephemeral GitHub runner, checks source SHA and AI-visual-QA
mask provenance, and sends only the exact two ZIP inputs via S3 conditional
create-only `If-None-Match: *` to these *private* keys:

- `owner-sources/rapper-multiview/80571d593471f06e52635f544b280c2a63e9c490213c2473050fa89742e15e42/WORLDIFACT_RAPPER_4VIEWS_PRIVATE_READY_20261020.zip`
- `owner-sources/rapper-multiview/80571d593471f06e52635f544b280c2a63e9c490213c2473050fa89742e15e42/WORLDIFACT_RAPPER_FOUR_MASKS_AI_QA_REVIEWED_20261020.zip`

A full-byte R2 GET/SHA-256 readback is required. Failed or ambiguous
writes are **not retried**. GitHub logs contain only non-sensitive
`PRIVATE_R2_FOUR_VIEW_AND_AI_MASKS_VERIFIED` and both expected hashes.
No source photos, model weights, secret tokens or private key values
are printed. The encrypted GitHub ZIP remains encrypted; no plaintext
reference files should ever be committed.

## After successful R2 receipt

Use a reviewed new read-only native model readiness job with the NEW QA mask
SHA (not the old 24,389-byte draft). Separately verify an immutable
Apache-2.0 model bundle and licensed MapAnything runtime, choose actual
A100/H100 memory and current hourly rate, then execute ONE bounded paid 3D
geometry attempt with targeted teardown and durable R2 GLB/PLY checkpoints.
A GLB **geometry candidate** and target 4K/8K PBR are not a faithful finished
reference mesh. Inspect actual front/side/back renders and only then validate
MAKE with the physical vendor.

## Explicit status

- **DONE locally**: private source and AI-QA mask SHA verification; authenticated
  encryption with an already established WORLDIFACT public RSA recipient.
- **CODED**: protected R2 receiver, conditional create-only writes,
  four-view receipt verification, CPU-only offline tests.
- **MISSING UNTIL LIVE GITHUB RECEIPT**: upload of ciphertext to source repo,
  full-byte private R2 source readback.
- **MISSING**: GPU license/runtime proof, neural multiview render, actual
  4K/8K texture bake, print-ready B2B approval.
- **NO NEW PAID ASTRA CALL**: previously billed plan is stored privately and
  must not be repeated.
