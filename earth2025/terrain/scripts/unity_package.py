"""Package the generated Aletsch FBX and Sentinel texture with the Unity scene builder."""
import io
import tarfile
import tempfile
import uuid
from pathlib import Path

SOURCE = Path(__file__).resolve().parent


def add_member(archive, name, data):
    info = tarfile.TarInfo(name)
    info.size = len(data)
    info.mode = 0o644
    archive.addfile(info, io.BytesIO(data))


def build(out):
    destination = out / "DCC" / "Aletsch.unitypackage"
    assets = {
        "Aletsch.fbx": out / "DCC" / "Aletsch.fbx",
        "Sentinel2B.jpg": out / "Aletsch-Sentinel2B.jpg",
        "Editor/BuildAletsch.cs": SOURCE / "BuildAletsch.cs",
        "FieldCredit.txt": SOURCE / "Aletsch-credits.txt",
    }
    inputs = {}
    for name, path in assets.items():
        asset = "Assets/WorldifactAletsch/" + name
        guid = uuid.uuid5(uuid.NAMESPACE_URL, "https://worldifact.com/terrain/2025/" + asset).hex
        inputs[guid] = (asset, path.read_bytes())

    # Place the completed, verified package beside its destination for an atomic rename.
    with tempfile.TemporaryDirectory(dir=destination.parent) as scratch:
        pending = Path(scratch) / destination.name
        with tarfile.open(pending, "w:gz") as archive:
            for guid, (asset, data) in inputs.items():
                add_member(archive, guid + "/pathname", asset.encode())
                add_member(archive, guid + "/asset", data)
                add_member(archive, guid + "/asset.meta", f"fileFormatVersion: 2\nguid: {guid}\n".encode())
        with tarfile.open(pending, "r:gz") as archive:
            for guid, (_, expected) in inputs.items():
                if archive.extractfile(guid + "/asset").read() != expected:
                    raise ValueError(f"Unity asset failed validation: {guid}")
        pending.replace(destination)
    return destination


if __name__ == "__main__":
    build(SOURCE.parent / "out")
