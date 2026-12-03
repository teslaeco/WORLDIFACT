# WORLDIFACT · Coastal cast

The two character meshes use MakeHuman anatomical morphs, rig, eyes, garments and footwear from the official CC0 system pack. The new opaque hair roots fit each individual head. The original authored hair fibres consist of tapered triangular strands with a weight of one on the head joint. The game master contains geometry for every strand, the base-colour revision and both skin response maps.

Rebuild in a clean directory using Blender 4.3.2 with its bundled Python, plus a Python interpreter with NumPy, Pillow and SciPy for the skin maps. Place the MPFB checkout and the extracted system pack in two sibling folders under `pilot-candidate/` named `mpfb2/` and `assets/`. Create the sibling `coast-characters/` and copy `build_cast.py` and `render_cast.py` there. Copy `skin_maps.py`, `refine.py`, `render_refined.py` and `verify_cast.py` to `coast-characters/refinement/` and create its `textures/` folder.

From the parent directory run the base generator for each role, then the map generator once, and then fit and render the two grooms. Bash example:

```bash
for role in coastal-sound-engineer harbour-mechanic; do
  blender -b -P coast-characters/build_cast.py -- "$role" pilot-candidate
done
python coast-characters/refinement/skin_maps.py
for role in coastal-sound-engineer harbour-mechanic; do
  blender -b -P coast-characters/refinement/refine.py -- "$role"
  blender -b -P coast-characters/refinement/render_refined.py -- "$role"
done
python coast-characters/refinement/verify_cast.py
```

The final master and GLB are written to `refinement/candidate/models/<role>/`. Ten inspection views and a portrait are rendered from each reimported final GLB. The two character JSON files bind the images to their source file hashes. The public masters already include the fitted groom and all maps.

The original MakeHuman pack and MPFB revision are identified in `sources.json`. The complete upstream license notice is included. [MakeHuman and MPFB licensing](https://www.makehumancommunity.org/about/license.html)
