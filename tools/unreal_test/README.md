# WORLDIFACT Unreal asset review pipeline

This toolset implements evidence collection for the December 2 owner request. It does not install Unreal, generate a human, certify photorealism, or turn a Blender render into an Unreal result. `task-catalog.json` records the complete work queue and evidence-backed partial states. Generated or reviewed Blender candidates remain separate from Unreal-tested and final-quality acceptance.

## Run

```sh
python3 -m pip install --isolated -r tools/unreal_test/requirements.txt
python3 -m unittest discover -s tests/unreal_test -v
blender -b --python tools/unreal_test/capture_blender.py -- /private/asset/model.glb /private/asset/views 1024
python3 tools/unreal_test/evidence.py /private/asset/manifest.json
```

Blender receives an actual GLB in a separate process, measures its evaluated mesh and imports its materials. No decimation or triangle ceiling is applied. CPU Cycles is the default, so capture does not implicitly start a cloud GPU. The capture script declares `z_up_front_negative_y` and uses the model's existing coordinates: front -Y, back +Y, left -X, right +X, top +Z, bottom -Z, then four elevated diagonal views at ±X/±Y/+0.65Z. Orient the source deliberately before export; this tool does not guess anatomical forward. Orthographic framing encloses the complete bounding sphere. These are ten views total, not ten generated interpretations of an image. Studio lights are temporary review objects. The validator also accepts explicitly declared `z_up_front_positive_x` receipts, rotating the expected plan directions accordingly. Normalized vectors are accepted; diagonal views must face the corresponding elevated corner.

`capture-receipt.json` records actual file sizes, SHA-256, bounds, Blender version, mesh count, evaluated vertices and triangles. Captures are source-hash-bound. The output directory must be new so previous results cannot be overwritten by accident. Source master geometry is never saved over. Failed rendering leaves an incomplete directory and no completion receipt.

## Asset manifest

The caller assembles a `worldifact-asset-evidence-v1` JSON manifest in the private asset directory:

- `coordinate_frame`: `z_up_front_negative_y` or `z_up_front_positive_x`, matching the actual cameras.
- `artifacts.glb` and `artifacts.blend`: each has relative `path`, integer `bytes`, `sha256`. BLEND must be an uncompressed editable master. GLB must be version 2 with matching total length.
- `geometry`: the measured receipt above, including `measurement_tool: Blender`, source GLB hash and `decimated: false`.
- `captures`: the ten receipt entries, with paths relative to the manifest directory (for example `views/front.png`).
- `pbr`: `base_color`, `normal`, `roughness`, `metallic`, each with the same file fields, PNG `dimensions`, and source GLB hash. Additional maps such as displacement, opacity and subsurface may be included. Requested 8192px output must actually be baked at that size; renaming/upscaling a small map is not equivalent detail.
- `visual_review`: initially `accepted: false`. Only after examining all ten views, record the reviewer, exact source hash, and boolean results for `silhouette`, `materials`, `uv_alignment`, `detail`, `all_ten_views`.

The validator verifies local integrity and manifest consistency; it does not independently prove anatomy, reconstruct topology, check image pixels for realism, or certify engineering/electrical correctness. Pillow fully decodes PNGs and compares decoded pixels to reject truncated files, exact copied captures and uniform/transparent frames. This does not detect every empty composition or establish photorealism; independent opening and visual review remain necessary. GLB position/index accessor types, binary ranges, finite coordinates and vertex indices are checked before counting active-scene triangles. A structurally valid but unreviewed packet returns `publication_ready: false`. **`unreal_verified` remains false** because this validator does not run Unreal. Do not use the visual flag as proof of engine performance or print readiness.

## Integration boundary

Current GitHub source provides the authenticated studio API in `server/studio.ts` and Oracle dispatch in `server/oracle-jobs.ts`. The private GitLab repository retains recovery/release code and is not a byte-for-byte GitHub mirror. Read the actual deployed source before altering the current paragliding page; it was not found in either default branch during this change. Preserve original MCC and photovoltaic-wheel files rather than replacing them with screenshots or primitives.

Keep private reference images, people, provider credentials, signed URLs and original asset binaries outside public Git history. Publish only authorized reviewed derivatives. Use public code in GitHub and mirror these portable tools in the existing private GitLab repository; do not mirror the entire private repository into GitHub.

