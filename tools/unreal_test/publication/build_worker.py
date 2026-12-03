"""Build an isolated public allowlist, including explicitly linked multipart originals."""
import hashlib
import json
import mimetypes
import re
from pathlib import Path, PurePosixPath

MAX_PART_BYTES = 64 * 1024 * 1024
MAX_PARTS = 1024  # Bounded manifest work; no whole-file buffering or geometry reduction.


def relative_path(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_./-]+", value):
        raise ValueError("Invalid artifact path")
    path = PurePosixPath(value)
    if path.is_absolute() or str(path) != value or any(p in ("", ".", "..") or p.startswith(".") for p in path.parts):
        raise ValueError("Unsafe artifact path")
    return value


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def build(base):
    root = (base / "site").resolve()
    catalog = json.loads((root / "catalog.json").read_text())
    linked, originals = set(), {}
    for asset in catalog["assets"]:
        mode = asset.get("release_mode", "originals")
        if mode not in ("originals", "glb", "renders"):
            raise ValueError("Unknown asset release mode")
        kinds = {"originals": ("glb", "blend"), "glb": ("glb",), "renders": ()}[mode]
        if any(asset.get(kind) for kind in {"glb", "blend"} - set(kinds)):
            raise ValueError("An unpublished file is linked by this asset")
        for kind in kinds:
            path = relative_path(asset[kind]); linked.add(path)
            originals[path] = (asset.get(kind + "_bytes"), asset.get(kind + "_sha256"))
        for view in asset["views"]:
            linked.add(relative_path(view["path"]))
        for detail in asset.get("details", []):
            if detail.get("source_sha256") != asset.get("glb_sha256"):
                raise ValueError("Detail render is bound to another model")
            linked.add(relative_path(detail["path"]))
        if len(asset["views"]) != 10 or type(asset.get("unreal_verified")) is not bool:
            raise ValueError("Invalid evidence claim")
        if asset["unreal_verified"]:
            review = asset.get("engine_review") or {}
            report = relative_path(review.get("report"))
            if not report.startswith("engine-evidence/") or not report.endswith(".json"):
                raise ValueError("Engine proof is outside the evidence directory")
            local = root / report
            if not local.is_file() or digest(local) != review.get("report_sha256"):
                raise ValueError("Engine receipt does not match staged proof")
            evidence = json.loads(local.read_text())
            if (evidence.get("source_sha256") != asset.get("glb_sha256")
                    or not evidence.get("engine_version")
                    or type(evidence.get("imported_assets")) is not int or evidence["imported_assets"] <= 0):
                raise ValueError("Engine receipt does not substantiate this model import")
            linked.add(report)

    scenes = catalog.get("scenes") if isinstance(catalog.get("scenes"), list) else ([catalog["scene"]] if catalog.get("scene") else [])
    for scene in scenes:
        if scene.get("unreal_verified") is not False:
            raise ValueError("Invalid scene evidence claim")
        for kind in ("image", "glb", "blend", "motion", "play"):
            if scene.get(kind):
                linked.add(relative_path(scene[kind]))
        for view in scene.get("views", []):
            linked.add(relative_path(view["path"]))
    for extra in catalog.get("supplementary_files", []):
        path = relative_path(extra["path"])
        if path in linked or not path.startswith(("scenes/", "models/")):
            raise ValueError("Invalid supplementary artifact")
        if type(extra["size"]) is not int or extra["size"] <= 0 or not re.fullmatch(r"[a-f0-9]{64}", extra["sha256"]):
            raise ValueError("Invalid supplementary receipt")
        source = root / path
        if not source.resolve().is_relative_to(root) or not source.is_file() or source.stat().st_size != extra["size"] or digest(source) != extra["sha256"]:
            raise ValueError("Supplementary artifact does not match receipt")
        linked.add(path)
        originals[path] = (extra["size"], extra["sha256"])
    mapping_path = base / "multipart-files.json"
    multipart = json.loads(mapping_path.read_text()) if mapping_path.exists() else {}
    allow = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink():
            raise ValueError("Staging symlinks are not allowed")
        if not path.is_file() or any(p.startswith(".") for p in Path(relative).parts):
            continue
        relative_path(relative)
        if not path.resolve().is_relative_to(root):
            raise ValueError("Staging symlink escapes root")
        if relative.startswith("private-parts/"):
            continue
        if relative.startswith(("models/", "renders/", "scenes/")) and relative not in linked:
            continue
        mime = {".mjs": "application/javascript", ".js": "application/javascript",
                ".py": "text/plain; charset=utf-8", ".gz": "application/gzip", ".glb": "model/gltf-binary", ".blend": "application/octet-stream"}.get(path.suffix)
        allow[relative] = {"type": mime or mimetypes.guess_type(path)[0] or "text/plain"}
    for path, meta in multipart.items():
        relative_path(path)
        if path not in originals or Path(path).suffix not in (".glb", ".blend"):
            raise ValueError("Multipart artifact must be a catalog-linked original")
        if set(meta) != {"parts", "size", "sha256"} or not re.fullmatch(r"[a-f0-9]{64}", meta["sha256"]):
            raise ValueError("Invalid multipart receipt")
        parts = meta["parts"]
        if not isinstance(parts, list) or not 1 <= len(parts) <= MAX_PARTS:
            raise ValueError("Invalid multipart count")
        keys = set()
        for part in parts:
            if set(part) != {"key", "size"}:
                raise ValueError("Invalid part fields")
            key = relative_path(part["key"])
            if not key.startswith("private-parts/") or key in keys:
                raise ValueError("Private part key is invalid or reused")
            keys.add(key)
            if type(part["size"]) is not int or not 0 < part["size"] <= MAX_PART_BYTES:
                raise ValueError("Part size exceeds streaming transport bounds")
        total = sum(part["size"] for part in parts)
        if type(meta["size"]) is not int or total != meta["size"]:
            raise ValueError("Multipart length mismatch")
        if originals[path] != (meta["size"], meta["sha256"]):
            raise ValueError("Multipart bytes/hash do not match catalog evidence")
        source = root / path
        if not source.resolve().is_relative_to(root):
            raise ValueError("Multipart source escapes staging root")
        if not source.is_file() or source.stat().st_size != meta["size"]:
            raise ValueError("Staged original required for multipart binding")
        whole = hashlib.sha256()
        pinned_parts = []
        with source.open("rb") as handle:
            for part in parts:
                part_sha, part_md5 = hashlib.sha256(), hashlib.md5(usedforsecurity=False)
                remaining = part["size"]
                while remaining:
                    chunk = handle.read(min(1024 * 1024, remaining))
                    if not chunk:
                        raise ValueError("Staged original ended inside a part")
                    remaining -= len(chunk)
                    whole.update(chunk); part_sha.update(chunk); part_md5.update(chunk)
                pinned_parts.append({**part, "etag": part_md5.hexdigest(), "sha256": part_sha.hexdigest()})
            if handle.read(1):
                raise ValueError("Staged original grew beyond receipt")
        if whole.hexdigest() != meta["sha256"]:
            raise ValueError("Staged original differs from multipart receipt")
        allow[path] = {"type": "model/gltf-binary" if path.endswith(".glb") else "application/octet-stream",
                       "size": meta["size"], "sha256": meta["sha256"], "parts": pinned_parts}
    for path in linked:
        if path not in allow:
            raise ValueError("Missing gallery artifact: " + path)
    template = (base / "worker.template.mjs").read_text()
    (base / "worker.mjs").write_text(template.replace("/*ALLOWLIST*/{}", json.dumps(allow, sort_keys=True)))
    return {"allowlisted": len(allow), "assets": len(catalog["assets"]), "multipart_originals": len(multipart)}


if __name__ == "__main__":
    print(json.dumps(build(Path(__file__).parent)))
