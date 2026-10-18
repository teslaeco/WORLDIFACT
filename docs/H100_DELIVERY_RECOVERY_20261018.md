# H100 robot delivery recovery — 2026-10-18

## Verified, not yet accepted

- GPU experiment: [workflow 39069183817](https://github.com/teslaeco/WORLDIFACT/actions/runs/39069183817), completed successfully. An actual NVIDIA H100 80 GB was used and the temporary owned endpoint was cleaned up.
- Source result: sealed GitHub Actions artifact `12115291622` (651,920,661 bytes; SHA-256 `a6347d67db949f7d9fd2d2d47d4a288a41488289d946491f5b76240e709afe9c`).
- [PR #347](https://github.com/teslaeco/WORLDIFACT/pull/347) split the existing ciphertext without another Astra/GPU call. [Workflow 39072378787](https://github.com/teslaeco/WORLDIFACT/actions/runs/39072378787) produced:
  - `h100-print-sealed-39069183817-part-a`, artifact `12115632704`, 335,505,009 bytes.
  - `h100-print-sealed-39069183817-part-b`, artifact `12115582879`, 316,435,817 bytes.
- Both split artifacts were downloaded to a temporary local working directory on 2026-10-18. An independent streaming SHA-256 check validated all **8 of 8** sealed chunks against the matching, byte-identical manifests. This check establishes ciphertext integrity **only**; no RSA private key or decrypted model was available in that workspace.
- The original delivery manifest reports 18 verified source/results, `outputs/game.glb` 159,786,744 bytes, 925,468 triangles, 200 mm approximate height and decoded 8192×8192 baseColor + metallicRoughness textures. It explicitly does not claim native optical detail solely from atlas dimensions.
- The automated **MAKE** export was **REFUSED**. `printReady`, `slicerVerified`, `physicalPrintVerified`, `supplierAccepted`, `visualAccepted` and `publicationApproved` remain false.
- [PR #348](https://github.com/teslaeco/WORLDIFACT/pull/348) merged the validated **local** repair/revision gates, but neither the actual repaired geometry nor a publication activation marker was present in main at the 2026-10-18 checkpoint.
- These one-day artifacts expire on 2026-10-18 at approximately 21:47 UTC. Save the downloaded encrypted copies independently before expiration.

## Privacy boundary and next step

The ciphertext is RSA-OAEP-SHA256 key-wrapped AES-256-GCM with authenticated per-chunk headers. The corresponding recipient **private key** was not present in the working session. Neither the ciphertext hash check nor an unrelated new key can decrypt the original delivery. **Do not upload or disclose the private key to the repository, a PR, the public site or a chat.** Keep original source PNGs, worker receipts, original Blender files and full private archive off public pages.

1. If the existing matching RSA private key is available, run a local decrypt+GCM/tag+SHA verification in a private folder, verify the recovered inner ZIP's SHA-256 `e6d29fbfa08359f7bfea13c97ba9b84d6b84fc8563ae5bd1fe09a0e91ffbe6d9` and then inspect `outputs/game.glb`, eight rendered views, QA, decoder and Blender file. Never distribute the unfiltered private ZIP.
2. If the matching private key is lost, **do not regenerate the mesh**. Prepare a new reviewed, read-only collector job which retrieves the same immutable, SHA-bound source assets from private artifact storage and encrypts them to a **new owner-controlled public key**, with no OpenAI POST, RunPod dispatch, customer account changes or deployment. Require independent owner approval before a Production-scoped workflow merge/run.
3. Perform actual front/side/back/three-quarter visual and neutral-clay review; then repair MAKE locally from the recovered real mesh without dropping body parts or closing intentional mechanical openings. Keep GAME and MAKE independent.
4. Validate topology, thickness sampling at neck/wrists/fingers/ankles, physical dimensions, STL/3MF units, measured shape delta, Blender renders and slicer support/islands. Slicer pass does not imply physical supplier approval.
5. Only after review, request owner approval to merge the finite publication marker and deploy the **actual** reviewed GAME and explicitly experimental MAKE. Verify public GET, assets and route; preserve current Oracle, auth, points and billing routes.

## Safety limits

No additional paid GPU/Astra work is required to recover the result. Historical conservative Astra model cost was **$1.05753**, not an invoice. Any cloud read/egress fees or future Production-scope transfer/deployment must be separately considered. Never re-run a paid dispatch after an ambiguous result.

Status: **GAME GENERATED / CIPHERTEXT RECOVERED / PRIVATE DECRYPTION BLOCKED / MAKE REFUSED / PUBLICATION NOT VERIFIED**.

## 2026-10-18 follow-up: owner-only new-key readback prepared

Draft [PR #349](https://github.com/teslaeco/WORLDIFACT/pull/349) now stages the exact alternative above:
- One fixed read-only R2 GET each for the source-bound GAME GLB and eight real PBR/clay renders.
- Nine SHA-256/byte-size predicates bound to the previously verified sealed collector's manifest. The GAME reports 88.8514 × 200.0000 × 52.1473 mm digital bounds.
- A new RSA-3072 public recipient and per-file authenticated AES-256-GCM ciphertext. No prior private key is assumed or copied.
- No RunPod API key, OpenAI API key, inference, GPU creation, database write, customer action, quote submission, public model or deployment.
- Pull-request review [check 39108430564](https://github.com/teslaeco/WORLDIFACT/actions/runs/39108430564) passed without Production secrets. The Production-scoped readback remains blocked until a separately approved merge.
- New owner private key must be backed up **privately outside the repository and its logs** before the approved transfer. The PR includes **only the public key**. The private key generated for this staged recipient is held outside GitHub in the owner's conversation artifacts.
- [Quote preflight](H100_SUPPLIER_QUOTE_TEST_20261018.md) targets one 200 mm PLA/FDM robot. JLC3DP and Sculpteo require exact production geometry for a model-specific price. No quote, upload or supplier approval is claimed.

The old eight ciphertext chunks cannot be decrypted with the new key. The new workflow **re-reads** the nine original private files rather than changing, overwriting or relabeling those original archives. A successful readback is not MAKE approval.
