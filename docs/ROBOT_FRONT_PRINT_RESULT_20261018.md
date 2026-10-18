# Native-front robot: actual generation and publication

The owner explicitly requested another paid reconstruction, geometry corrections
for printing, and publication of the existing result. This supersedes the earlier
no-paid-retry instruction for the completed four-view experiment. One new GPU
request was submitted; no automatic inference retry was used.

## Actual outputs and public preview

- New model: https://worldifact.xodobrox.workers.dev/robot-front-print-v2/
- Preserved four-view draft: https://worldifact.xodobrox.workers.dev/robot-four-view-v1/
- The earlier H100 V1 and every existing application remain preserved.
- GPU execution: https://github.com/teslaeco/WORLDIFACT/actions/runs/39167000987
- Job: `d64ab0c5-d386-4ac4-8171-18d5b4d13d48`.
- Endpoint `qesfwpnjwld5br` was deleted; independent cleanup confirmed it absent.
- Provider reports 988,638 ms execution and 450,487 ms queue delay. The observed
  H100 SXM rate was USD 4.79/hour; these are execution/rate facts, not an invoice.
- Twenty-one durable files (929,863,382 bytes) were independently hashed after
  cleanup. Original decoder, native original GLB, separate surface GLB, GAME,
  source BLEND, texture evidence and all eight PBR/clay renders were preserved.
- GAME is 195,601,732 bytes, SHA256
  `a3c41ef62a160415de67458b0015a76350a1d58bab9d6880589bd039dd6377e5`.
  Independent local parsing found 991,118 triangles and two decoded 8192×8192
  PNG atlases, with base-color and metallic/roughness roles.
- Publication run 39169385973 succeeded. Version
  `f626baa1-667a-436c-a975-e0a641870d79` passed actual HTTP GET verification of
  514 static assets and 12 routes. The new page and model chunks are included.
  Browser interaction remains blocked by the existing restriction; no bypass
  or browser-based acceptance is claimed.

## Visual and initial manufacturing review

All eight actual PBR/clay renders were inspected against the corrected reference.
The green/blue armored side and exposed mechanical side are present again.
Proportions and major limbs are recognizable; small panels, colors and inferred
rear details remain approximate. This is a working reconstruction, not exact
reference-fidelity certification. Native inference conditions the front crop;
the other three images remain comparison references, not inference cameras.

The GPU's separate surface reconstruction reduced open boundaries substantially,
but its GAME still has 272 face-connected components, 61 boundary edges,
10,900 non-manifold edges and duplicate/degenerate faces. Automatic MAKE was
REFUSED with `VOXEL_COMPONENT_TRACKING_LIMIT`. The first CPU slicer observer
correctly returned `REFUSED_NO_MAKE`; it did not claim that a slice passed.

## Separately modeled CPU manufacturing derivative

A new CPU-only process operates on a copy of the exact GAME hash above. It does
not call Runpod or another model. It removes exact duplicate/degenerate source
faces, retains every source surface voxel on a 0.35 mm grid, adds a 1.65 mm
solid offset, fills enclosed voids and smooths voxel corners. A separate elliptical
base reinforces the measured sole defect and gives both feet common bed contact.
The intended base is 70×60×3.5 mm. These operations intentionally change the
manufacturing geometry; original GAME, native decoder and PBR maps are untouched.

Measured short interior chords are reinforced locally in at most two additional
CPU passes, retaining previous candidates and reports. Checks cover every face
centroid, not just a small sample, but still do not certify the global continuous
minimum wall thickness. Slicer and actual file validation remain independent.
The local candidate has one watertight, consistently wound positive-volume body,
approximately 93.45×59.85×203.70 mm including its base. The local 1,788,844-face
scan found no measured chord below 2.5 mm (minimum 2.5224 mm), with one missing
ray intersection. Its exported STL independently reloaded as watertight, with
consistent winding and zero degenerate faces at the stated check tolerance.
These local facts must not substitute for the final remote files and reports.

