# Dragon V2 delivered to the private owner gallery — 2026-10-23

The real GPU task completed and its original GLB was independently verified and imported into the production owner library. [Open the private preview](https://worldifact.xodobrox.workers.dev/account/models?model=b7751195-6968-4fe1-b378-4f6a201dcd96) while signed in as the owner; the library provides the authenticated original-file download.

| Evidence | Confirmed result |
| --- | --- |
| Generation | [Run 39937188024](https://github.com/teslaeco/WORLDIFACT/actions/runs/39937188024), one Runpod task `450501b6-99ad-4c79-a575-3d8541df1f3f-u1`, provider `COMPLETED` |
| Original GLB | 415,480 bytes, 20,704 triangles |
| SHA-256 | `27c7cc6c068cabd131c2e521ab3294365c50b36499e4a1ac07e025e519c2aa27` |
| Independent verification | Full R2 HEAD/stream/hash, GLB decode and geometry checks passed in the generation workflow's separate readback step |
| Temporary endpoint | `0sce9xowkv8x8q` deletion confirmed at 10:34:15 UTC |
| Production gallery support | [Release 39934864602](https://github.com/teslaeco/WORLDIFACT/actions/runs/39934864602), version `cec3e074-0362-426a-b66b-803779f5966e` |
| Private registration | [Import 39940764382](https://github.com/teslaeco/WORLDIFACT/actions/runs/39940764382), `verified=true`, temporary import bridge cleanup confirmed |
| Code verification | Main CI 39940421638 passed before the protected import |

The generation workflow itself is marked failed: its first result reconciliation raised an unclassified error after the provider completed. The separate readback succeeded, so the existing immutable result was imported once without repeating GPU generation. The original Dragon was preserved. The later capacity-change workflow refused the now-absent temporary endpoint before PATCH; no 24 GB reroute was applied and no second task was sent. Earlier queued/throttled reports were snapshots, not the final result.

This is genuine experimental Shap-E text-to-3D, not a verified high-fidelity/8K or print-ready model. Production registration and download authorization are verified; browser rendering and anatomy/material quality were not visually inspected in this workspace. The encrypted GitHub artifact download is blocked here on an unapproved artifact host; use the authenticated owner gallery download. No domain rule was changed. The final provider invoice remains unverified; the new-task allowance was USD6 and existing endpoint standing charges are separate.

Still unfinished: four other canonical high-quality neural scenes, the scientific global DEM model, generic multi-profile GPU routing in the customer generator, and the requested payment changes. No completion of those items is inferred from this one imported Dragon. No new Stripe charge or customer point debit was introduced by the import.

## Historical implementation and earlier attempts

# Owner-authorized Dragon V2 GPU attempt

The owner explicitly repeated approval to execute paid GPU generation and asked
for a new Dragon. This supersedes the old prohibition on a replacement run;
the original asset remains immutable. The new UUID is
`b7751195-6968-4fe1-b378-4f6a201dcd96` and uses its own private R2 prefix.

This one-shot uses the existing MIT Shap-E direct text engine, H100 and private
model weights. It produces experimental GAME geometry. It is not an 8K quality,
anatomical correctness, manufacturing, or scientific terrain guarantee. The
image-conditioned legacy endpoint does not accept the console's generic prompt
example, so a dedicated temporary text-conditioned endpoint is necessary.

On the exact reviewed main push, the workflow validates source hashes and builds
a private image derived from the existing pinned native-text image. Only the
current handler/failure-persistence source is copied; weights are unchanged and
verified offline. A single paid /run request follows current price/supply checks
and durable create-only claims. Existing operator limits remain USD6 modeled
maximum, one worker, scale-to-zero, no automatic paid retry. Invoice costs are
separate from modeled quotes. Targeted cleanup runs both inside the operator and
as an independent workflow job. No unrelated endpoint or original is deleted.

The worker saves its GLB in private R2. Independent full-byte readback checks
size, SHA-256 and actual geometry, then encrypts the model to an owner-session
RSA public key. The private key never enters GitHub. No public model upload,
customer points debit, Stripe operation or automatic gallery claim is made.

Execution evidence: [run 39929680047](https://github.com/teslaeco/WORLDIFACT/actions/runs/39929680047)
passed offline checks but failed during the private image build at
`PINNED_NEURAL_MODEL_FILES_UNVERIFIED`. Both `paid_one` and `cleanup` were skipped:
there was no Runpod submission or new GPU model from this run.

The Docker base incorrectly used the first, incomplete native image `61be079…`.
It now uses the CLIP-cached `c867e9c…` digest recorded in
`ops/NATIVE_TEXT_H100_POSTFIX_ONCE_20261022.json`, the successful original Dragon
runtime. Offline weight hashes remain mandatory. The repair updates the exact
reviewed parent and five-file scope without weakening the provider replay guard.
The new Dragon UUID remains unused by this workflow; a repaired main push is the
first possible provider submission, not a paid retry. Actual job/result IDs
must be recorded after successful execution.


The corrected image build in run 39931915592 passed offline weight checks and
produced digest `4e917eb00a1790d6cb960f67d77c4afb4e9c0ca2d04826d0a4cdc59f778d621a`.
The operator then stopped before its create-intent/dispatch claims. GET-only run
39933596392 identified `ALWAYS_ON_ENDPOINT_REQUIRES_REVIEW`: the existing endpoint
had min=1, max=1. All six fixed job claim/result objects were absent; targeted
cleanup confirmed that run's temporary endpoint absent.

The idle scale-to-zero attempt in run 39935326694 did not receive a confirming
readback and stopped before generation. A fresh GET-only run 39935738678 still
shows min=1/max=1 and every new Dragon claim/result absent. The existing endpoint
has not been confirmed changed. No additional PATCH is attempted.

The owner requested additional paid workers. The updated admission explicitly
reviews only their supplied existing endpoint `s461jvmhr256g3`, with min=1/max=1
and a fresh empty-queue/no-running-job check, while keeping its real settings
unchanged. Other always-on endpoints, dedicated pods, higher new-task rates or
active work are refused. This is an explicit, narrowly reviewed cost-policy
change: the USD6 ceiling covers the new temporary task, not the owner's existing
standing charges, whose invoice remains unknown. No inventory is rewritten or
misreported as scale-to-zero. The original operator's actual context, create-only
claims, price ceiling, new endpoint max=1/min=0 and targeted cleanup remain.
The qualified image and still-unused Dragon UUID are unchanged.

Gallery support was actually deployed by run 39934864602 as version
`cec3e074-0362-426a-b66b-803779f5966e`; its verified release reports zero provider
calls and no changed customer records. No native model is registered until its
actual result passes full-byte verification and the protected import completes.
