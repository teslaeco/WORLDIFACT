# WORLDIFACT Unreal asset review pipeline

This toolset implements evidence collection for the December 2 owner request. It does not install Unreal, generate a human, certify photorealism, or turn a Blender render into an Unreal result. `task-catalog.json` is the complete initial work queue; its entries deliberately remain pending until actual output is recorded.

## Run

```sh
python3 -m unittest discover -s tests/unreal_test -v
blender -b --python tools/unreal_test/capture_blender.py -- /private/asset/model.glb /private/asset/views 1024
python3 tools/unreal_test/evidence.py /private/asset/manifest.json
```

Blender receives an actual GLB in a separate process, measures its evaluated mesh and imports its materials. No decimation or triangle ceiling is applied. CPU Cycles is the default, so capture does not implicitly start a cloud GPU. The ten cameras use the model's existing coordinates: front -Y, back +Y, left -X, right +X, top +Z, bottom -Z, then four elevated diagonal views at ±X/±Y/+0.65Z. Orient the source deliberately before export; this tool does not guess anatomical forward. Orthographic framing encloses the complete bounding sphere. These are ten views total, not ten generated interpretations of an image. Studio lights are temporary review objects.

`capture-receipt.json` records actual file sizes, SHA-256, bounds, Blender version, mesh count, evaluated vertices and triangles. Captures are source-hash-bound. The output directory must be new so previous results cannot be overwritten by accident. Source master geometry is never saved over. Failed rendering leaves an incomplete directory and no completion receipt.

## Asset manifest

The caller assembles a `worldifact-asset-evidence-v1` JSON manifest in the private asset directory:

- `artifacts.glb` and `artifacts.blend`: each has relative `path`, integer `bytes`, `sha256`. BLEND must be an uncompressed editable master. GLB must be version 2 with matching total length.
- `geometry`: the measured receipt above, including `measurement_tool: Blender`, source GLB hash and `decimated: false`.
- `captures`: the ten receipt entries, with paths relative to the manifest directory (for example `views/front.png`).
- `pbr`: `base_color`, `normal`, `roughness`, `metallic`, each with the same file fields, PNG `dimensions`, and source GLB hash. Additional maps such as displacement, opacity and subsurface may be included. Requested 8192px output must actually be baked at that size; renaming/upscaling a small map is not equivalent detail.
- `visual_review`: initially `accepted: false`. Only after examining all ten views, record the reviewer, exact source hash, and boolean results for `silhouette`, `materials`, `uv_alignment`, `detail`, `all_ten_views`.

The validator verifies local integrity and manifest consistency; it does not independently prove anatomy, reconstruct topology, check image pixels for realism, or certify engineering/electrical correctness. PNG headers establish dimensions; Blender opening and visual review establish usability. A structurally valid but unreviewed packet returns `publication_ready: false`. **`unreal_verified` remains false** because this validator does not run Unreal. Do not use the visual flag as proof of engine performance or print readiness.

## Integration boundary

Current GitHub source provides the authenticated studio API in `server/studio.ts` and Oracle dispatch in `server/oracle-jobs.ts`. The private GitLab repository retains recovery/release code and is not a byte-for-byte GitHub mirror. Read the actual deployed source before altering the current paragliding page; it was not found in either default branch during this change. Preserve original MCC and photovoltaic-wheel files rather than replacing them with screenshots or primitives.

Keep private reference images, people, provider credentials, signed URLs and original asset binaries outside public Git history. Publish only authorized reviewed derivatives. Use public code in GitHub and mirror these portable tools in the existing private GitLab repository; do not mirror the entire private repository into GitHub.

The public test page must distinguish `planned`, `generated`, `reviewed`, `imported into Unreal` and `tested in Unreal`. Include actual engine version, device, measured FPS/resolution and an engine capture before making performance or Unreal-quality claims. A staged code change and passing unit tests are not a completed game.
