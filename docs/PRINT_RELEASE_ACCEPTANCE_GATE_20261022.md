# WORLDIFACT manufacturing acceptance: false-positive prevention

This review-only module `server/printReleaseGate.ts` does not mean any model has been printed or sliced. It is source-only and not connected to live generation, Runpod, account billing, private R2 writes or public publication.

The existing binary STL audit (`tools/print_mesh_preflight.py`) checks manifold/winding/volume and requires millimetres; it explicitly returns `printReady:false`. A 3D GAME GLB and even a watertight STL are **not** necessarily usable 3D printer outputs.

The new gate requires for EVERY part of a printable assembly:
- Same verified owner/model identity and immutable original GLB + STL SHA-256;
- A passed STL manifold/volume/bounds audit in mm, verified Blender 3D Print Toolbox intersection and minimum-wall checks;
- Independently produced slicer output for exactly the same STL SHA, legitimate 3D printer bed/nozzle/material/layer settings, no warnings, real G-code SHA and nonzero sliced layers;
- A reviewed tolerance and complete assembly plan, especially for chess pieces, Paris scenes and the large solar/excavation diorama.

**The gate NEVER returns `printReady:true`.** Even passing slicer evidence produces `SLICER_VERIFIED_OPERATOR_REVIEW_REQUIRED`: physical fit, overhang supports and actual printer/device settings still need an accountable operator and possibly a test print. Future production backend integration MUST bind these statements to a signed, server-validated R2 artifact receipt and independently verified slicer result. A browser JSON object is NOT proof. This component does not validate cryptographic signatures and should not be exposed as an unauthenticated trust oracle.

No benchmark scene #452–456 is marked delivered or print-ready by this PR; no paid GPU/AI calls were made.
