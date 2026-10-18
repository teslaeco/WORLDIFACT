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

The second execution, GitHub run `39154499785` at commit
`b447cdd4f558597c1e7814d68521499b2b4a7b8a`, passed CPU review, then received
`bad_request` from creation. No Pod was created. Both the controller and the
independent cleanup reconciled absence. This attempt incorrectly requested
5 GB of Pod-local storage: the current REST v2 schema requires at least 10 GB.
The CLI maps both HTTP 400 and 422 to `bad_request`; the old receipt retained
only that code, so storage validation is a confirmed defect, not a claim that
all possible rejection reasons have been observed.

`ops/CUBE_FILM_PLACEMENT_20261018.json` continues the same authorized film after
those two closed attempts. It retains the 1,190-second workload deadline and
USD 1/hour ceiling. Fresh inventory must show both previous task Pods absent.
The request now explicitly allocates 10 GB of Pod-local workspace mounted at
`/workspace` and a 30 GB container disk. No network volume is attached or
created. Pod-local workspace is deleted with the Pod. The exact allocation is
checked before recording; absent initialization fields may populate briefly,
while known conflicting allocations are rejected.

Selection now requires usable stock in a named data center and pins creation
to that location. Overall catalog stock can include community capacity even
when a GPU supports secure cloud, so that overall flag alone is insufficient.
Higher data-center stock takes precedence over GPU preference. The receipt
retains the public data-center identifier, normalized stock level, whitelisted
configuration fields, HTTP error status and a constrained technical error
category. Arbitrary provider messages and account data do not enter logs.

Runpod automatically injects a Pod-scoped API key into its containers. The
bootstrap unsets it before dependency and recorder processes instead of treating
its presence as evidence that the CI account key was uploaded. The CI account
key remains confined to the runner's control-plane CLI process.

The third execution, run `39155790590` at commit
`0445f712d3c171537ee51d9adb288b93bac78f5e`, successfully created an RTX 4090
in `EU-RO-1` at USD 0.89/hour. Image, one-GPU count, 10 GB workspace and 30 GB
disk were correct. The runtime reached `running`, but GPU identity was unavailable to validation.
The accepted initialization path is consistent with an omitted or empty
`gpuTypeId`; the recorded snapshot combined missing and unapproved identities,
so subsequent diagnostics also retain field presence and type.
The controller deleted the Pod after seventeen seconds and independent cleanup
verified absence. No recording started.

The pinned CLI source maps GPU identity only from REST v2 `gpu.id`; the optional
machine block contains placement/cloud only and cannot recover a missing name.
`ops/CUBE_FILM_HARDWARE_20261018.json` therefore requires read-only SSH
`nvidia-smi --query-gpu=name --format=csv,noheader` to prove exactly one assigned
GPU matching the selected approved type before upload or rendering. An absent
REST identity may reach that hardware check; any known conflicting identity is
still refused. Image, GPU count, storage, task ownership and rate remain strict.
All three preceding task names must be absent, and the remaining controller
workload deadline is reduced to 1,160 seconds. Bootstrap diagnostics preserve
the last meaningful stage and runtime preparation errors for review.

The fourth execution, run `39156570165` at commit
`57016905c76d39396b0a581d6fb865869856cfa5`, confirmed that the provider actually
omits `gpuTypeId`, then independently verified the assigned RTX 4090 through
SSH. System dependencies installed successfully. Graphics preparation stopped
when the exact NVIDIA 595.91.07 driver archive extraction exited with SIGTERM.
The retained bootstrap/prepare logs identify that subprocess; recording did not
start. The controller deleted the Pod after 195 seconds and verified absence.
The next reviewed continuation retains 950 seconds of workload time, all prior
absence checks and the mandatory hardware proof.

The exact NVIDIA archive wrapper calls `kill -15 $$` when tar reports an
extraction error, while suppressing tar stderr. This explains the observed
SIGTERM; the underlying filesystem error was not retained and is not claimed
as known. Graphics preparation now explicitly uses zstd and reads only the two
required regular module files from the checked archive, writing their bytes
without applying archive ownership, links or device metadata. Subprocess
failures preserve bounded stdout/stderr in the sanitized preparation log.
A local reproduction with the exact official archive exposed tar's refusal to
change ownership to UID/GID 1000 (`Invalid argument`). Selective extraction then
passed in 3.773 seconds; both ELF64 module hashes matched vendor tar extraction.
The original Pod's suppressed tar stderr remains unavailable, so matching that
specific filesystem cause to the Pod is an inference.

The fifth execution, run `39157938998` at commit
`bf55b53a5b9df8a1ac462f3cce0efbc8a4728188`, successfully prepared NVIDIA Xorg,
verified direct RTX 4090 OpenGL at 1920 by 1080 and depth 24, installed the game
and browser, and loaded all 32 original high-detail models. Browser WebGL
reported NVIDIA, with no lost context or browser errors. The pre-capture
geometry check correctly rejected a 1928 by 1165 browser window around a
1920 by 1080 page, which would have cropped the desktop recording. Capture did
not start. The controller deleted the Pod after 216 seconds and independent
cleanup confirmed absence. The next continuation retains 720 seconds and
requires actual fullscreen page/window dimensions before recording.
The fix was reproduced with the exact Pod versions, Chromium 140.0.7339.186
and Playwright 1.55.1. Native viewport sizing plus a CDP fullscreen request and
Openbox produced exact 1920 by 1080 inner/outer bounds at origin, with DPR 1,
both before and after navigation. The strict geometry gate remains in place;
Openbox startup, identity readiness and tracked-process cleanup passed locally.

