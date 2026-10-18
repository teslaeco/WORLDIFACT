# Robot FDM diagnosis from the owner's screenshots and actual files

Date: 2026-10-19, Europe/Amsterdam. Read-only diagnosis of the previous result;
this report is not acceptance of the overnight repair or a physical print.

## Finding

The owner's complaint has two independently verified causes. The public page in
the screenshots displays the unrepaired textured GAME, while MAKE was only
delivered in an archive. More importantly, the actual closed MAKE also retains
large modeled cavities in the head, torso and limbs. A watertight surface, one
connected body, thick walls and a nonempty slicer toolpath did not establish the
requested filled figurine or reference fidelity.

## Evidence inspected

All ten supplied screenshots were opened individually, as were both current
reference images, the previous front segmentation mask, masked input, mask
contact sheet and all three authentic neutral MAKE renders. Source file paths
are in the owner's scratch upload and `front-print-result-review` directories;
no private model or reference bytes are committed with this report.

| Screenshot | Direct observation |
| --- | --- |
| `Screenshot_20261019-003915.png` | Textured GAME poster, 186.5 MB, interactive-load button. |
| `Screenshot_20261019-003946.png` | Textured GAME, front view, no manufacturing base. |
| `Screenshot_20261019-003948.png` | GAME torso/hip close-up; disconnected-looking armor borders and gaps. |
| `Screenshot_20261019-003954.png` | Armored-side GAME profile; loose rear armor projections and broken contour details. |
| `Screenshot_20261019-003959.png` | Mechanical-side GAME profile; inferred backside armor and shallow shell-like details. |
| `Screenshot_20261019-004009.png` | GAME front view, no manufacturing base. |
| `Screenshot_20261019-004015.png` | Full page explicitly selects GAME and says MAKE "Not exported"; 991,118 triangles, 272 surface components, 61 boundary edges. |
| `Screenshot_20261019-004425.png` | GAME lower-body upward close-up shows exposed sheet edges and spaces behind armor. |
| `Screenshot_20261019-004438.png` | GAME rear/hip close-up shows broad holes in armor and no continuous core behind the visible plates. |
| `Screenshot_20261019-004452.png` | Clay close-up of the GAME's waist/hip, consistent with the saved GAME clay view; it does not show the MAKE base or its thickened geometry. |

The current four-view and presentation-sheet references show continuous dark
backing behind armored panels, a coherent spinal structure, orderly panel seams
and discrete fingers. The screenshots instead show torn-looking panel edges,
fragmented backing and inconsistent inferred rear geometry. These are material
shape differences, not just color differences. The reference pictures are not
calibrated measurements or exact CAD.

Actual GAME identity: SHA256
`a3c41ef62a160415de67458b0015a76350a1d58bab9d6880589bd039dd6377e5`.
Its glTF material is OPAQUE, with back-face culling enabled (`doubleSided=false`).
No transparency material explains the holes. Back-face culling can expose the
appearance of thin or missing backing when viewed from inside; enabling two-sided
rendering would not create a printable volume.

Actual MAKE GLB identity: SHA256
`ef64bafccecdb0c148b4cb056784ed68b168d8845e0685bb63d268679046829c`.
Its authenticated STL hash is
`64f700eed179e9b7b6d82c5ec9de7639a8afac9b0f576fe8c871bc011583a42c`.
The MAKE is neutral geometry without the original PBR textures, visibly rounded
and thickened. Its actual back render also shows a long spinal slot and a
lower-back aperture. The neutral front and side views show loss of panel, facial
and finger definition caused by thickening and smoothing.

## Independent MAKE measurements

The GLB was loaded without materials or remote resources. Its Y-up meter
coordinates were converted to Z-up millimeters as `(x, -z, y) * 1000`; the base is
at Z=0. This audit recomputed:

- 894,400 vertices and 1,788,844 faces.
- Watertight and consistently wound surface, positive volume about
  172,272.756 mm³.
- Dimensions about 93.448 × 59.850 × 203.700 mm.
- Euler characteristic **−22**. For the reported single connected closed
  orientable surface, this corresponds to genus 12. Some handles can be intended
  finger or limb/base gaps; the number alone does not identify 12 defects.

Horizontal plane intersections were computed from the actual triangles. The
table records selected closed outer contours and nested inner contours. Areas
are shoelace areas of the actual section polylines, not bounding-box estimates.
Contour nesting was checked with point-in-polygon probes. Independent Embree
point containment classified the centers of every reported nested hole as
outside model material, confirming actual cavities rather than a shading effect.

| Z above base | Region | Outer section area, mm² | Nested void area, mm² | Void share |
| ---: | --- | ---: | ---: | ---: |
| 25 mm | Left calf | 386.866 | 91.175 | 23.57% |
| 25 mm | Right calf | 385.610 | 90.415 | 23.45% |
| 65 mm | One knee/upper-calf section | 474.778 | 107.801 | 22.71% |
| 65 mm | Other knee/upper-calf section | 464.193 | 127.249 | 27.41% |
| 85 mm | One thigh | 522.743 | 213.965 | 40.93% |
| 85 mm | Other thigh | 450.120 | 126.584 | 28.12% |
| 105 mm | Hip section | 1,358.304 | 606.167 | 44.63% |
| 155 mm | Chest and shoulder section | 2,187.859 | 1,092.112 | 49.92% |
| 165 mm | Upper chest/shoulder section | 2,210.783 | 1,281.649 | 57.97% |
| 195 mm | Head | 448.002 | 174.933 | 39.05% |

