"""Offline preflight and guarded editor import of manifest-bound WORLDIFACT GLBs.

No Unreal import occurs unless run(..., execute=True) / --execute is requested.
The engine adapter is prepared, not engine tested; unit tests exercise policy only.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import struct
import sys
import uuid

CONTENT_ROOT = "/Game/WORLDIFACT/Test20261202"
TARGET_ENGINE_VERSION = "5.8.4"
MAX_JSON_BYTES = 64 * 1024 * 1024  # Metadata bound, not a geometry/BIN limit.
SHA_RE = re.compile(r"[a-f0-9]{64}\Z")
ID_RE = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*\Z")


class ValidationError(ValueError):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


def no_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValidationError("Duplicate JSON key: " + key)
        result[key] = value
    return result


def read_json_bytes(data):
    try:
        return json.loads(data, object_pairs_hook=no_duplicate_keys,
                          parse_constant=lambda value: (_ for _ in ()).throw(
                              ValidationError("Non-finite JSON value: " + value)))
    except (UnicodeError, json.JSONDecodeError) as error:
        raise ValidationError("Invalid JSON: " + str(error)) from error


def safe_relative(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_./-]+", value):
        raise ValidationError("Expected a plain relative POSIX path")
    parts = PurePosixPath(value)
    if parts.is_absolute() or str(parts) != value or any(
            part in ("", ".", "..") or part.startswith(".") for part in parts.parts):
        raise ValidationError("Unsafe relative path: " + value)
    return parts


def checked_root(staging_root):
    original = Path(staging_root).absolute()
    if not original.is_dir():
        raise ValidationError("Staging root is not an existing directory")
    for item in (original, *original.parents):
        if item.is_symlink():
            raise ValidationError("Staging root must not contain symlink components")
    return original.resolve(strict=True)


def confined_file(root, relative, must_exist=True):
    parts = safe_relative(relative)
    path = root.joinpath(*parts.parts)
    # Reject even inward symlinks: a later retarget cannot change the approved file.
    current = root
    for component in parts.parts:
        current = current / component
        if current.is_symlink():
            raise ValidationError("Symlink staging entries are not allowed: " + relative)
    try:
        resolved = path.resolve(strict=must_exist)
        resolved.relative_to(root)
    except (OSError, ValueError) as error:
        raise ValidationError("File missing or outside staging: " + relative) from error
    if must_exist and not resolved.is_file():
        raise ValidationError("Not a regular staged file: " + relative)
    return resolved


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for data in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(data)
    return digest.hexdigest()


def reject_external_uris(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if key.lower() == "uri" and (
                    not isinstance(item, str) or not item.startswith("data:")):
                raise ValidationError("GLB contains an external URI; only embedded data is allowed")
            reject_external_uris(item)
    elif isinstance(value, list):
        for item in value:
            reject_external_uris(item)


def inspect_glb(path):
    """Check container bounds and self-containment; this is not mesh/visual QA."""
    size = path.stat().st_size
    with path.open("rb") as handle:
        header = handle.read(12)
        if len(header) != 12:
            raise ValidationError("Truncated GLB header")
        magic, version, declared = struct.unpack("<4sII", header)
        if magic != b"glTF" or version != 2 or declared != size:
            raise ValidationError("GLB magic/version/declared byte length mismatch")
        document = None
        binary_length = None
        chunk_count = 0
        while handle.tell() < size:
            raw = handle.read(8)
            if len(raw) != 8:
                raise ValidationError("Truncated GLB chunk header")
            length, kind = struct.unpack("<II", raw)
            if length % 4 or length > size - handle.tell():
                raise ValidationError("GLB chunk exceeds container or is not aligned")
            if kind == 0x4E4F534A and chunk_count == 0 and length <= MAX_JSON_BYTES:
                document = read_json_bytes(handle.read(length))
            elif kind == 0x004E4942 and document is not None and binary_length is None:
                binary_length = length
                handle.seek(length, os.SEEK_CUR)
            else:
                raise ValidationError("Unexpected, duplicate or oversized GLB metadata chunk")
            chunk_count += 1
    if not isinstance(document, dict) or document.get("asset", {}).get("version") != "2.0":
        raise ValidationError("Expected a glTF 2.0 document")
    reject_external_uris(document)
    buffers = document.get("buffers", [])
    if not isinstance(buffers, list):
        raise ValidationError("GLB buffers must be an array")
    for index, buffer in enumerate(buffers):
        length = buffer.get("byteLength")
        if type(length) is not int or length < 0:
            raise ValidationError("Invalid buffer byteLength")
        if "uri" not in buffer:
            if index != 0 or binary_length is None or not 0 <= binary_length - length <= 3:
                raise ValidationError("Embedded GLB buffer does not match BIN chunk")
    return {"container_bytes": size, "glb_version": 2,
            "mesh_definitions": len(document.get("meshes", [])),
            "skins": len(document.get("skins", [])),
            "external_resources": False}


def make_plan(staging_root, manifest_relative, selected_ids=None, run_id=None):
    root = checked_root(staging_root)
    manifest_path = confined_file(root, manifest_relative)
    if manifest_path.stat().st_size > MAX_JSON_BYTES:
        raise ValidationError("Manifest metadata is too large")
    manifest_bytes = manifest_path.read_bytes()
    manifest = read_json_bytes(manifest_bytes)
    if not isinstance(manifest, dict) or not isinstance(manifest.get("assets"), list):
        raise ValidationError("Manifest requires an assets array")
    run_id = run_id or uuid.uuid4().hex
    if not re.fullmatch(r"[a-f0-9]{32}", run_id):
        raise ValidationError("Invalid run identifier")
    selected = None if selected_ids is None else set(selected_ids)
    if selected == set():
        raise ValidationError("Selection is empty")
    assets, seen = [], set()
    for asset in manifest["assets"]:
        if not isinstance(asset, dict):
            raise ValidationError("Invalid asset entry")
        identifier = asset.get("id")
        if not isinstance(identifier, str) or not ID_RE.fullmatch(identifier) or identifier in seen:
            raise ValidationError("Invalid or duplicate asset ID")
        seen.add(identifier)
        if selected is not None and identifier not in selected:
            continue
        relative = asset.get("glb")
        if not isinstance(relative, str) or not relative.endswith(".glb"):
            raise ValidationError("Only .glb asset imports are supported")
        # Manifest asset paths are relative to the manifest's own directory.
        source_relative = (PurePosixPath(manifest_relative).parent / safe_relative(relative)).as_posix()
        source = confined_file(root, source_relative)
        expected = asset.get("glb_sha256")
        if not isinstance(expected, str) or not SHA_RE.fullmatch(expected):
            raise ValidationError("Asset requires a lowercase glb_sha256 receipt")
        if asset.get("source_sha256", expected) != expected:
            raise ValidationError("Conflicting source and GLB hashes")
        if "glb_bytes" in asset and (type(asset["glb_bytes"]) is not int or
                                     asset["glb_bytes"] != source.stat().st_size):
            raise ValidationError("Asset byte length does not match manifest")
        if sha256_file(source) != expected:
            raise ValidationError("SHA256 mismatch for " + identifier)
        container = inspect_glb(source)
        assets.append({"id": identifier, "source_relative": source_relative,
                       "sha256": expected, "bytes": source.stat().st_size,
                       "destination": CONTENT_ROOT + "/Run_" + run_id + "/" + identifier.replace("-", "_"),
                       "container_check": container})
    if selected is not None and selected - seen:
        raise ValidationError("Unknown selected asset IDs: " + ", ".join(sorted(selected - seen)))
    if not assets:
        raise ValidationError("No assets selected")
    return {"schema_version": 1, "status": "prepared_not_engine_tested",
            "engine_tested": False, "engine_version": None,
            "target_engine_version": TARGET_ENGINE_VERSION,
            "created_utc": now(), "run_id": run_id,
            "staging_root": str(root), "manifest_relative": manifest_relative,
            "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
            "content_root": CONTENT_ROOT, "assets": assets,
            "claims": {"visual_quality_accepted": False, "nanite_verified": False,
                       "gpu_or_fps_measured": False, "gameplay_verified": False}}


def validate_plan_again(plan):
    fresh = make_plan(plan["staging_root"], plan["manifest_relative"],
                      [a["id"] for a in plan["assets"]], plan["run_id"])
    if fresh["manifest_sha256"] != plan["manifest_sha256"] or fresh["assets"] != plan["assets"]:
        raise ValidationError("Manifest or import plan changed after preflight")
    return fresh


def require_empty_destination(unreal, destination):
    if not destination.startswith(CONTENT_ROOT + "/Run_"):
        raise ValidationError("Destination escaped fixed test root")
    library = unreal.EditorAssetLibrary
    if library.does_directory_exist(destination) or library.list_assets(destination, True, True):
        raise ValidationError("Destination already exists: " + destination)
    content = Path(unreal.Paths.project_content_dir()).resolve(strict=True)
    native = content / destination.removeprefix("/Game/")
    if native.exists() or native.is_symlink():
        raise ValidationError("Destination already exists on disk: " + destination)
    cursor = native.parent
    while cursor != content:
        if cursor.is_symlink():
            raise ValidationError("Destination has a symlink ancestor")
        cursor = cursor.parent


def require_confined_object_path(path, destination):
    # Unreal normally returns canonical object paths; do not assume that at the boundary.
    if (not isinstance(path, str) or not path.startswith(destination + "/")
            or "\\" in path or ":" in path or any(ord(char) < 32 for char in path)
            or any(part in ("", ".", "..") for part in path[1:].split("/"))):
        raise ValidationError("Engine returned a noncanonical object path or one outside its isolated destination: " + str(path))


def import_in_editor(plan, report, checkpoint, unreal):
    """Editor-only adapter. Never called by preflight. Does not delete on failure."""
    version = str(unreal.SystemLibrary.get_engine_version())
    report["engine_version"] = version
    if not re.match(r"^5\.8\.4(?:[-+]|$)", version):
        raise ValidationError("This adapter targets UE 5.8.4; observed " + version)
    # EditorAssetLibrary saves can otherwise contact a source-control server.
    if unreal.SourceControl.is_enabled():
        raise ValidationError("Run the isolated editor without source control before offline import")
    validate_plan_again(plan)
    # Check every destination before the first import, then again before each task.
    for asset in plan["assets"]:
        require_empty_destination(unreal, asset["destination"])
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    root = Path(plan["staging_root"])
    for asset in plan["assets"]:
        require_empty_destination(unreal, asset["destination"])
        source = confined_file(root, asset["source_relative"])
        if sha256_file(source) != asset["sha256"]:
            raise ValidationError("Source changed immediately before engine import")
        task = unreal.AssetImportTask()
        for key, value in {"filename": str(source), "destination_path": asset["destination"],
                           "automated": True, "async_": False, "replace_existing": False,
                           "replace_existing_settings": False, "save": False}.items():
            task.set_editor_property(key, value)
        # Do not set destination_name: Interchange ignores it. Isolation uses folders.
        entry = {"id": asset["id"], "source_sha256": asset["sha256"],
                 "destination": asset["destination"], "status": "import_started",
                 "objects": [], "reported_object_paths": [], "saved_object_paths": []}
        report["results"].append(entry)
        report["status"] = "engine_import_started"
        report["engine_tested"] = True  # Means an engine attempt, never visual acceptance.
        checkpoint()
        try:
            tools.import_asset_tasks([task])
            objects = list(task.get_objects())  # Waits for results, even for async-capable formats.
            paths = [str(p) for p in task.get_editor_property("imported_object_paths")]
            entry["reported_object_paths"] = paths
            loaded = {str(obj.get_path_name()): obj for obj in objects if obj is not None}
            for path, obj in loaded.items():
                entry["objects"].append({"path": path, "class": str(obj.get_class().get_name())})
            checkpoint()
            if not loaded:
                raise ValidationError("Engine returned no imported objects; consult Unreal log")
            for path in set(paths) | set(loaded):
                require_confined_object_path(path, asset["destination"])
            # Include additional assets reported by the task, such as material/texture dependencies.
            for path in paths:
                if path not in loaded:
                    obj = unreal.EditorAssetLibrary.load_asset(path)
                    if obj is None:
                        raise ValidationError("Reported imported asset could not be loaded: " + path)
                    if str(obj.get_path_name()) != path:
                        raise ValidationError("Imported path resolved to a different object: " + path)
                    loaded[path] = obj
                    entry["objects"].append({"path": path, "class": str(obj.get_class().get_name())})
            if asset["container_check"]["mesh_definitions"] and not any(
                    item["class"] in ("StaticMesh", "SkeletalMesh") for item in entry["objects"]):
                raise ValidationError("GLB contains meshes but the engine returned no mesh asset")
            if asset["container_check"]["skins"] and not any(
                    item["class"] == "SkeletalMesh" for item in entry["objects"]):
                raise ValidationError("Skinned GLB returned no SkeletalMesh; skin preservation is unverified")
            # Save only objects actually returned by this import, after validating all paths.
            for path, obj in loaded.items():
                if not unreal.EditorAssetLibrary.save_loaded_asset(obj, False):
                    raise ValidationError("Engine failed to save imported object: " + path)
                entry["saved_object_paths"].append(path)
                checkpoint()
            entry["status"] = "imported_and_saved"
            checkpoint()
        except Exception as error:
            entry["status"] = "import_failed"
            entry["error"] = {"type": type(error).__name__, "message": str(error)}
            try:
                entry["reported_object_paths"] = [str(p) for p in task.get_editor_property("imported_object_paths")]
                entry["observed_destination_assets_after_failure"] = [str(p) for p in
                    unreal.EditorAssetLibrary.list_assets(asset["destination"], True, False)]
            except Exception as inspection_error:
                entry["failure_inspection_error"] = str(inspection_error)
            checkpoint()
            raise
    report["status"] = "engine_import_completed"
    report["completed_utc"] = now()


def run(staging_root, manifest_relative, report_relative, selected_ids=None, execute=False):
    root = checked_root(staging_root)
    report_path = confined_file(root, report_relative, must_exist=False)
    if not report_path.parent.is_dir():
        raise ValidationError("Create the report directory inside staging before running")
    report = {"schema_version": 1, "status": "preflight_started", "engine_tested": False,
              "target_engine_version": TARGET_ENGINE_VERSION, "engine_version": None,
              "created_utc": now(), "results": []}
    # Exclusive creation prevents any overwrite, including an earlier failure receipt.
    with report_path.open("x", encoding="utf-8") as report_handle:
        def checkpoint():
            report_handle.seek(0)
            json.dump(report, report_handle, indent=2, allow_nan=False)
            report_handle.write("\n")
            report_handle.truncate()
            report_handle.flush()
            os.fsync(report_handle.fileno())
        checkpoint()
        try:
            plan = make_plan(root, manifest_relative, selected_ids)
            report["plan"] = plan
            report["status"] = "prepared_not_engine_tested"
            checkpoint()
            if execute:
                import unreal  # Available only inside the actual Unreal Editor.
                import_in_editor(plan, report, checkpoint, unreal)
        except Exception as error:
            report["status"] = "engine_import_failed" if report["engine_tested"] else "preflight_failed"
            report["error"] = {"type": type(error).__name__, "message": str(error)}
            checkpoint()
            raise
        checkpoint()
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staging-root", required=True)
    parser.add_argument("--manifest", required=True, help="Relative manifest.json or gallery catalog.json")
    parser.add_argument("--report", required=True, help="New relative JSON receipt; existing files are refused")
    parser.add_argument("--asset", action="append", dest="assets", help="Exact asset ID, repeatable; default all")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--execute", action="store_true", help="Really import; requires Unreal Editor 5.8.4")
    mode.add_argument("--dry-run", action="store_true", help="Preflight only (the default)")
    args = parser.parse_args(argv)
    try:
        report = run(args.staging_root, args.manifest, args.report, args.assets, args.execute)
    except Exception as error:
        print(type(error).__name__ + ": " + str(error), file=sys.stderr)
        return 1
    print(json.dumps({"status": report["status"], "assets": len(report["plan"]["assets"]),
                      "report": args.report}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
