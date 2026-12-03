"""Prepare public gallery metadata/vendor from actual asset receipts.

python3 tools/unreal_test/prepare_gallery.py /private/music-assets public/test-unreal-worldifact
Add --extra-manifest /private/textile-assets/gallery-input.json for an optional asset.
Copies vendor code, not models or private references. Asset publication is separate.
"""
import argparse
import json
import re
from pathlib import Path
import shutil

from evidence import sha256, glb_triangles, png_info, camera_matches

NAMES = {
    "performance-sampler": ("Performance sampler", "Sixteen performance pads, encoders, display, connectors and hardware in an original desktop instrument design."),
    "condenser-microphone": ("Condenser microphone", "A modeled grille, metal body, shock mount, suspension and connector assembly."),
    "studio-monitor": ("Studio monitor", "A detailed loudspeaker enclosure with separate drivers, fasteners, rear panel and connectors."),
    "lighthouse": ("Coastal lighthouse", "A reference-led lighthouse study with masonry courses, galleries, railings and lantern glazing."),
    "viewing-binoculars": ("Viewing binoculars", "A modeled coastal viewing instrument with articulated supports, housings and optical details."),
    "pilot-candidate": ("Pilot candidate", "A separate rigged human candidate. Reference likeness, final clothing and photorealistic acceptance remain pending; the existing flight game is unchanged."),
    "mcc": ("MCC cabinet", "Recovered cabinet geometry with inspected repair work; not an electrical engineering certification."),
    "pv-wheel": ("Photovoltaic wheel", "Recovered wheel geometry with authored photovoltaic materials; not a validated power-generation claim."),
    "linen-curtain": ("Linen curtain", "A textile product study with modeled folds and fabric detail."),
    "tartan-rug": ("Tartan rug", "Detailed woven rug geometry retained in the downloadable master."),
    "upholstered-chair": ("Upholstered chair", "A furniture and fabric study with upholstery and structural detail."),
    "textile-loom": ("Textile loom", "An original loom study with modeled warp, weft, rollers and textile hardware."),
}
VIEW_NAMES = {"front", "back", "left", "right", "top", "bottom",
              "diagonal-front-left", "diagonal-front-right", "diagonal-back-left", "diagonal-back-right"}


def source_file(root, relative):
    if not isinstance(relative, str) or Path(relative).is_absolute():
        raise ValueError("asset source must be a relative file path")
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file() or not path.stat().st_size:
        raise ValueError("asset source is missing, empty or escapes its manifest directory")
    return path


def read_manifest(path):
    manifest = json.loads(path.read_text())
    assets = []
    for entry in manifest["assets"]:
        identifier = entry["id"]
        if identifier not in NAMES:
            raise ValueError("unreviewed gallery identifier")
        glb = source_file(path.parent, entry.get("glb", f"{identifier}/{identifier}.glb"))
        blend = source_file(path.parent, entry.get("blend", f"{identifier}/{identifier}.blend"))
        triangles = glb_triangles(glb)
        if entry.get("evaluated_triangles", triangles) != triangles:
            raise ValueError("source receipt triangle count differs from actual GLB")
        if type(entry["objects"]) is not int or entry["objects"] <= 0:
            raise ValueError("measured mesh object count required")
        source_hash = sha256(glb)
        frame = entry.get("coordinate_frame", manifest.get("coordinate_frame"))
        views, seen_names, seen_paths, seen_pixels = [], set(), set(), set()
        for view in entry["views"]:
            name = view["view"]
            if name not in VIEW_NAMES or name in seen_names:
                raise ValueError("unknown or duplicate camera view")
            source = source_file(path.parent, view.get("image", f"{identifier}/{name}.png"))
            if source in seen_paths:
                raise ValueError("capture file reused for multiple views")
            seen_names.add(name)
            seen_paths.add(source)
            dimensions, pixel_hash = png_info(source, require_variation=True)
            if pixel_hash in seen_pixels:
                raise ValueError("capture pixels reused for multiple views")
            seen_pixels.add(pixel_hash)
            canonical_name = name.replace("diagonal-", "").replace("-", "_")
            if not camera_matches(view.get("camera_direction"), canonical_name, frame):
                raise ValueError("capture direction differs from the declared coordinate frame")
            if view.get("source_sha256") != source_hash:
                raise ValueError("capture is not bound to the final GLB")
            views.append({"label": name.replace("diagonal-", "").replace("-", " ").title(),
                          "path": f"renders/{identifier}/{name}.jpg",
                          "source_png_sha256": sha256(source), "source_dimensions": list(dimensions),
                          "source_sha256": source_hash, "camera_direction": view["camera_direction"]})
        if seen_names != VIEW_NAMES:
            raise ValueError("six cardinal and four diagonal actual renders required")
        assets.append({"id": identifier, "name": NAMES[identifier][0], "description": NAMES[identifier][1],
                       "triangles": triangles, "mesh_objects": entry["objects"],
                       "glb": f"models/{identifier}/{identifier}.glb", "blend": f"models/{identifier}/{identifier}.blend",
                       "coordinate_frame": frame, "glb_sha256": source_hash, "glb_bytes": glb.stat().st_size,
                       "blend_sha256": sha256(blend), "blend_bytes": blend.stat().st_size,
                       "views": views, "material_status": manifest["materials_note"], "unreal_verified": False})
    return assets