Example verified air points, in the coordinate frame above:

- Upper chest: `(0.187, 3.101, 165)` mm.
- Head: `(0.878, -0.837, 195)` mm.
- Calves: `(-17.894, 4.735, 25)` and `(18.116, 4.961, 25)` mm.
- Hip: `(13.213, -0.938, 105)` and `(-12.340, -0.023, 105)` mm.

These are samples that disprove a filled-core claim. They do not measure a global
void-volume percentage or locate every opening. Sections without nested loops
can still contain exterior-connected C-shaped hollows, so a zero nested-loop
count alone is not a sufficient cavity gate.

## Why the earlier checks missed the requested result

`repair_front_print.py` offsets every source surface by 1.65 mm on a 0.35 mm grid,
calls `binary_fill_holes`, smooths at sigma 0.35 mm, retains every source voxel
and adds a base plus local reinforcements. `binary_fill_holes` fills only regions
that are completely enclosed in the voxel grid. Cavities connected to exterior
air through a spinal opening, panel gap or other channel survive that operation.
Their boundary can still form one watertight surface with thick walls.

The all-face normal-ray test measured 1,788,843 valid chords, with no measured
value below 2.5 mm and one missing hit. This establishes sampled local wall
behavior, not that the enclosed body envelope has a filled core. It also does
not certify the continuous global minimum thickness or load-bearing strength.

The previous PrusaSlicer run was real and used the exact STL. Its code-zero exit,
1,027 layers and 3,467,002 extrusion moves established that a toolpath could be
produced. They did not establish that the intended body cavities disappeared,
that every detail had adequate toolpaths or that supports can be removed safely.
The reported 31 h 27 min time and 247.36 cm³ filament estimate include a generic
support/profile choice, not a physical printer test.

**Modeled void and slicer infill are different.** A cavity outside mesh material
does not become part of the body merely by changing 20% gyroid to 100% infill.
The geometry must define the intended body volume first. The slicer may then
use sparse infill inside that volume without making the CAD/mesh a hollow shell.

The source mask is not visibly missing entire limbs or backing regions. The
front mask has 205,616 foreground pixels; 205,615 belong to its principal
component. It contains 39 enclosed holes totaling 140 pixels (largest 17),
and its alpha mask matches the delivered RGBA input. These small mask holes can
be reviewed, but there is no evidence that they explain the large internal
body cavities. The worker demonstrably used the native front image only; side
and back pictures were comparison references, not calibrated input cameras.

## Corrective direction and measurable acceptance gates

1. **Publish the actual MAKE revision beside GAME.** Each selector, poster,
   download and status must bind to the same derivative hash and units. The
   neutral MAKE, current slicer report and section evidence must be visible in
   the page, while original GAME remains available. An asset-hash match confirms
   identity, not manufacturing quality.
2. **Rebuild intentional solid cores by anatomical region.** Fill head, torso,
   pelvis and limb envelopes, including cavities connected to exterior through
   defective seams. Use slice-local/component-local or explicit region rules;
   a whole-robot convex hull would destroy the arm/torso and leg gaps. Preserve
   intended hand openings and the asymmetric external design. Original files
   remain immutable.
3. **Measure the core result.** Test the void points above against the corrected
   mesh, with source-to-candidate registration recorded. Add horizontal section
   checks through every body layer and orthogonal sections through the back and
   hips. Every unexpected cavity above a declared area/resolution threshold
   must be rejected or explicitly classified. Track section continuity, not
   just nested contours, so exterior-open C-shaped hollows are caught.
4. **Keep exterior fidelity separate from interior filling.** Record exterior
   surface displacement by region, high-percentile and maximum values at a
   declared sampling density. Exclude intentional base/core surfaces from the
   exterior comparison. Preserve source surface evidence, but do not equate
   retention of all defective source voxels with accepted appearance. Show
   front, back, both sides and close-up clay renders at the actual print scale.
5. **Verify physical exports again.** Require finite coordinates, millimeter
   STL/3MF, the intended body/component count, zero boundary/non-manifold edges,
   consistent winding, positive volume and explicit self-intersection status.
   Reimport both exported formats and compare topology, bounds and source hash.
6. **Measure walls and connections.** Keep the declared 2.5 mm test target until
   a different printer/material profile is justified. Check ray misses, narrow
   neck/wrist/ankle/finger connections and the base interface independently.
   A repaired missing intersection must not be silently omitted. Do not claim
   certified global thickness from face-normal samples alone.
7. **Assess actual sliced geometry.** Slice the precise final STL/3MF, inspect
   per-layer contours, feature disappearance, isolated islands, bridges and
   supports. Record intended versus sliced core regions and model/support
   filament separately when available. Keep generic G-code assessment-only;
   a machine-specific profile and physical trial remain separate requirements.
8. **Use paid trials to test an explicit hypothesis.** More triangles, another
   seed or an 8192-pixel atlas alone does not fix a missing core or bad rear
   geometry. Each test must preserve raw output, run the same actual MAKE and
   visual/section gates, and report failed candidates honestly. Accept a
   simplified calibration object only as a generator calibration result, not
   as a substitute for the owner's robot.

No paid API call, publication, browser interaction, supplier message/order or
model mutation was performed by this diagnosis. The new overnight authorization
is managed by the root session; older no-retry statements describe prior scopes.
