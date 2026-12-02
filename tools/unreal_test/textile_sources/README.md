# WORLDIFACT — three authored textile products

This package contains editable, actual 3D geometry for a pleated linen curtain, a woven tartan rug and an upholstered walnut chair. Each product has a separate Blender master, a GLB export, a hero render and ten inspection views. The original loom master is preserved separately and was not modified.

The curtain uses a continuous draped mesh with 1.4 mm thickness, additional folded hem layers, individual stitches, open eyelet holes and separate brass hardware. The rug has an explicit 2/2 twill weave with 256 warp yarns, 384 weft yarns, bound long edges and 1,536 individual strands forming its three-ply fringe. The chair uses continuous rounded cushion surfaces, an inclined tufted back, separate piping and stitches, zipper teeth, shaped timber supports and turned legs. Its topstitch segments are projected onto the evaluated cushion surface and exposed along the actual surface normal. The curtain eyelets include continuous metal inner barrels beneath the rounded flanges. Its cushions are not boxes covered by a fabric image.

## Contents

Each product directory includes its `.blend`, `.glb`, `asset-manifest.json`, `hero.png`, a macro `detail.png` and `views/` directory. `gallery-input.json` is the gallery integration contract, including source GLB hashes and camera directions. `validation.json` records actual geometry/image checks. `textile_materials.blend` contains the original loom's five wool materials and packed generated normal/roughness maps, allowing the scripts to run without the loom master. Standalone copies of both maps are in `textures/`.

All textures used for textile microstructure are generated 1024 × 1024 maps. Fabric colors are authored material parameters. There is no claim of 8K scanned materials. Full geometry is retained; no decimation was applied. Blender scene units and construction coordinates are metres, Z up, front toward negative Y. GLB exports use the standard glTF Y-up conversion.

## Honest status

These are newly authored Blender candidates, not an Unreal runtime test or a certified manufacturing design. The folds are explicitly modeled; cloth dynamics, loose microscopic fibers, fabric translucency, collision, interactive production machinery and Unreal/Roblox integration remain to be tested or developed. The rug represents a coarse heavy weave. Macro review still finds its yarns tubular rather than fully fibrous; fiber appearance and end binding remain open quality work. These three models do not complete the entire requested factory, garment sewing, upholstery production or final photorealism standard.

The ten views contain front, back, left, right, top, bottom and four elevated diagonal views of the same saved geometry. The bottom views add a lower softbox so undersides remain inspectable. Macro views show the curtain eyelet and stitches, rug weave and fringe, and chair piping and stitching. Images are actual Cycles renders; no image synthesis or retouching substitutes for geometry. Hero renders use 96 samples at 1200 × 1100. Inspection renders use 32 samples at 900 × 900; macro views use 96 samples at 900 × 900. Grain may remain because denoising is unavailable in this Blender build.

## Reproduce

Use Blender 4.3.2 with NumPy in its bundled Python environment. Run from the extracted package directory:

```bash
blender --background --threads 2 --python build_textile_products.py
blender --background --threads 2 --python render_products.py
blender --background --threads 4 --python render_bottom_views.py
blender --background --threads 4 --python render_details.py
python3 verify_products.py
```

The renderer also accepts `-- --preview`, `-- --asset tartan-rug`, or `-- --resume --threads 4`. Resume retains only completed image files matching their receipts and source GLB hash. Rebuilding may change file hashes across Blender/exporter versions. Scripts write beside themselves. Source user reference images and private media are not included. The geometry and material maps were procedurally authored during this task; no third-party mesh collection, paid inference service or external texture dataset was used.

Repository note: the source material library and generated model binaries live in the separate textile-products artifact bundle; place `textile_materials.blend` beside these scripts before rebuilding. Geometry and stitch repair receipts are in `tools/unreal_test/docs/`. No texture-library binary is embedded in Git.
