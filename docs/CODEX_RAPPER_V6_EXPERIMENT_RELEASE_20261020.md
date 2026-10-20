# WORLDIFACT Rapper V6 — real separated assets, experimental route, protected release

**Owner intention:** create the best possible faithful 3D version of the sandstone rapper, with separate model GLB and PBR textures, and show it as an Experiment in WORLDIFACT. Owner consents to one bounded H100 attempt; consent never proves provider access, reserves points or permits an unbounded lease.

## Actual produced artifacts in the ChatGPT working container, 20 October 2026

- **Geometry-only UV GLB:** \`WORLDIFACT_Rapper_V6_GEOMETRY_ONLY_UV.glb\`; **18,552,348 bytes; SHA-256 \`68d5869f16392f1c9fba13ffe5e976d661525364c8f29ddb43f5937c39a34af4\`**; 803 separate meshes, 797,496 indexed triangles, 23 materials and normals/UV.
- **Textured glTF external:** \`WORLDIFACT_Rapper_V6_Textured_External.gltf\`, \`WORLDIFACT_Rapper_V6_geometry.bin\` and **10 role-specific ZIP archives** containing 30 independently named \`textures/<role>/{baseColor,normal,metallicRoughness}.jpg\` image files. Full 8K maps exist for sandstone and hoodie, 4K for most clothing and gold, 2K for eyes/black plastic/sclera.
- **Mobile local viewer GLB:** \`WORLDIFACT_Rapper_V6_PBR_2K_MOBILE_PREVIEW.glb\`; 35,309,304 bytes; SHA-256 \`c74ee82b3f0c2da610aefa2090e296f5e9ab56a0d4adcf2223b9fd3701e10038\`. Embedded real 2K PBR (NOT 8K).
- **Actual four-angle V6 renders and manifests** exist locally.
- **Texture provenance:** these maps were extracted byte-for-byte from the previously generated procedural V5 8K atlas GLB and remapped to the V6 geometry. They were not inferred from high-resolution source photographs, nor are they new H100 texture bakes.
- **Geometry provenance:** V6 is a local, modified procedural version of V5. Head/eye projection, shoelaces, sleeves, cap seams, pocket stitching and chain component geometry were changed; this does not constitute photogrammetric multiview reconstruction.
- **Actual visual result:** 4-angle render is available for human QA and is still clearly below the source artwork, particularly in clothing silhouette, shoe fidelity and the head/face. **Human acceptance NOT obtained.**
- **This GitHub PR contains no binary model**, because the attached local reference/model/texture files were not durably staged in private R2, and the GitHub connector exposes text-only source writes. Do not invent a public asset URL.

## Actual website implementation

A new route \`/experiments/rapper-v6\` accepts a user-local GLB, shows it in an interactive Three.js viewer, then allows owner-supplied role-specific ZIPs with real BaseColor, normal and metallic/roughness maps to be applied. The UI is explicitly marked experimental and local-only until actual model files are persistently hosted. The new page never charges or generates anything and does not alter account balances, Cloudflare bindings, Astra, Oracle or existing game portals.

## Production tasks for Codex before claiming online hosted-model delivery

1. Confirm authenticated owner namespace and the exact current GitHub source. Keep source PNGs private; validate all uploaded source SHA256 from prior \`tools/ultra_rapper/verify_package.py\`.
2. Use authenticated owner-controlled R2 upload or an existing registered network volume. Verify specific *volume ID, mount status, capacity, persistence and owner binding*; a network volume is NOT implied merely by previous billing or a Pod container directory.
3. Upload the exact geometry and each PBR ZIP archive from owner-controlled sources to private R2 (or a correctly authenticated storage route). Independently full-read and SHA-256 hash the bytes. Do not point public HTML at unconfirmed R2 private objects or leak signed URLs.
4. Only after source and cost/provisioning/licensing gates pass, run ONE provider-authorized H100 80GB pilot with fixed provider USD cap <=6, max 45 min plus bounded teardown. Verify SM90/native runtime. The pinned current TRELLIS.2 input uses only a front crop; a collage is **not** genuine multi-view conditioning. Prefer true, commercially licensed 4-view geometry or explicitly structured Blender sculpt and precise QA. Never auto-retry a timed-out charged POST.
5. Save geometry GLB first; texture maps and GLTF exports separately. Check head/eye socket/cap brim/hoodie seams/cargo pockets/watch/chain and shoe geometry in 4 actual model camera renders before making final 8K claims.
6. Persist assets, SHA manifest, render/clay comparison, Blender project and valid OBJ/FBX exports **before** stopping or deleting GPU. Temporary disk is not a substitute for durable storage. If Runpod disk is an existing verified persistent network volume, do not buy a second one.
7. Publish through a guarded verified Cloudflare release only after presence, content types and HEAD/GET full hashes work. Set a host URL only with exact actual artifact identity; preserve all remote vars/secrets and billing routes.
8. Report separately: SOURCE/CI/DEPLOY/ACTUAL_H100_GENERATION/ACCEPTED_VISUALS/CREDIT_SETTLEMENT. Never equate CI PASS with having generated a perfect model.

**Current status:** CODED; local separate GLB/PBR assets generated; GitHub CI awaiting verification; no Runpod H100 invocation; no R2 upload; no verified production asset URL. The public UI route may be deployed independently as an explicitly offline/local experimental importer, but must not be advertised as a hosted-model release.
