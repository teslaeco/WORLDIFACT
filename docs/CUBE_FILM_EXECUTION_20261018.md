# Original Cube Chess demo film

The owner authorized one suitable Runpod GPU for completing the real game demo
and renewed the instruction on 18 October 2026. This task is independent of the
WORLDIFACT H100 model experiments and uses no new Astra request.

## Scope

- Public source: `teslaeco/Cube-Chess-512-AI-Open-Source-3D-Chess-Engine-Autonomous-AI-Game-Developer`.
- Exact game commit: `ad46c61e27ab82a9f6471bee184e8bd4f151e9e5`.
- Real `guest.html`, native eight-level intro, native models, legal automated
  moves and original HUD. The existing close-menu action reveals the demo.
- Thirty seconds, 1920 by 1080, 30 FPS, H.264. Side camera movement remains
  above every board plane. Audio is not synthesized by this recording step.

The old CI recorder forced SwiftShader and managed only one move in thirty
seconds. The new recorder requires actual NVIDIA WebGL and verifies moving
geometry, rendered frame cadence, all eight intro levels and decoded pixels.
Neither a running Pod nor a syntactically valid MP4 proves this film succeeded.

## Execution and containment

`ops/cube-film-20261018` is an isolated operations branch. It does not merge into
main or trigger the existing Cloudflare publication workflow. Existing workflow
guards and GitHub Production environment approvals stay in effect.

The first addition of `ops/CUBE_FILM_ONCE_20261018.json` admits one creation
attempt after CPU review and the repository verification commands pass. Reruns
and later source-only pushes do not rent another GPU. A current authenticated
catalog must show one approved graphics GPU in stock at no more than USD 1/hour.
The actual allocated rate is checked again before rendering. No existing Pod,
endpoint, network volume, Oracle installation or production model is changed.

The pinned Runpod CLI operates only in the trusted Production job. Its API key
does not enter the Pod, artifacts or logs. An ephemeral SSH key gives the CI
runner access only to this new container. Public code and a graphics runtime are
copied there. The controller retrieves outputs before deleting the container.

The controller has a twenty-minute workload deadline and `finally` cleanup. A
separate cleanup job validates the task provenance and verifies absence again.
Uncertain creation responses are reconciled and never retried. The provider
does not expose a verified native termination schedule through this CLI;
workload deadlines are not an absolute invoice cap. Any modeled GPU cost is
reported separately from actual billing and excludes unobserved fees.

## Evidence status

The first execution, GitHub run `39153473216` at commit
`cd5e288f443e6387d6707b292f9f161bd8c542cc`, passed all 2,385 repository tests,
the 14 new control-plane tests, TypeScript, HTTP checks, build, foundations and
worker dry-run packaging. It created one RTX 4090 at the catalog rate of
USD 0.89/hour, then rejected the immediate configuration snapshot before SSH.
The controller finished in five seconds and deleted its Pod; the independent
cleanup job confirmed absence again. No film was recorded and no GPU remains
from that run. The failed receipt did not retain the mismatching field, so the
exact first mismatch is not claimed as diagnosed.

The owner requested a one-time GPU use for this film and delegated GPU choice,
then requested completion. The continuation remains that temporary film task;
an exact one-POST limit was an implementation choice, not an owner requirement.
`ops/CUBE_FILM_CONTINUE_20261018.json` permits one reviewed continuation with
1,190 seconds remaining, the same USD 1/hour ceiling and one GPU at a time.
Fresh inventory must show the preceding task Pod absent before another create.
Later source changes and reruns still do not authorize automatic rentals.

The corrected request explicitly allocates 5 GB of Pod-local workspace and a
30 GB container disk. CLI 3.0.1 omitted the entire mounts object for a zero-size
volume, allowing provider defaults; a positive size is sent explicitly and
checked exactly. No network volume is attached or created. Pod-local workspace
is deleted with the Pod. The controller records only a whitelist of technical
configuration fields and waits for absent provisioning fields to populate,
while rejecting known wrong configurations before running a workload.

Runpod automatically injects a Pod-scoped API key into its containers. The
bootstrap unsets it before dependency and recorder processes instead of treating
its presence as evidence that the CI account key was uploaded. The CI account
key remains confined to the runner's control-plane CLI process.

Live NVIDIA rendering and final visual review remain pending. A successful film
is saved only after its actual GPU, legal movement and decoded video checks pass.

Primary implementation references:
- https://github.com/runpod/runpodctl/blob/v3.0.1/internal/api/podcreate_v2.go
- https://docs.runpod.io/pods/templates/environment-variables
- https://docs.runpod.io/pods/manage-pods