The sixth execution, run `39159450204` at commit
`e2b1e291c1c0cd66508bc42436064af6026c24c7`, received a different RTX 4090 host
running NVIDIA 570.195.03. Xorg initialized, then crashed in that driver's
GLX/glcore stack on the first `glxinfo` request, before Openbox or the game.
Both selected module hashes match the checked official 570.195.03 archive;
copying those identical modules again would not resolve the observed failure.
The controller deleted the Pod after 94 seconds. Separate cleanup completed
with `verifiedAbsent: true`, `resourcesDeleted: 0`, and `reconciledAbsent: true`.

The next continuation uses the pinned CLI's documented
`--min-cuda-version 13.2` placement filter (`gpu.minCudaVersion` in REST v2),
then independently reads `nvidia-smi` through SSH and requires NVIDIA driver
595.45.04 or newer before workload upload. NVIDIA's CUDA 13.2 release table
identifies that corresponding Linux driver baseline. CUDA compatibility alone
is not an exact driver or graphics guarantee, so actual driver readback and
all live GLX/WebGL checks remain mandatory. The known successful graphics run
used 595.91.07. The continuation retains 600 seconds, all previous task-absence
checks, and the unchanged fullscreen, original-model and gameplay gates.

The seventh execution, run `39160338574` at commit
`b91e08109b86997af605ae7735d90c977f31462c`, selected an RTX 4090 in `EU-CZ-1`
and independently verified NVIDIA 610.57.04. GLX, Openbox and native fullscreen
all passed. The original 32 models rendered at 52.6 FPS with four engine-verified
legal moves, 130 animation frames and no hidden frames or lost WebGL context.
The preflight stopped because the rendered-level observer recorded intro
levels 1 through 7, missing level 0. No candidate movie was captured or promoted.
The controller deleted the Pod after 184 seconds at USD 0.89/hour, and the
independent cleanup log at 19:55:07 UTC confirmed sustained absence. The next
continuation retains 480 seconds and the same driver, fullscreen and gameplay
requirements while correcting synchronization of the original intro's first
rendered level.
The original startup sets level 0 once, while its 280 ms interval subsequently
emits levels 1 through 7. The recorder now starts that unchanged native sequence
inside a browser animation-frame callback and submits its real initial scene
render there. Observations require a real render with matching board/intro
levels, and the gate requires the exact ordered sequence 0 through 7. Nothing
is inserted into telemetry without a draw. A focused offline regression with
the actual native controller and observed render stub reproduced the old
missing-zero result, verified the corrected sequence and unchanged native
timers, and still rejected a deliberately omitted middle level. This verifies
scheduling; the next live run must verify the footage. The seventh-run data
does not retain precise first-frame timing, so that scheduling gap is the
reproduced explanation, not a directly measured delay from that Pod.

The eighth execution, run `39161306090` at commit
`0d5257950ec6acf5b032bc35e6f9d2da88cc3e59`, successfully recorded and verified
the film on an RTX 4090 with NVIDIA 595.91.07 in `EU-RO-1`. The final H.264
MP4 is 1920 by 1080, 30 FPS, exactly 900 frames and 30.000 seconds, with
30,260,123 bytes. Its SHA-256 is
`38e83c2d39394353ab6b3f6293ca21a36317ebef10ffe16e6913a7643af43a20`.

All 32 original high-detail models loaded before capture. Intro levels 0 through
7 were actually rendered in order. Capture ran at approximately 60 rendered
FPS with 713 observed mesh changes. Decoded QA found 60 distinct samples, no
blank sample and movement across all 59 adjacent sample pairs. The first 30
seconds contain 20 legal move events; metadata event 21 occurs at 30.5969
seconds during encoder finalization and must not be described as part of the
30-second movie. There is no audio track.

Visual review confirmed the original game UI and an above-board camera.
The active-level camera can place the lowest board and stationary pieces below
the bottom edge or behind the native toolbar around 8 to 10 seconds; the
active upper board and moving piece remain visible. Do not describe every
board and piece as always fully framed. Camera Y remained at least 13.979 and
elevation between 29.47 and 31.19 degrees.

The controller deleted the task Pod after 220 seconds at USD 0.89/hour and
verified absence. Independent cleanup at 20:07:46 UTC again reported
`verifiedAbsent: true`, `resourcesDeleted: 0`, and `reconciledAbsent: true`.
The successful run's modeled GPU cost is USD 0.0544, not an invoice. No task
Pod remains. The verified MP4 was made available as
`Cube_Chess_512_AI_1080p.mp4` after matching its downloaded artifact hash.

Primary implementation references:
- https://github.com/runpod/runpodctl/blob/v3.0.1/internal/api/podcreate_v2.go
- https://raw.githubusercontent.com/runpod/docs/main/api-reference-v2/openapi.json
- https://docs.runpod.io/api-reference-v2/catalog/list-gpu-types
- https://docs.runpod.io/pods/templates/environment-variables
- https://docs.runpod.io/pods/manage-pods
- https://docs.nvidia.com/cuda/archive/13.2.0/cuda-toolkit-release-notes/index.html