CPU execution 39170747229 persisted all three CPU candidates and reports.
The actual final `refined-2` has the same 1,788,844 faces, closure, dimensions,
wall measurements and STL SHA256 as the independently checked local candidate.
Its actual PrusaSlicer execution returned a nonempty toolpath. The overall run
failed later in Blender; it did not discard earlier outputs. The combined
594,777,206-byte encrypted archive exceeded the connector's 512 MiB download
limit. A separate CPU-only finalization, source commit
`2387d56cdaab507276e8f6413e6bab869af077df`, reads only the existing final group,
exports it in a smaller encrypted artifact and renders the pinned GLB directly,
without regeneration or changing geometry. Finalization 39171491820 succeeded. The prior Blender failure was the Ubuntu
build lacking OpenImageDenoiser, not a mesh failure. CPU rendering without
unsupported denoising produced all three images and a compressed MAKE BLEND;
source GLB bytes remained pinned. Final files and renders were independently
saved privately, and two encrypted delivery artifacts are below the connector
size limit. All nine repository CI workflows on finalization source
`2387d56cdaab507276e8f6413e6bab869af077df` passed.

The required local `npm run verify` ran 2,371 tests: 2,369 passed and two native
Chromium regression tests could not run because Chromium is absent. No browser
block was bypassed. Remote CI passed; local `npm run deploy:check` also passed.
Local artifact receipt checks, render inspection and delivery archive identity
are recorded below.
`printReady`, physical-print and supplier acceptance remain false.
No supplier order has been placed.


## Authenticated final manufacturing files

The smaller final MAKE artifact was downloaded, decrypted locally and every
AES-GCM envelope length/SHA256 checked. Independent 3MF XML parsing confirmed
millimeter units, 894,400 vertices, 1,788,844 triangles, a Z=0 base and dimensions
93.4481735 × 59.8499985 × 203.6999876 mm. The final STL hash matches both
PrusaSlicer's input receipt and the independently reloaded closed STL.

- STL: `64f700eed179e9b7b6d82c5ec9de7639a8afac9b0f576fe8c871bc011583a42c`
- 3MF: `e9448b154e685667e1b4ce3aaad13e73311f9773336fdf2d49c7a276781fe03f`
- GLB: `ef64bafccecdb0c148b4cb056784ed68b168d8845e0685bb63d268679046829c`
- Assessment G-code: `a07c6f59eec0df903d6f12b9e4d815c2d7d31df9d005bfaf7d395a1bb1467eee`

PrusaSlicer 2.7.2 returned code zero. Independent G-code parsing confirmed 1,027
layer changes and 3,467,002 extrusion moves. Generic-profile estimates are
31 h 27 min 9 s and 102.84234 m filament (247.36 cm³). These are computational
estimates including supports, not a physical printer measurement. The profile
is PLA, 0.4 mm nozzle, 0.2 mm layers, four perimeters, 20% gyroid, automatic
supports and 6 mm brim on a provisional 220 × 220 × 250 mm Marlin2 machine.
The owner must slice STL/3MF with the actual machine profile before printing;
the bundled G-code is explicitly ASSESSMENT_ONLY.

The first successful neutral renders were visually inspected but overexposed.
Lighting-only CPU run 39171872290 lowers area-light powers to the model's
physical scale and raises samples to 64, keeping the exact pinned mesh. It
writes a separate visual-v2 revision and retains the first BLEND/renders.
No additional paid model inference is involved. Lighting run 39171872290 and all
nine repository CI workflows on `6bf69aaad6f9426dbb106453efd6c4d54a2edf74`
succeeded. All three final neutral images were downloaded, authenticated and
visually inspected. They show a complete static figure attached to its base,
with intentionally rounded/thickened details and visible fine voxel surface
relief. This is a trial FDM derivative, not an exact-CAD or collector-finish claim.
Final MAKE BLEND SHA256:
`c308736985fe7f3e485c730e2d69a60e1d08e38a0a417443bcac217dcd1a1a61`.
The original textured GAME and native reconstruction are unchanged.

## Delivery archive

`WORLDIFACT_robot_STL_3MF_20261018.zip` contains 22 entries: final STL/3MF/GLB/BLEND,
three actual neutral renders, a Polish README, SHA256 manifest, repair/thickness/
independent-export/slicer/render reports, reinforcement evidence, the provisional
resolved/requested profiles and the actual assessment-only G-code. ZIP CRC
validation passed. Archive size is 160,098,893 bytes; SHA256:
`e52341b88f7a93df628d9916d24af00a4638eeecfdeec5b874d07e6281995e92`.
No private decryption key, credentials or signed URLs are included.
