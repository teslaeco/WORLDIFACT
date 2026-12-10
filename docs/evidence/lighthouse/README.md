# Lighthouse study browser evidence

Open `/experiments/lighthouse?lang=en` or `/experiments/lighthouse?lang=pl` in the running WORLDIFACT app. The page reads the committed reference assets without starting an account session.

| Capture | Viewport | What is visible |
| --- | --- | --- |
| [Desktop overview](desktop-en.webp) | 1366 × 920, English | Authored reference render and downloadable inputs |
| [Desktop model](desktop-3d.webp) | 1366 × 920, English | WebGL preview of the authored reference GLB with a preset camera view |
| [Export from two renders](lighthouse-hull.webp) | Desktop browser, English | An exported visual-hull GLB loaded into the viewer with its inspection and downloads |
| [Image input, model and texture](shap-e-comparison-desktop.webp) | Desktop browser, English | The actual reference render, rotatable Shap-E result and baked UV atlas displayed side by side |
| [Text-conditioned Shap-E result](shap-e-text-en.webp) | Desktop browser, English | Completed neural run and the actual generated GLB in the interactive viewer |
| [Image-conditioned Shap-E result](shap-e-image-pl.webp) | Touch viewport, Polish | Completed neural run and its downloadable model, texture and receipt |
| [Mobile overview](mobile-pl.webp) | 390 × 844, Polish | Render, view selectors and input description in the narrow layout |

These are Chromium screenshots captured at device scale factor 1. The mobile check used touch-enabled viewport emulation. The browser opened the actual PNG studies, sought to two seconds in the four-second orbit video, loaded the plaster texture, rendered the reference GLB in WebGL and produced different canvas images for the front and left views. Keyboard focus, language switching and the absence of horizontal document overflow were also checked. All three exported lighthouse reconstructions and both archived-prediction terrain meshes opened in the interactive viewer. The compiled study also opened both actual Shap-E GLBs. Real WebGL framebuffers differed between the front and left camera views in English and Polish. The [Blender comparison](../../../public/experiments/lighthouse/qa/shap-e-blender-comparison.webp) includes both results and the authored reference from matching camera angles. [Measurements](../../../public/experiments/lighthouse/qa/shap-e-blender-inspection.json)

The final compiled page resolved 31 local link targets in both languages, including the Shop and 30 static downloads. Download bytes matched their source files and were checked for the declared formats. All six navigation anchors resolved. The original R10 chair links to its existing public location, where a HEAD request returned HTTP 200 and 14,975,820 bytes. Final checks verified the 1128 × 996 Blender comparison decoded and the 390-pixel viewport had no horizontal overflow.

## Browser demonstration

[Watch or download the Chromium recording](../../../public/experiments/lighthouse/qa/browser-demo.webm). The same recording is linked from the experiment under **Watch the Chromium demonstration**. On the local compiled `/experiments/lighthouse?lang=en` page, the operator selects the supplied front and side renders, generates the visual hull, downloads its GLB and uses the WebGL camera to rotate the result. The downloaded file matched `lighthouse-render-hull.glb` with SHA-256 `bc303c9d4019ec0a5edce61e5846c7dea121937119ab1d47e96b0ea540e8ceec`. The silent VP9 recording is 23.75 seconds long at 1100 × 760 and decodes in ffmpeg. In the compiled page Chromium played the file and sought to 20 seconds, displaying distinct decoded frames.

## Repeat the input build

Use Blender 4.3.2, Pillow and ffmpeg from the repository root.

```sh
blender -b -t 4 --python-exit-code 1 -P scripts/prepare-lighthouse-inputs.py
node --test tests/lighthouse-reference.test.mjs
ffprobe -v error -show_entries stream=codec_name,width,height,nb_frames,duration public/experiments/lighthouse/inputs/orbit.mp4
```

The same environment reproduced all 11 input files byte for byte. `prompt.txt` is the bilingual input text. The builder renders the colored lighthouse, waterfront and 32 camera frames from the authored scene. The aligned front and right elevations use transparent backgrounds and an identical orthographic scale. The line study and its paired elevations use individually specified strokes. The two-shot calibration clip holds each orthographic view for two seconds. The 81-mesh reference GLB contains the same plaster PNG supplied for download.

## Local Shap-E queue recovery

The first text sampling attempt was stopped before artifact publication to correct the sRGB conversion used for baking the texture atlas. The study displayed the failed state. An explicit retry returned HTTP 202 and created `shap-e-text-44d2a2be5cc34d919ca680a16a4b864f` in place of the earlier `shap-e-text-898d7620136e40e8ab380db30450c569`. The image run kept its existing ID, `shap-e-image-8648b43cb9c74048a4ca39b71858f3b0`, and started ahead of the retried text run.

A Chromium check observed both final IDs, forced the browser offline, reloaded with only status requests interrupted and restored live polling. The tab retained both IDs throughout. The check sent zero POST requests. [Recorded transitions](shap-e-reconnect.json) · [Reproduction command](../../../scripts/experiments/SHAP_E_CPU.md)

## Existing saved worlds and embedded GLBs

On `/account/worlds`, the earlier compiled WorldBlueprint studio exposed **Download WorldBlueprint**. The only world JSON picker in the editor accepted the separate `PrivateWorld` schema. The portable picker in the updated studio uses the existing version 1 parser. In isolated Chromium, **Open WorldBlueprint JSON** and **Download WorldBlueprint** preserved the authored two-object coastal scene in all 469 bytes. Both SHA-256 values were `5e809595680a1d2439f0467258b6f07c795addf1640a63675e12630f47f47cd8`. An invalid replacement left the earlier file available for download. The existing **Import world JSON** and **Export JSON** round trip preserved every private-world field apart from the new world ID assigned at import.

The test also populated a fresh browser device archive with a historical-format entry lacking the later `source` field, using the repository’s existing terrace tower. It opened **Preview 3D** on `/account/models` and selected **Download original GLB**. The downloaded 21,047,056 bytes matched the original SHA-256 `0321c8f76c84d53a33f6fed20d128cd3460b3e24f87ff4bb36ee92f25cf3a3c6`. On `/make`, the original-model picker rendered that download and reported its hash. The file has 110 meshes, 12 materials and 10 embedded images.

Reproduce against a loopback build with `python scripts/experiments/check_legacy_files.py --origin http://127.0.0.1:3000`. The test uses a synthetic read-only account API and a fresh Chromium profile. The signed-out private world picker was disabled. [Machine-readable results](legacy-files.json)
