# Isolated seated-pilot flight preview

This patch reuses the archived garden flight scene and its current public environment assets. The original source and original live route remain unchanged. It replaces the low-detail pilot only in a separate preview, with the corrected, rigged seated GLB prepared on 2 December 2026.

Public source files are under `public/test-unreal-worldifact/pilot-flight/`, with the entry page one level above. The integration and offline-transform receipts are adjacent to this document. The original source SHA-256 is dd46970416883f6c579d69f1fd9bcedcbb8889515ebf79b337d2dbdcc3eb4586. No private photographs or original videos are included.

## Proposed publication mapping

| Local file | Public path |
| --- | --- |
| `pilot-flight.html` | `/test-unreal-worldifact/pilot-flight.html` |
| `flight.mjs` | `/test-unreal-worldifact/pilot-flight/flight.mjs` |
| `input.mjs` | `/test-unreal-worldifact/pilot-flight/input.mjs` |
| `boot.mjs` | `/test-unreal-worldifact/pilot-flight/boot.mjs` |
| `flight.css` | `/test-unreal-worldifact/pilot-flight/flight.css` |

Reuse the gallery's existing same-origin Three.js r186 vendor tree, import map and corrected pilot at `/test-unreal-worldifact/models/pilot-candidate/pilot-seated.glb`. The original motor, canopy, tree, grass and meadow textures remain referenced under `/review/ogrod-o-swicie/assets/`. The isolated route must be explicitly added to the existing publication allowlist; do not broaden access to other files. CSS is external to comply with the publication's `style-src 'self'` policy. This isolated continuation preserves the original scene's Polish localization requested in the Polish project conversation; new implementation comments and engineering documentation use English.

## Behavior

The user explicitly clicks to start loading WebGL and large model files. The preview begins airborne with the authored seated pose; it does not pretend to add a walking or standing-up animation. The source rig's joint transforms and inverse bind matrices are retained. The whole GLB rotates 180 degrees around Y to match the old scene's forward direction. Its measured pelvis anchor is placed at the proposed scene anchor `[0,0.80650383234,-0.21525777876]` metres. The anchor is measured from 342 posed pants contact vertices against the original seat: pants clear its top by 6 mm and the shirt clears the backrest by 12 mm. Offline seat-fit images have been reviewed and the exact offline transforms agree within 1e-5. Runtime brake-line/harness collision inspection is still required. The entry and failure screens link the actual Blender assembly images, labelled as offline evidence.

The controller uses only the browser's standard mapping. Left stick or D-pad controls the flight; right stick orbits external cameras (the pilot/first-person camera deliberately ignores orbit); RT/LT adjusts throttle; A restarts after landing; B lands; Y changes camera; Start toggles pause. Actions use rising edges. A held button cannot fire on first connection, reconnection or focus return. Polling continues while paused, so Start can resume. Unknown layouts fall back to keyboard/touch controls instead of guessing button positions.

Eight tests cover dead zones, diagonal bounds, trigger time integration, repeated-button suppression, reconnect/focus behavior, controller switching, unsupported mappings and combined input. `node --test tests/unreal_test/pilot_input.test.mjs` and `node --check public/test-unreal-worldifact/pilot-flight/flight.mjs` pass. These are logic tests, not evidence that a physical pad or GPU browser has run the scene. The scene exposes honest read-only diagnostics and uses an isolated save key.

## Review still required

- Confirm the old environment assets and final seated GLB load through the production route.
- Inspect seat, motor cage, harness straps, limbs and brake-toggle alignment in an actual WebGL renderer.
- Verify a physical Xbox/PlayStation-style standard-mapped controller, disconnect/reconnect and pause/resume.
- Review performance and mobile memory behavior. Source geometry has not been decimated for this preview.
- The scene remains a WebGL integration preview. Unreal installation, engine import, photorealistic acceptance and game completion are not established by this patch.

Official references checked: [W3C Gamepad working draft](https://www.w3.org/TR/gamepad/) (19 November 2026), [MDN Gamepad API](https://developer.mozilla.org/en-US/docs/Web/API/Gamepad_API/Using_the_Gamepad_API), [Three.js GLTFLoader](https://threejs.org/docs/pages/GLTFLoader.html).
