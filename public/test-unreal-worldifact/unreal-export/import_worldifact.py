"""WORLDIFACT Unreal scene import and stand-alone integrity preflight."""
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

ROOT = Path(__file__).resolve().parent


def preflight(root):
    source = root / "scene.glb"
    spec = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    if (spec.get("schema") != "worldifact.unreal.scene/1" or spec.get("source") != source.name
            or not re.fullmatch("[0-9a-f]{64}", spec.get("sha256", ""))):
        raise ValueError("Invalid package manifest.")
    digest = hashlib.sha256()
    with source.open("rb") as stream:
        header = stream.read(12)
        if len(header) != 12:
            raise ValueError("Truncated GLB.")
        magic, version, length = struct.unpack("<4sII", header)
        if (magic, version, length) != (b"glTF", 2, spec.get("bytes")) or length != source.stat().st_size:
            raise ValueError("Invalid GLB header or byte length.")
        digest.update(header)
        for chunk in iter(lambda: stream.read(1048576), b""):
            digest.update(chunk)
    if digest.hexdigest() != spec["sha256"]:
        raise ValueError("The GLB checksum does not match the manifest.")
    return source, digest.hexdigest()


def import_scene(root):
    import unreal
    source, checksum = preflight(root)
    destination = "/Game/WORLDIFACT/Exports/WF_" + checksum[:20]
    lib = unreal.EditorAssetLibrary
    if lib.does_directory_exist(destination):
        raise RuntimeError("Destination already exists. Inspect previous assets at " + destination)
    manager = unreal.InterchangeManager.get_interchange_manager_scripted()
    settings = unreal.ImportAssetParameters()
    settings.set_editor_property("is_automated", True)
    data = unreal.InterchangeManager.create_source_data(str(source))
    if not manager.import_scene(destination, data, settings):
        raise RuntimeError("Unreal Interchange did not complete the scene import.")
    assets = list(lib.list_assets(destination, recursive=True, include_folder=False))
    if not assets or not lib.save_directory(destination, only_if_is_dirty=True, recursive=True):
        raise RuntimeError("Unreal could not verify and save the imported assets.")
    receipt = {"schema":"worldifact.unreal.import-receipt/1","sha256":checksum,
               "engine":unreal.SystemLibrary.get_engine_version(),"destination":destination,
               "assets":[str(item) for item in assets],"level_saved":False}
    (root / "import-receipt.json").write_text(json.dumps(receipt,indent=2),encoding="utf-8")
    unreal.log("WORLDIFACT assets saved. Inspect and save the open level: " + destination)


if __name__ == "__main__":
    if "--check" in sys.argv:
        print("Verified GLB SHA-256",preflight(ROOT)[1])
    else:
        import_scene(ROOT)
