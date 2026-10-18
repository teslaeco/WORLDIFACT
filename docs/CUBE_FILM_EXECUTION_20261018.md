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

PREPARED: public source recovered; original software-rendering failure identified;
GPU recorder and container bootstrap written and syntax checked. Live NVIDIA
rendering, final visual review and confirmed cleanup remain pending until the
actual workflow artifacts establish them. A successful artifact is then saved
for the user; failed or frozen footage must not be called complete.
