# Flight logic candidate — local, not published

This candidate fixes concrete logic defects in the isolated seated-pilot preview. It preserves the model URLs, seated-pilot transform, Three.js rendering, standard gamepad button mapping and existing assisted-landing flow. No published file or original integration source was modified. Browser/WebGL, physical controller, Unreal and GPU tests were **not** run.

## Defects and changes

| Observed source defect | Candidate behavior |
| --- | --- |
| `dt = min(.05, elapsed)` discards time below 20 FPS; at 10 FPS flight advances at half speed. | A 120 Hz fixed simulation step consumes ordinary elapsed frame time. Tests at 2, 10, 15, 30, 60 and 144 FPS produce the same state after 12 seconds. |
| Long gaps and resume share the current frame delta; pause/button state can resume into stale elapsed time. | Pause resets the accumulator. The first resumed frame establishes a fresh clock. A gap over 0.5 seconds pauses the preview and discards catch-up time. |
| Free flight stores only AGL then adds the new terrain height; hills lift the pilot automatically, and the 0.3 m minimum prevents ground contact. | Free flight preserves world altitude while moving, recomputes AGL and ends on point contact with the height field. Ground impact grants no landing bonus. |
| Gate proximity compares two relative altitudes despite gates being positioned at terrain height plus their local height. | Gate tests use world coordinates and the actual travelled segment. |
| Assisted landing uses frame-dependent bank damping, can rotate a stationary vertical approach with `atan2(0,-0)`, and omits approach time/distance. | Fixed-time exponential bank damping, a nonzero-motion heading guard and actual approach time/distance. Landing completion/bonus occurs once. |
| Disconnecting a pad or losing focus clears inputs but leaves flight running; a replacement device using the same index can fire held buttons. | Pause on active-pad loss/change, disconnect event, blur or hidden document. Device identity resets edge history; no held action fires on replacement. Identity stays in transient local memory only. |
| One shared boolean lets releasing A cancel a still-held Left arrow or touch finger; shifted WASD may be missed. | Independent physical-key/pointer ownership; keyboard controls use `event.code`. Pause clears held inputs. |
| Simultaneous Start + B can request landing before pause. | Pause/resume takes priority and consumes that action sample. |

The existing 230 m AGL climb ceiling limits upward motion only. Flying over falling ground does not snap the pilot downward to keep an AGL cap; descent remains available. The assisted landing deliberately retains the original terrain-following route. It is an assist animation, not an aerodynamic landing simulation.

## Test evidence

```bash
node --test input.test.mjs flight-core.test.mjs
node --check flight.mjs
node --check flight-core.mjs
node --check input.mjs
```

26 tests cover the existing input contract, replacement/disconnected pads, keyboard/touch ownership, time invariance, irregular frames, five-minute pause/resume, a long stall, world altitude, the climb ceiling over a valley, point terrain impact, a ridge between clear endpoints, gate world altitude, landing preconditions, one-time completion and restart state. `test-results.tap` is the actual Node output. `validation.json` binds source/candidate hashes and records the checks. No fake browser renderer or fake full-game result is included.

`flight-core.mjs` contains only the time step and gameplay calculations needed for these tests. `flight.mjs` continues to own DOM events, Three.js objects, rendering, UI and local save events. `flight-test-prep.patch` is a unified diff relative to the archived input files; it also adds the new core and tests. The original runtime sources remain under `public/test-unreal-worldifact/pilot-flight/` in this repository. Do not copy this candidate over them before runtime review.

## Acceptance still required

- The terrain test is **point collision with an analytic height field**, sampled along movement at intervals no greater than 25 cm and refined at a detected crossing. It is not exact collision against the rendered triangles and does not guarantee detection of an arbitrarily narrow ridge between samples.
- There is no capsule, pilot mesh, canopy, propeller, building, tree or river collision. The seated pose is unchanged; standing, walking and brake grips remain unfinished.
- Validate actual event wiring, disconnect/reconnect, pause controls, model loading, body/terrain clearance and camera behavior in a real browser with a physical controller before publication.
- Existing simplified flight dynamics are preserved. No aerodynamic accuracy, photorealism, performance, Nanite or Unreal acceptance is claimed.

Integration belongs in the existing PR/MR as an unpublished candidate. The published preview must remain unchanged until that runtime review.
