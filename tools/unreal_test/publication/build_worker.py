"""Build a strict public allowlist from the finalized gallery staging directory."""
import json
import mimetypes
from pathlib import Path

base = Path(__file__).parent
root = base / "site"
catalog = json.loads((root / "catalog.json").read_text())
linked = {relative for asset in catalog["assets"] for relative in [asset["glb"],asset["blend"],*[v["path"] for v in asset["views"]]]}
allow = {}
for path in sorted(root.rglob("*")):
    if not path.is_file() or any(part.startswith(".") for part in path.relative_to(root).parts):
        continue
    relative = path.relative_to(root).as_posix()
    if relative.startswith(("models/", "renders/")) and relative not in linked:
        continue
    mime = {".mjs": "application/javascript", ".js": "application/javascript",
            ".glb": "model/gltf-binary", ".blend": "application/octet-stream"}.get(path.suffix)
    mime = mime or mimetypes.guess_type(path)[0] or "text/plain"
    allow[path.relative_to(root).as_posix()] = {"type": mime}

catalog = json.loads((root / "catalog.json").read_text())
for asset in catalog["assets"]:
    for relative in [asset["glb"], asset["blend"], *[v["path"] for v in asset["views"]]]:
        if relative not in allow:
            raise RuntimeError(f"Missing gallery artifact: {relative}")
    if len(asset["views"]) != 10 or asset["unreal_verified"] is not False:
        raise RuntimeError("Invalid evidence claim")

template = (base / "worker.template.mjs").read_text()
(base / "worker.mjs").write_text(template.replace("/*ALLOWLIST*/", json.dumps(allow, sort_keys=True)))
print(json.dumps({"allowlisted": len(allow), "assets": len(catalog["assets"])}))
