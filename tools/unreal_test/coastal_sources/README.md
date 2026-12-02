# WORLDIFACT coastal material and lighting study

This is a Blender scene revision, not an Unreal build or a finished photorealistic game.

The original coastal scene remains unchanged. The separate master contains the lighthouse, viewpoint, modeled grass, stairs, pavilion and sea, with a new scanned sand material and photographic sky lighting.

## Geometry and materials

- The dune terrain was subdivided without decimation and now contains 320,000 triangles. Native 8K EXR height data was applied to real vertices with an artistic displacement range of 9 cm. This is not a surveyed beach height measurement.
- Color, roughness and normal maps are original 8192×8192 vendor files, mapped in world metres with one repeat every 30 m. The master packs native 8K JPEG variants for manageable memory. Unmodified higher-bit-depth EXR/PNG source variants are included separately.
- A separate `CoastalMetricUV` channel is selected explicitly for both sand surfaces. Other objects retain their original materials, which are not all 8K.
- The sky is the original 8192×4096 HDRI. It supplies light and reflections; clouds are not volumetric geometry.
- Terrain vertices are about 17.5 cm apart in the central area, with wider spacing at the extended edges. Smaller surface detail comes from normal mapping, not individual modeled grains.
- Water metallic is corrected to zero with an IOR of 1.333. This is a material adjustment; breaking waves and water gameplay still require work.

## Render evidence and limits

The full native-8K render process exited with code 137 during texture allocation on two attempts. The source master preserves 8K maps. The included inspection images use a documented 4096-pixel texture-cache limit at 96 Cycles CPU samples, with no geometry decimation. See `preview-settings.json` for the status of each image. These images are not proof that the full 8K configuration ran successfully.

The source scene, actual dimensions, material provenance and hashes are recorded in the accompanying JSON. `fix_master_uv.py` corrects explicit UV selection on the wet-sand mesh. `render_preview.py` does not overwrite the master. Original private reference footage is not included.

## Asset credits

Scanned sand: [Aerial Beach 01](https://polyhaven.com/a/aerial_beach_01), Rob Tuytel / Poly Haven, CC0.

Sky: [Kloppenheim 03 (Pure Sky)](https://polyhaven.com/a/kloppenheim_03_puresky), Greg Zaal and Jarod Guest / Poly Haven, CC0.

[Poly Haven license](https://polyhaven.com/license). Download metadata was obtained through the official Poly Haven API with a descriptive User-Agent. No website preview or example render was copied.

## Remaining work

Unreal import and GPU viewport verification, full-resolution render on sufficient memory, coastline reconstruction and visual matching, believable surf, vegetation refinement, swimming, driving and controller hardware testing remain outstanding.

Repository note: scene and texture binaries remain in the separate coastal artifact bundle. Place the original `coastal-assets/coastal-world.blend` beside this directory, and the downloaded textures under this directory’s `textures/`, before running the upgrade script. The copied scene-evidence source path is reduced to its basename; bundle hashes refer to the original artifact package.
