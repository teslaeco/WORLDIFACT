# Lighthouse generator review

Open `/experiments/lighthouse` in the review build. The English/Polish study uses a single authored coastal lighthouse scene. The original model is an input reference. Every generated output records its method or model. The Shop footer links to the study.

## What the two interfaces do

| Capability | Earlier generator | Current Shop and review build |
| --- | --- | --- |
| Text | The historical R6 workflow prepared a priced image from the prompt and submitted it for reconstruction. | The Shop offers priced blueprint or detailed jobs. The study also offers a local CPU Shap-E text experiment with an independent job ID. |
| Images and a drawn subject boundary | The published R6 interface preserved uploaded transparency and used a foreground polygon. | The Shop prepares bounded JPEG references for its existing backend. The restored browser reconstruction separately preserves silhouettes, lets the user mark the subject and generates a downloadable mesh from two labeled views. |
| Video | The public `/world` picker accepts MP4, WebM and QuickTime. Choosing the lighthouse MP4 produced a reference frame at 1.0 seconds. | Before this change the repository Shop rejected the same MP4. It now extracts local JPEG frames at 10%, 50% and 90% of the duration. In the study the user chooses the front and right-side frames. |
| Saved work and retry | The older image flow tied the paid input reference to an account-scoped receipt. | The Shop retains signed job recovery, historical artifacts and validated JSON/GLB import. A change to the selected receipt in another tab now prevents stale callbacks from replacing or clearing the newer selection. The local study queue reuses current job IDs across refreshes. |
| Game export | The existing Earth script wrote a Roblox XML terrain place. The guest game form in `/world` exported an eight-crystal HTML game even when the prompt specified five. | Game Lab and the review form export the playable Roblox place. The restored HTML generator depicts the island and lighthouse and honors a five-crystal request. Both HTML versions were played to completion and restarted in Chromium. The separate Studio tool generates a five-checkpoint course. |
| Native terrain | Archived Surface Flow R10 predictions condition on spatial points and sampled color. | The study reconstructs and textures the terrain meshes from the archived point outputs. A public Shop submission loading 32B has not been demonstrated. |

The historical mobile form and asset tests are tied to the earlier [generator change](https://github.com/teslaeco/WORLDIFACT/pull/531). The study uses normalized geometry for the lighthouse. Compare the same input views against downloads of the three reconstructed models and the independent Blender views. Generated hulls have observed vertex colors, estimated unseen surfaces and an embedded procedural normal map. The original's railings, separate cottage and uneven shoreline illustrate where the reconstruction loses detail.

## Public generator comparison

The Blender contact sheet compares the authored reference with models generated from renders, sketches and video. Each GLB was centered and scaled uniformly to the same upright height. All four use the same orthographic cameras, lighting and framing. The front and right elevations show how closely the tower follows its input contours. The rear three-quarter view reveals the squared base, angular lantern and merged cottage. Regenerate the twelve views with `blender -b -t 2 --python-exit-code 1 -P scripts/experiments/render_hull_views.py`. [Front, right and rear comparison](../public/experiments/lighthouse/qa/blender-hull-views.webp)

On 10 December 2026 a fresh guest Chromium session opened the published generator, selected the same `front.png` and `side.png` as the review build and assigned them to front and right. In advanced settings the tester selected HQ and a 1024 px texture, then used the silhouette reconstruction and download controls. The browser accepted only GET and HEAD network requests throughout the test. The browser attempted zero remote writes. [Published generator](https://worldifact.com/world)

The public interface and the review page both downloaded **985,152 bytes with SHA-256 `bc303c9d4019ec0a5edce61e5846c7dea121937119ab1d47e96b0ea540e8ceec`**. Both files contain 8,720 vertices and 17,572 triangles. Parsing each GLB independently confirmed the same position, index, vertex color, vertex normal and UV buffers. The 8,720 UV pairs have SHA-256 `0687b9275544927f6b239e12dc3d3189471f7e014c55e0eef0acad8bb352ee67`. Both files embed the same 1024 × 1024 normal texture, SHA-256 `1fb1d2ffc719266e7909b3747ef0f5dfe1dcfa2edf96c6477ed237fcd3f31736`. [Matching review download](../public/experiments/lighthouse/exports/lighthouse-render-hull.glb)

The current Account Worlds page can reopen a portable WorldBlueprint v1 and export the same two-object JSON bytes. Importing the complete private-world schema still assigns a new world ID. In Chromium, the library served a legacy 21,047,056-byte embedded GLB unchanged. The Make viewer then rendered its 110 meshes and 12 materials. The browser test used isolated synthetic account responses and no remote writes. [Captured results](evidence/lighthouse/legacy-files.json)

## Runtime paths

The three example meshes were regenerated through the review build in Chromium 156. The render pair took 529 ms from the Generate click to the download link, the sketches 357 ms and the two video frames 289 ms. The full intervals through disk save were 0.78 s, 7.23 s and 7.75 s respectively, including the automated click on the link. Each value is one observation after input selection and video decoding. All three downloads matched the shipped GLBs byte for byte. The receipt includes input and output hashes, both angles, frame times, settings and the pinned source revision. [Browser run receipt](../public/experiments/lighthouse/qa/hull-runs.json)

The detailed Shop form in `src/pages/ShopPage.tsx` validates references and a signed funding offer before submission. `src/lib/studioClient.ts` prepares and persists the receipt, then submits with the idempotency key. `server/studio.ts` stages the request, reserves authorized budget and dispatches to the configured provider. Status and downloads use the saved job. Verified GLB bytes are reused for download or OBJ conversion, and separate job endpoints serve PBR, FBX and Blender artifacts where available. Luna, Sol and Astra are Shop model selections. A selection does not identify a Surface Flow checkpoint.

The historical R6 single-view reconstruction and the multi-view silhouette algorithm are distinct. The browser-only silhouette calculation and its texture export run locally. The Studio plugin offers four procedural sample tools through an OAuth-protected MCP. A verified catalog URL is still outstanding.

## Tests a reviewer can repeat

- `python scripts/experiments/check_shop_inputs.py` opens the actual Shop with simulated unavailable services. The same MP4 file selection previously failed on its unsupported extension. It now yields three distinct JPEG references. The text brief, still and sketch are also accepted, and attachments start zero generation requests.
- `python scripts/check-lighthouse-silhouette.py --help` describes the real-browser generation test. Download the rendered, drawn and video-derived GLBs from the study. [Blender comparison and measurements](../public/experiments/lighthouse/qa/blender-inspection.json)
- The saved-receipt regressions cover delayed prepare, discovery and dismissal. The two-tab browser check uses a synthetic service. After refresh, the newer job survives and recovering it starts zero generation POSTs.
- [Roblox generation and playback checks](../scripts/lighthouse-game/README.md) include opening the actual browser download with Lune and exercising the game handlers. Play in the Roblox Studio engine and its console are pending on a Windows or macOS station.
- [Terrain provenance and measurements](../scripts/experiments/README.md) and [local neural replay instructions](../scripts/experiments/SHAP_E_CPU.md) describe their independent source data and artifacts.