The public test page must distinguish `planned`, `generated`, `reviewed`, `imported into Unreal` and `tested in Unreal`. Include actual engine version, device, measured FPS/resolution and an engine capture before making performance or Unreal-quality claims. A staged code change and passing unit tests are not a completed game.

## Public gallery preparation

```sh
python3 tools/unreal_test/prepare_gallery.py /private/music-assets public/test-unreal-worldifact
# Optional loom, only after its complete output has been reviewed:
python3 tools/unreal_test/prepare_gallery.py /private/music-assets public/test-unreal-worldifact --extra-manifest /private/textile-assets/gallery-input.json
```

Each input contains `materials_note` and an `assets` array with `id`, measured `objects`, optional `evaluated_triangles`, relative `glb`/`blend` paths and ten `{view, image}` entries. Approved identifiers are the three music devices and optional `textile-loom`, `lighthouse` and `viewing-binoculars`. Each view declares `camera_direction` and the final GLB `source_sha256`; the manifest or asset declares its coordinate frame. Camera labels use `front`, `back`, `left`, `right`, `top`, `bottom` and `diagonal-{front|back}-{left|right}`. Input paths cannot escape their manifest directory. The catalog measures GLB triangles and hashes the models, editable master and source PNGs. Public JPEGs are web derivatives and must not be described as having the original PNG hash. The preparer does not convert or upload assets. It rejects stale triangle counts, duplicate views and missing files; it still cannot independently certify visual realism.

The view count is derived from the actual catalog. Optional studies do not turn pending human, coastal-world, fabric-physics or Unreal work into completed tasks.

Use `--music-scene` only when `music-shop-scene.glb`, `music-shop.blend` and `music-shop-hero.png` are complete in the music asset directory. It adds a separate shared-scene section; a single scene hero is not presented as a ten-view individual-asset inspection. Publication must upload the referenced `scenes/music-shop/` files before enabling this catalog entry.

See [recorded validation and remaining limitations](docs/VALIDATION_STATUS.md) for actual checks, the GitLab quota block and unfinished full-suite/Unreal verification.

The [full-master storage migration](docs/FULL_MASTER_STORAGE.md) identifies the existing 48 MiB generator barrier and separate buffered consumers. It proposes original/preview separation with bounded streaming and preserved access/budget guards. The live generator cap has not been removed. [Publication source and receipt](publication/README.md) describe the isolated deployed test route.

[Optional browser agent tools](docs/WEBMCP.md) expose catalog reads, asset inspection and reversible view selection when native WebMCP is supported. The deployed test browser reported the API unavailable; implemented code/stub tests are not claimed as live native-agent execution. Full geometry now loads only after an explicit button press, with actual MB shown.

## Prepared engine importer

`importer/import_assets.py` and its README provide a hash-bound offline preflight and explicitly enabled import adapter for UE5.8.4. It uses unique isolated Content destinations, refuses source control/overwrites, and checks canonical returned object paths before saving. There are 27 offline importer tests and real offline preflight receipts covering all 12 staged GLBs. Neither a FakeEditor fixture nor a successful preflight establishes engine compatibility or import. See `importer/README.md` for the actual editor procedure and limitations.

## Preparation while engine access is pending

The new tools remain separate from the published gallery and source assets. See [preparation status](docs/TEST_PREPARATION.md).

- [Saved-asset audit](post_import/README.md): read-only UE 5.8.4 adapter for one imported run, saved mesh/material/texture/skeleton inventory, direct dependencies and clean Texture2D dimensions. Prepared, not engine tested.
- [Host preflight](runtime_preflight/README.md): native Linux x86-64 binary/version, effective RAM, explicit disk budget and hardware Vulkan checks. It starts no engine or paid host.
- [GLB preflight](glb_preflight/README.md): actual embedded image/UV/material/rig measurements. The published 12-model snapshot has zero measured structural errors and six warnings; collapsed sampled UVs affect four models. This is not visual or Unreal acceptance.
- [Flight candidate](flight_candidate/README.md): isolated, unserved gameplay changes with a fixed simulation step and input regressions. It is not a published gameplay update.
