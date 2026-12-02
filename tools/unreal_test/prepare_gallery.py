"""Prepare public gallery metadata/vendor from an actual music-asset receipt.

python3 tools/unreal_test/prepare_gallery.py /private/music-assets public/test-unreal-worldifact
Copies vendor code, not models or private references. Asset publication is separate.
"""
import argparse
import json
from pathlib import Path
import shutil

from evidence import sha256, glb_triangles

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("assets", type=Path)
parser.add_argument("destination", type=Path)
args = parser.parse_args()
manifest = json.loads((args.assets / "manifest.json").read_text())
names = {
    "performance-sampler": ("Performance sampler", "Sixteen performance pads, encoders, display, connectors and hardware in an original desktop instrument design."),
    "condenser-microphone": ("Condenser microphone", "A modeled grille, metal body, shock mount, suspension and connector assembly."),
    "studio-monitor": ("Studio monitor", "A detailed loudspeaker enclosure with separate drivers, fasteners, rear panel and connectors."),
}
assets = []
for entry in manifest["assets"]:
    identifier = entry["id"]
    if identifier not in names:
        raise ValueError("unreviewed gallery identifier")
    glb = args.assets / identifier / (identifier + ".glb")
    blend = args.assets / identifier / (identifier + ".blend")
    if not blend.is_file():
        raise ValueError("editable Blender master missing")
    views = []
    for view in entry["views"]:
        name = view["view"]
        if not (args.assets / identifier / (name + ".png")).is_file():
            raise ValueError("actual render missing")
        views.append({"label": name.replace("diagonal-", "").replace("-", " ").title(),
                      "path": f"renders/{identifier}/{name}.jpg"})
    if len(views) != 10:
        raise ValueError("ten actual renders required")
    assets.append({"id": identifier, "name": names[identifier][0], "description": names[identifier][1],
                   "triangles": glb_triangles(glb), "mesh_objects": entry["objects"],
                   "glb": f"models/{identifier}/{identifier}.glb", "blend": f"models/{identifier}/{identifier}.blend",
                   "glb_sha256": sha256(glb), "glb_bytes": glb.stat().st_size,
                   "views": views, "material_status": manifest["materials_note"], "unreal_verified": False})
args.destination.mkdir(parents=True, exist_ok=True)
(args.destination / "catalog.json").write_text(json.dumps({"assets": assets,
    "receipt_note": "Original Blender geometry · 30 model renders · Unreal test pending"}, indent=2) + "\n")
root = Path(__file__).resolve().parents[2]
vendor = args.destination / "vendor"
for source, target in [("build/three.module.js", "three.module.js"), ("build/three.core.js", "three.core.js"),
                       ("examples/jsm/loaders/GLTFLoader.js", "loaders/GLTFLoader.js"),
                       ("examples/jsm/controls/OrbitControls.js", "controls/OrbitControls.js"),
                       ("examples/jsm/utils/BufferGeometryUtils.js", "utils/BufferGeometryUtils.js"), ("LICENSE", "LICENSE")]:
    destination = vendor / target
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / "node_modules" / "three" / source, destination)
print(json.dumps({"catalog": str(args.destination / "catalog.json"), "assets": len(assets), "unreal_verified": False}))