def prepare(manifests, destination, music_scene=False):
    assets = [asset for manifest in manifests for asset in read_manifest(manifest)]
    if not assets or len({asset["id"] for asset in assets}) != len(assets):
        raise ValueError("empty catalog or duplicate asset identifier")
    destination.mkdir(parents=True, exist_ok=True)
    view_count = sum(len(asset["views"]) for asset in assets)
    catalog = {"assets": assets, "receipt_note": f"Original Blender geometry · {view_count} model renders · Unreal test pending"}
    if music_scene:
        scene_root = manifests[0].parent
        hero = source_file(scene_root, "music-shop-hero.png")
        glb = source_file(scene_root, "music-shop-scene.glb")
        blend = source_file(scene_root, "music-shop.blend")
        dimensions, _ = png_info(hero, require_variation=True)
        catalog["scene"] = {"name": "Music shop study", "image": "scenes/music-shop/music-shop-hero.jpg",
                            "glb": "scenes/music-shop/music-shop-scene.glb", "blend": "scenes/music-shop/music-shop.blend",
                            "triangles": glb_triangles(glb), "glb_sha256": sha256(glb), "blend_sha256": sha256(blend),
                            "source_png_sha256": sha256(hero), "source_dimensions": dimensions, "unreal_verified": False}
    (destination / "catalog.json").write_text(json.dumps(catalog, indent=2) + "\n")
    root = Path(__file__).resolve().parents[2]
    vendor = destination / "vendor"
    for source, target in [("build/three.module.js", "three.module.js"), ("build/three.core.js", "three.core.js"),
                           ("examples/jsm/loaders/GLTFLoader.js", "loaders/GLTFLoader.js"),
                           ("examples/jsm/controls/OrbitControls.js", "controls/OrbitControls.js"),
                           ("examples/jsm/utils/BufferGeometryUtils.js", "utils/BufferGeometryUtils.js"),
                           ("examples/jsm/utils/SkeletonUtils.js", "utils/SkeletonUtils.js"), ("LICENSE", "LICENSE")]:
        target_path = vendor / target
        target_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / "node_modules" / "three" / source, target_path)
    for module in vendor.rglob("*.js"):
        for specifier in re.findall(r"(?:^|\n)(?:import|export)\s[^;]*?\sfrom\s['\"]([^'\"]+)['\"]", module.read_text()):
            target = vendor / "three.module.js" if specifier == "three" else (module.parent / specifier).resolve()
            if not target.is_file() or not target.resolve().is_relative_to(vendor.resolve()):
                raise ValueError(f"missing local module dependency: {module.name} -> {specifier}")
    return {"catalog": str(destination / "catalog.json"), "assets": len(assets), "renders": view_count, "unreal_verified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assets", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--extra-manifest", type=Path, action="append", default=[])
    parser.add_argument("--music-scene", action="store_true", help="Include the completed music-shop scene and hero")
    args = parser.parse_args()
    print(json.dumps(prepare([args.assets / "manifest.json", *args.extra_manifest], args.destination, args.music_scene)))


if __name__ == "__main__":
    main()
