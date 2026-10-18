# H100 V2 — private reference staging via original Oracle Cloud Shell

This helper is an **operational source-transfer step**, not a GPU launch or production generator installation.

## Evidence
The current owner provided three images representing a single robot; the corrected-foot four-view 1448x1086 original is the canonical geometry reference. The immutable local reference archive is:
- filename: WORLDIFACT_H100_V2_THREE_REFERENCES_PRIVATE_ONLY.zip
- byte size: 10,552,952
- SHA256: 4aeae715881d51b3df297a5e54b47aaa318b1ecc54bed986cd9322c08921965e
- contents: three originals, four derived labeled view crops, source manifest; all verified locally.

No image pixels, provider tokens or private RSA keys are committed to this public repository.

## User-controlled Cloud Shell action

1. Save the archive from this conversation to the owner's own device, then open Oracle Cloud Shell in the owner's eu-amsterdam-1 tenancy. From **Menu > Upload**, upload the ZIP into the Cloud Shell home directory without renaming it.
2. Run the exact one-line source-pinned helper from the official WORLDIFACT public repository. Use a reviewed commit SHA in the URL, not a mutable branch name; for the initial review the helper resides on its PR branch.
3. The helper validates the outer SHA256 and every inner source/checksum before any SSH; resolves exactly one running froge-blender via the existing OCI identity; uses the owner's existing original SSH key and **StrictHostKeyChecking=yes**; writes to the remote opc user's private owner-only directory, never touching froge-worker or the application database.
4. The remote file is create-only, fsynced with mode 0600 under a 0700 directory, and repeated identical submission is read back as already-present. Different bytes are refused, never silently overwritten. No log reveals raw images or credentials.

**Current state**: helper staged and tested in PR; the user's current screenshot only establishes Oracle worker/tunnel active, zero active jobs and historical source hashes changed. It does not establish the new reference ZIP was uploaded, R2 was written, or RunPod H100 was launched.

## Following gates

The staged ZIP is on Oracle VM, **not** automatically transferred to private R2, so the next dedicated audited step must establish R2 create-only transfer and whole-file readback with owner-scoped secrets. Then qualify a commercially usable 4-view reconstruction engine; old frontal-only TRELLIS.2 is unsuitable as a proof of multi-view fidelity. Finally admit an on-demand bounded H100 with actual quoted price, no automatic paid retry, immutable output checkpoints, short idle timeout, separate GAME/MAKE and full independent checksum QA.

Do not report generated geometry, a model link, provider cost or publication until actual evidence exists.
