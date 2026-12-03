"""Read-only saved-asset audit for an isolated WORLDIFACT Unreal import.

Default: prepare a plan without importing unreal. The adapter has not been run
in Unreal; offline contract tests are not engine compatibility evidence.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys

CONTENT_ROOT = "/Game/WORLDIFACT/Test20261202"
TARGET_VERSION = "5.8.4"
MAX_ASSETS = 10000
MAX_DEPENDENCIES = 100000
MAX_RECEIPT_BYTES = 16 * 1024 * 1024
SCOPE_RE = re.compile(re.escape(CONTENT_ROOT) + r"/Run_[a-f0-9]{32}\Z")
PACKAGE_RE = re.compile(r"/(?:[A-Za-z0-9_]+/)*[A-Za-z0-9_]+\Z")
ASSET_RE = re.compile(r"[A-Za-z0-9_]+\Z")
CATEGORIES = {
    "mesh": {"StaticMesh", "SkeletalMesh"},
    "material": {"MaterialInterface", "Material", "MaterialInstance", "MaterialInstanceConstant"},
    "texture": {"Texture", "Texture2D", "TextureCube", "Texture2DArray", "VolumeTexture"},
    "skeleton": {"Skeleton"},
}


class AuditError(ValueError):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


def validate_scope(scope):
    if not isinstance(scope, str) or not SCOPE_RE.fullmatch(scope):
        raise AuditError("Scope must be one exact isolated Run_<32 lowercase hex> folder")
    return scope


def package_name(value):
    if not isinstance(value, str) or not PACKAGE_RE.fullmatch(value):
        raise AuditError("Noncanonical package path: " + str(value))
    return value


def object_path(value, scope):
    if not isinstance(value, str) or value.count(".") != 1:
        raise AuditError("Expected a canonical top-level object path")
    package, name = value.split(".")
    package_name(package)
    if not package.startswith(scope + "/") or not ASSET_RE.fullmatch(name):
        raise AuditError("Object escaped the selected import run")
    return value


def no_symlinks(path, must_exist=True):
    path = Path(path).absolute()
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise AuditError("Symlink paths are not accepted")
    return path.resolve(strict=must_exist)


def load_expected(receipt_path, scope):
    """Use actual saved paths in an import receipt; never treat planned paths as saved."""
    if receipt_path is None:
        return None
    path = no_symlinks(receipt_path)
    with path.open("rb") as handle:
        raw = handle.read(MAX_RECEIPT_BYTES + 1)
    if len(raw) > MAX_RECEIPT_BYTES:
        raise AuditError("Import receipt exceeds the metadata size bound")

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise AuditError("Duplicate receipt key: " + key)
            result[key] = value
        return result

    def bad_constant(value):
        raise AuditError("Nonfinite receipt constant: " + value)

    doc = json.loads(raw, object_pairs_hook=unique, parse_constant=bad_constant)
    if (not isinstance(doc, dict) or doc.get("engine_tested") is not True
            or doc.get("status") not in ("engine_import_completed", "engine_import_failed")
            or not isinstance(doc.get("results"), list)):
        raise AuditError("Expected a completed or failed actual engine import receipt")
    run_id = doc.get("plan", {}).get("run_id")
    if scope != CONTENT_ROOT + "/Run_" + str(run_id):
        raise AuditError("Receipt run does not match audit scope")
    expected = []
    for entry in doc["results"]:
        if not isinstance(entry, dict) or not isinstance(entry.get("saved_object_paths"), list):
            raise AuditError("Import result lacks saved_object_paths")
        expected.extend(object_path(value, scope) for value in entry["saved_object_paths"])
    if len(expected) != len(set(expected)) or len(expected) > MAX_ASSETS:
        raise AuditError("Duplicate or excessive saved paths in receipt")
    return {"sha256": hashlib.sha256(raw).hexdigest(), "status": doc["status"],
            "saved_object_paths": sorted(expected)}


def classify(class_names):
    for category, names in CATEGORIES.items():
        if names.intersection(class_names):
            return category
    return "other"


class UnrealReader:
    """Only registry reads, package stats, dirty-state reads and texture loads.

    Never calls save, checkout, import, edit, delete, rename, fixup or unload.
    Loading a texture can cause normal Unreal post-load/DDC activity; this is
    not a sandbox against plugins with their own side effects.
    """

    def __init__(self, unreal):
        self.u = unreal
        self.version = str(unreal.SystemLibrary.get_engine_version())
        if not re.match(r"^5\.8\.4(?:[-+]|$)", self.version):
            raise AuditError("Expected Unreal 5.8.4; observed " + self.version)
        subsystem = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
        if subsystem is None or subsystem.is_in_play_in_editor():
            raise AuditError("Audit requires the editor outside Play In Editor")
        self.registry = unreal.AssetRegistryHelpers.get_asset_registry()
        if self.registry.is_loading_assets():
            raise AuditError("Initial asset discovery is still running; retry after it completes")
        self.content = no_symlinks(unreal.Paths.project_content_dir())
        self.data = {}

    def refresh_scope(self, scope):
        # Refresh only this run, preserving deny-list filters. No project save.
        self.registry.scan_paths_synchronous([scope], force_rescan=True,
                                             ignore_deny_list_scan_filters=False)

    def dirty_packages(self):
        packages = self.u.EditorLoadingAndSavingUtils.get_dirty_content_packages()
        if packages is None:
            raise AuditError("Dirty-package state is unavailable")
        return {str(p.get_path_name()) for p in packages}

    def saved_assets(self, scope):
        data = self.registry.get_assets_by_path(scope, recursive=True,
                                               include_only_on_disk_assets=True)
        if data is None:
            raise AuditError("On-disk registry query returned unknown, not an empty result")
        if len(data) > MAX_ASSETS:
            raise AuditError("Asset count exceeds audit metadata bound")
        result = []
        for item in data:
            if not item.is_valid():
                raise AuditError("Registry returned invalid AssetData")
            package = str(item.package_name)
            name = str(item.asset_name)
            path = object_path(package + "." + name, scope)
            class_name = str(item.asset_class_path.asset_name)
            class_package = str(item.asset_class_path.package_name)
            ancestors = self.registry.get_ancestor_class_names(item.asset_class_path)
            classes = [class_name]
            if ancestors is not None:
                classes.extend(str(ancestor.asset_name) for ancestor in ancestors)
            self.data[path] = item
            result.append({"path": path, "package": package,
                           "class_path": class_package + "." + class_name,
                           "class_names": sorted(set(classes)),
                           "class_hierarchy_known": ancestors is not None,
                           "redirector": bool(item.is_redirector())})
        return result

    def package_stat(self, package):
        package_name(package)
        if not package.startswith(CONTENT_ROOT + "/Run_"):
            raise AuditError("Filesystem stat escaped the fixed audit root")
        native = self.content / (package[len("/Game/"):] + ".uasset")
        path = no_symlinks(native, must_exist=False)
        path.relative_to(self.content)
        if not path.is_file():
            return None
        stat = path.stat()
        if stat.st_size <= 0:
            return None
        sidecars = {}
        for suffix in (".uexp", ".ubulk", ".uptnl"):
            sidecar = no_symlinks(native.with_suffix(suffix), must_exist=False)
            if sidecar.exists():
                if not sidecar.is_file():
                    raise AuditError("Package sidecar is not a regular file")
                side_stat = sidecar.stat()
                sidecars[suffix] = {"bytes": side_stat.st_size, "mtime_ns": side_stat.st_mtime_ns}
        return {"bytes": stat.st_size, "mtime_ns": stat.st_mtime_ns, "sidecars": sidecars}

    def dependencies(self, package, kind):
        # Explicitly include both game and editor-only references in 5.8.
        options = self.u.AssetRegistryDependencyOptions()
        for key, value in {
            "include_hard_package_references": kind == "hard",
            "include_soft_package_references": kind == "soft",
            "include_game_package_references": True,
            "include_editor_only_package_references": True,
            "include_searchable_names": False,
            "include_hard_management_references": False,
            "include_soft_management_references": False,
        }.items():
            # Mutates only a temporary query struct, never an asset.
            options.set_editor_property(key, value)
        result = self.registry.get_dependencies(package, options)
        return None if result is None else [str(value) for value in result]

    def dependency_state(self, package):
        data = self.registry.get_assets_by_package_name(
            package, include_only_on_disk_assets=True, skip_ar_filtered_assets=False)
        if data is None:
            return "unknown"
        return "present_in_disk_registry" if any(item.is_valid() for item in data) else "missing_from_disk_registry"

    def texture_dimensions(self, path):
        obj = self.data[path].get_asset()
        if obj is None or str(obj.get_path_name()) != path:
            raise AuditError("Texture failed to load or resolved to a different object")
        if not isinstance(obj, self.u.Texture2D):
            return None
        return [obj.blueprint_get_size_x(), obj.blueprint_get_size_y()]


def audit_snapshot(reader, scope, expected=None):
    """Policy core. Tests use FakeReader; that is not an engine audit."""
    validate_scope(scope)
    reader.refresh_scope(scope)
    dirty_before = reader.dirty_packages()
    entries = reader.saved_assets(scope)
    findings, assets, dependencies = [], [], []
    seen, package_stats, dependency_cache = set(), {}, {}

    def finding(code, **details):
        findings.append({"code": code, **details})

    # Validate all returned paths before any object is loaded.
    for entry in entries:
        path = object_path(entry["path"], scope)
        if entry["package"] != path.split(".")[0] or path in seen:
            raise AuditError("Inconsistent or duplicate on-disk registry entry")
        seen.add(path)
    if len(entries) > MAX_ASSETS:
        raise AuditError("Asset count exceeds audit metadata bound")
    if not entries:
        finding("no_saved_assets")
    for entry in sorted(entries, key=lambda value: value["path"]):
        path, package = entry["path"], entry["package"]
        item = {key: value for key, value in entry.items() if key != "class_names"}
        item["category"] = classify(entry["class_names"])
        item["disk_registry_observed"] = True
        item["dirty_in_memory"] = package in dirty_before
        item["texture_dimensions_px"] = None
        item["dimensions_status"] = "not_a_texture"
        try:
            stat = reader.package_stat(package)
        except Exception as error:
            stat = None
            finding("package_stat_failed", path=path, error=type(error).__name__)
        item["saved_package_file"] = stat
        package_stats[package] = stat
        if stat is None:
            finding("saved_package_file_missing_or_unreadable", path=path)
        if item["redirector"]:
            finding("redirector_not_followed", path=path)
        if not item["class_hierarchy_known"]:
            finding("class_hierarchy_unknown", path=path)
        if item["dirty_in_memory"]:
            finding("unsaved_changes_in_memory", path=path)
        if item["category"] == "texture":
            item["dimensions_status"] = "not_read"
            if package in dirty_before or stat is None or item["redirector"]:
                item["dimensions_status"] = "skipped_dirty_missing_or_redirector"
            else:
                try:
                    # Check again immediately before loading: no dimensions from a dirty asset.
                    if package in reader.dirty_packages():
                        raise AuditError("Package became dirty before texture read")
                    dims = reader.texture_dimensions(path)
                    if dims is None:
                        item["dimensions_status"] = "unsupported_texture_type"
                        finding("texture_dimensions_unavailable", path=path)
                    elif (len(dims) != 2 or any(type(v) is not int or v <= 0 for v in dims)):
                        raise AuditError("Invalid Texture2D dimensions")
                    else:
                        item["texture_dimensions_px"] = dims
                        item["dimensions_status"] = "observed_texture2d_api"
                except Exception as error:
                    item["dimensions_status"] = "read_failed"
                    finding("texture_read_failed", path=path, error=type(error).__name__)
        assets.append(item)

    for package in sorted(package_stats):
        for kind in ("hard", "soft"):
            try:
                values = reader.dependencies(package, kind)
                if values is None:
                    raise AuditError("Dependency query returned unknown")
                if len(dependencies) + len(values) > MAX_DEPENDENCIES:
                    raise AuditError("Dependency metadata bound exceeded")
                for dependency in sorted(set(values)):
                    package_name(dependency)
                    if dependency.startswith("/Script/"):
                        state = "native_script_package_not_checked"
                    else:
                        if dependency not in dependency_cache:
                            dependency_cache[dependency] = reader.dependency_state(dependency)
                        state = dependency_cache[dependency]
                    if state not in {"native_script_package_not_checked", "present_in_disk_registry",
                                     "missing_from_disk_registry", "unknown"}:
                        raise AuditError("Unknown dependency resolver state")
                    dependencies.append({"from_package": package, "kind": kind,
                                         "to_package": dependency, "state": state})
                    if state in ("missing_from_disk_registry", "unknown"):
                        finding("dependency_" + state, package=package, kind=kind, dependency=dependency)
            except Exception as error:
                finding("dependency_query_incomplete", package=package, kind=kind,
                        error=type(error).__name__)

    dirty_after = reader.dirty_packages()
    if dirty_after - dirty_before:
        finding("new_dirty_packages_observed", count=len(dirty_after - dirty_before))
    changed = set()
    for package, before in package_stats.items():
        try:
            if reader.package_stat(package) != before:
                changed.add(package)
        except Exception:
            changed.add(package)
    for item in assets:
        package = item["package"]
        if package in dirty_after - dirty_before or package in changed:
            item["texture_dimensions_px"] = None
            item["dimensions_status"] = "invalidated_by_package_change"
            finding("package_changed_during_audit", path=item["path"])
    comparison = None
    if expected is not None:
        wanted = set(expected["saved_object_paths"])
        comparison = {"receipt_sha256": expected["sha256"],
                      "missing_expected_paths": sorted(wanted - seen),
                      "additional_saved_paths": sorted(seen - wanted)}
        if wanted - seen:
            finding("receipt_saved_paths_missing", paths=sorted(wanted - seen))
    return {"status": "audit_completed_with_findings" if findings else "audit_completed",
            "scope": scope, "assets": assets, "counts_by_category": dict(Counter(a["category"] for a in assets)),
            "dependencies": dependencies, "findings": findings, "import_receipt_comparison": comparison,
            "dirty_packages_before": sorted(p for p in dirty_before if p.startswith(scope + "/")),
            "new_dirty_packages_after_in_scope": sorted(p for p in dirty_after - dirty_before if p.startswith(scope + "/")),
            "new_dirty_packages_outside_scope_count": sum(not p.startswith(scope + "/") for p in dirty_after - dirty_before),
            "quality_accepted": False, "unreal_render_verified": False}


def run(scope, report_path, receipt_path=None, execute=False):
    validate_scope(scope)
    path = no_symlinks(report_path, must_exist=False)
    if path.suffix != ".json" or not path.parent.is_dir() or path.exists():
        raise AuditError("Report must be a NEW .json file in an existing non-symlink directory")
    if any(part.lower() == "content" for part in path.parts):
        raise AuditError("Use an external report directory, not a Content folder")
    expected = load_expected(receipt_path, scope)
    report = {"schema_version": 1, "adapter_status": "prepared_not_engine_tested",
              "status": "prepared_not_engine_tested", "engine_execution_observed": False,
              "target_engine_version": TARGET_VERSION, "created_utc": now(),
              "scope": scope, "expected_import": expected, "project_mutations_requested": False,
              "limitations": ["Direct package references only; registry absence is not proof of deleted bytes.",
                              "Texture2D API dimensions are not original-source or resident-mip certification.",
                              "No render, topology, rig, texture fidelity or gameplay acceptance."]}
    error = None
    report_write_allowed = True
    try:
        if execute:
            import unreal  # Actual editor only; default preparation never imports it.
            # A report is an external artifact, never a new file under Content.
            content = no_symlinks(unreal.Paths.project_content_dir())
            if path.is_relative_to(content):
                report_write_allowed = False
                raise AuditError("Report output must be outside project Content")
            reader = UnrealReader(unreal)
            report["engine_version"] = reader.version
            report["engine_execution_observed"] = True
            report.update(audit_snapshot(reader, scope, expected))
            report["adapter_status"] = "engine_audit_executed_not_visual_acceptance"
    except Exception as exc:
        error = exc
        report["status"] = "audit_failed" if report["engine_execution_observed"] else "audit_not_started"
        report["error"] = {"type": type(exc).__name__, "message": str(exc)}
    report["completed_utc"] = now()
    if not report_write_allowed:
        raise error
    # Exclusive creation: never overwrite an old receipt or any project file.
    with path.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, allow_nan=False)
        handle.write("\n")
    if error is not None:
        raise error
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--import-receipt")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--execute", action="store_true", help="Read the actual editor; never saves assets")
    mode.add_argument("--dry-run", action="store_true", help="Prepare only, the default")
    args = parser.parse_args(argv)
    try:
        report = run(args.scope, args.report, args.import_receipt, args.execute)
    except Exception as error:
        print(type(error).__name__ + ": " + str(error), file=sys.stderr)
        return 1
    print(json.dumps({"status": report["status"], "engine_execution_observed": report["engine_execution_observed"]}))
    return 2 if report.get("findings") else 0


if __name__ == "__main__":
    raise SystemExit(main())
