# GLB preflight — measured local bytes

Read-only audit. No source model, image or published file was changed. Passing this audit is not an Unreal import test or visual acceptance.

Assets: **12**; errors: **0**; warnings: **6**.

| Asset | Images / sizes | Sampled collapsed UV triangles | Rig | Result |
|---|---|---:|---|---|
| performance-sampler | 2048x2048 × 3 | 0 | static | pass |
| condenser-microphone | no image textures | 0 | static | pass_with_warnings |
| studio-monitor | 2048x2048 × 3 | 55 | static | pass_with_warnings |
| lighthouse | 2048x2048 × 15 | 1988 | static | pass_with_warnings |
| viewing-binoculars | 2048x2048 × 15 | 2080 | static | pass_with_warnings |
| textile-loom | 1024x1024 × 2 | 0 | static | pass |
| pilot-candidate | 512x512 × 2, 1024x1024 × 4, 4096x4096 × 1, 2048x2048 × 3 | 0 | 53 joints | pass_with_warnings |
| tartan-rug | 1024x1024 × 2 | 0 | static | pass |
| mcc | 4096x4096 × 1 | 0 | static | pass |
| pv-wheel | 512x512 × 2, 4096x4096 × 3 | 0 | static | pass |
| linen-curtain | 1024x1024 × 2 | 12264 | static | pass_with_warnings |
| upholstered-chair | 1024x1024 × 2 | 0 | static | pass |

## Concrete findings

### condenser-microphone

- **warning / no_image_textures**: GLB contains no image textures; material detail is limited to exported PBR factors and modeled geometry.

### studio-monitor

- **warning / collapsed_sampled_uv**: Nonzero geometry triangles have collapsed UV in a channel actually sampled by the material; texture/normal detail can collapse into a line or point. `{"count": 55}`

### lighthouse

- **warning / collapsed_sampled_uv**: Nonzero geometry triangles have collapsed UV in a channel actually sampled by the material; texture/normal detail can collapse into a line or point. `{"count": 1988}`

### viewing-binoculars

- **warning / collapsed_sampled_uv**: Nonzero geometry triangles have collapsed UV in a channel actually sampled by the material; texture/normal detail can collapse into a line or point. `{"count": 2080}`

### pilot-candidate

- **warning / rig_without_animation_clips**: Rig/weights exist but GLB contains no animation clips; runtime animation/retargeting remains untested.

### linen-curtain

- **warning / collapsed_sampled_uv**: Nonzero geometry triangles have collapsed UV in a channel actually sampled by the material; texture/normal detail can collapse into a line or point. `{"count": 12264}`

## Interpretation

Collapsed UV is counted only where an exported material samples that UV channel, and only on nonzero geometric triangles. UV outside 0–1 is not an error: wrapping can be intentional. Texture size alone does not establish detail quality. Missing tangents are legal glTF and require importer generation.

The JSON preserves every image hash/dimension, material slot → texture → image → effective TEXCOORD binding, per-primitive numeric/UV/skin measurements, and complete issue context. Skin presence does not establish animation quality. Alpha BLEND and material extensions require target-renderer review, not automatic conversion.
