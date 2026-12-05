# WORLDIFACT Creator Mouse and Touch Control source discovery

Observed on 2026-12-02 using local repository inspection and authenticated
read-only GitLab / Cloudflare API calls. No browser, login flow, GPU, existing
mouse asset or live route was changed.

## Canonical mouse

The [Ten Prompt Build article](https://worldifact.com/blog/buildai-ten-prompt-build/)
and [Creator Mouse workshop](https://worldifact.com/atelier/creator-mouse.html)
identify the existing **Edition Codex Micro** concept as the design reference.
The workshop uses the 4K variant initially and offers 1K/4K/8K downloads. Its
source says 336 meshes, 15 materials and two canopy animations in the 8K model;
these figures were not independently remeasured during this UI task.

| Existing asset | Observed R2 size | Recorded R2 SHA-256 metadata |
| --- | ---: | --- |
| [Poster](https://worldifact.com/library/public-file/studio-codex-detail.jpg) | 55,311 B | `3def0134a9d59a603e85f5b8563fccfa85fea5924b979ea9ad86f3caac1529f4` |
| [1K variant](https://worldifact.com/library/public-file/studio-codex-detail-1K.glb) | 1,734,824 B | `d264308769ba3d29bf2b2498e703cbf0ea9adae371407d5cfa0e729fc287a420` |
| [4K variant](https://worldifact.com/library/public-file/studio-codex-detail-4K.glb) | 9,749,452 B | `cb4f3722a55ee8de562b0482c23b7b71b7d44b7a925d5de07084656a0c21a38a` |
| [8K reference](https://worldifact.com/library/public-file/studio-codex-detail-8K.glb) | 26,305,264 B | `ae5548b2fa84bf3ebc08519d34ea06e4d274d6640fb3491f88b9e39902414cee` |

The poster was downloaded as bytes, its SHA-256 recomputed and matched, then
visually inspected. The three GLB hash values above are stored service metadata,
not newly verified downloads. No claim about actual source texture dimensions
is inferred just from the 1K/4K/8K filenames.

Visible design cues include the dark ergonomic shell, translucent canopy with
colored controls, cyan accent and scroll wheel, six numbered circular thumb
buttons, a joystick and a dial. A page may link to the original poster and
library entry; it must not replace the original geometry or claim a physical
working device. The existing workshop explicitly leaves hardware verification
and mechanical clearance pending.

The V5 source specification is
[`showcase/buildai-competition-20261122/PROMPTS_V5_TERRALOGGER_MOUSE_8K.md`](https://gitlab.com/xodobrox/worldifact/-/blob/4bceaa314e2823f39646458deb82ae864e4f1bdd/showcase/buildai-competition-20261122/PROMPTS_V5_TERRALOGGER_MOUSE_8K.md).
It explicitly rejects the older `Codex-Mouse-HQ.glb` from 2026-11-17 as a
substitute. That historical Worker still exists; it is not the selected design.

## RunIcon is a separate existing project

[Blog entry 5](https://worldifact.com/blog/runicon-png-plus/) and
the [RunIcon demo](https://runicon-demo.xodobrox.workers.dev/) concern animated
PNG icons, an icon studio and downloadable Android/desktop packages. Their
decoded JavaScript did not provide the requested keyboard/touchpad controller.
Do not label the Creator Mouse as a RunIcon model or claim the existing Android
package installs input controls in ChatGPT's cloud browser.

## Source ownership and isolated integration

The current blog and workshop are deployed separately from the checked-out
main application:

| Existing Worker | Responsibility |
| --- | --- |
| `worldifact-blog04-buildai-20261122` | Ten Prompt Build article |
| `worldifact-atelier` | `/atelier/*`, including Creator Mouse HTML |
| `worldifact-library` | Canonical edition entry and public-file assets |
| `worldifact-blog05-runicon` | RunIcon article and blog index |
| `runicon-demo` | Standalone icon studio / downloads |
| `worldifact-codex-mouse-20261117` | Historical superseded mouse preview |

Creator Mouse HTML is stored under
`worldifact-artifacts/public/worldifact/atelier-20261122/creator-mouse.html`.
Canonical mouse files are stored under
`worldifact-artifacts/public/studio-editions-20261118/codex-detail*`.
The library Worker maps `/library/public-file/studio-*` to this latter prefix.

New code belongs to a standalone `packages/touch-control/` directory, plus
reviewed plugin overlay source. Proposed branch:
`codex/worldifact-touch-control-20261202`. GitHub main inspected at
`68e87a69c8c02912275c9fc3610e401ec5fe0940`; GitLab main inspected at
`4bceaa314e2823f39646458deb82ae864e4f1bdd`. Separate PR/MR preserve each
repository's main history and keep Unreal drafts #526 / !232 unchanged.

The owner approved `/tools/touch-control/` as an isolated route. A dedicated
static Worker needs no account secret, GPU, existing Worker service binding or
remote input receiver. Deployment instructions and failure-path tests live in
the new package's deployment folder. The same-document demo and optional
Manifest V3 extension must state that control of the separate ChatGPT cloud
browser session remains unavailable.
