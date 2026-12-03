"""Offline contract/failure tests. FakeReader/FakeUnreal are not Unreal evidence."""
import copy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).with_name("audit_import.py")
if not SOURCE.exists():
    SOURCE = Path(__file__).resolve().parents[2] / "tools/unreal_test/post_import/audit_import.py"
spec = importlib.util.spec_from_file_location("worldifact_audit_import", SOURCE)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)
SCOPE = audit.CONTENT_ROOT + "/Run_" + "a" * 32


def asset(name="Mesh", cls="StaticMesh"):
    package = SCOPE + "/model/" + name
    return {"path": package + "." + name, "package": package,
            "class_path": "/Script/Engine." + cls, "class_names": [cls],
            "class_hierarchy_known": True, "redirector": False}


class FakeReader:
    def __init__(self, entries=None):
        self.entries = entries if entries is not None else [asset()]
        self.dirty = set()
        self.dimension_calls = []
        self.dimensions = [8192, 4096]
        self.dependencies_map = {}
        self.dependency_states = {}
        self.stat = {"bytes": 100, "mtime_ns": 1}
        self.loaded_callback = lambda: None

    def refresh_scope(self, scope):
        self.scope = scope

    def dirty_packages(self):
        return set(self.dirty)

    def saved_assets(self, scope):
        return copy.deepcopy(self.entries)

    def package_stat(self, package):
        return copy.deepcopy(self.stat)

    def dependencies(self, package, kind):
        return self.dependencies_map.get((package, kind), [])

    def dependency_state(self, package):
        return self.dependency_states.get(package, "present_in_disk_registry")

    def texture_dimensions(self, path):
        self.dimension_calls.append(path)
        self.loaded_callback()
        return self.dimensions


class AuditPolicyTests(unittest.TestCase):
    def codes(self, report):
        return {f["code"] for f in report["findings"]}

    def test_scope_is_one_isolated_run(self):
        for value in ("/Game", SCOPE + "/child", SCOPE + "/../Else", SCOPE + "/", SCOPE.replace("Run_", "Run_X")):
            with self.subTest(value=value), self.assertRaises(audit.AuditError):
                audit.audit_snapshot(FakeReader(), value)

    def test_counts_saved_assets_and_texture_dimensions(self):
        reader = FakeReader([asset("M", "SkeletalMesh"), asset("Skin", "Texture2D"),
                             asset("Surface", "MaterialInstanceConstant"), asset("Rig", "Skeleton")])
        result = audit.audit_snapshot(reader, SCOPE)
        self.assertEqual(result["status"], "audit_completed")
        self.assertEqual(result["counts_by_category"], {"mesh": 1, "texture": 1, "material": 1, "skeleton": 1})
        texture = next(a for a in result["assets"] if a["category"] == "texture")
        self.assertEqual(texture["texture_dimensions_px"], [8192, 4096])
        self.assertFalse(result["quality_accepted"])

    def test_empty_registry_is_a_finding(self):
        self.assertIn("no_saved_assets", self.codes(audit.audit_snapshot(FakeReader([]), SCOPE)))

    def test_dirty_texture_is_never_loaded(self):
        item = asset("Skin", "Texture2D")
        reader = FakeReader([item])
        reader.dirty.add(item["package"])
        result = audit.audit_snapshot(reader, SCOPE)
        self.assertEqual(reader.dimension_calls, [])
        self.assertIsNone(result["assets"][0]["texture_dimensions_px"])
        self.assertIn("unsaved_changes_in_memory", self.codes(result))

    def test_package_missing_on_disk_is_not_a_saved_file_success(self):
        reader = FakeReader([asset("Skin", "Texture2D")])
        reader.stat = None
        result = audit.audit_snapshot(reader, SCOPE)
        self.assertIn("saved_package_file_missing_or_unreadable", self.codes(result))
        self.assertEqual(reader.dimension_calls, [])

    def test_path_escape_rejected_before_any_load(self):
        for path in ("/Game/Other/Texture.Texture", SCOPE + "/a/../T.T", SCOPE + "/a\\T.T", SCOPE + "/a/T.T:Sub"):
            reader = FakeReader([asset("Skin", "Texture2D"), {**asset(), "path": path}])
            with self.subTest(path=path), self.assertRaises(audit.AuditError):
                audit.audit_snapshot(reader, SCOPE)
            self.assertEqual(reader.dimension_calls, [])

    def test_duplicate_registry_object_refused(self):
        with self.assertRaises(audit.AuditError):
            audit.audit_snapshot(FakeReader([asset(), asset()]), SCOPE)

    def test_inconsistent_package_refused(self):
        with self.assertRaises(audit.AuditError):
            audit.audit_snapshot(FakeReader([{**asset(), "package": "/Game/Else"}]), SCOPE)

    def test_missing_hard_soft_and_native_are_separate(self):
        reader = FakeReader()
        reader.dependencies_map[(asset()["package"], "hard")] = ["/Game/Lost", "/Script/Engine"]
        reader.dependencies_map[(asset()["package"], "soft")] = ["/Game/Optional"]
        reader.dependency_states = {"/Game/Lost": "missing_from_disk_registry", "/Game/Optional": "unknown"}
        result = audit.audit_snapshot(reader, SCOPE)
        self.assertEqual(len(result["dependencies"]), 3)
        self.assertIn("dependency_missing_from_disk_registry", self.codes(result))
        self.assertIn("dependency_unknown", self.codes(result))
        native = next(d for d in result["dependencies"] if d["to_package"] == "/Script/Engine")
        self.assertEqual(native["state"], "native_script_package_not_checked")

    def test_unknown_dependency_query_not_treated_as_empty_success(self):
        reader = FakeReader()
        reader.dependencies_map[(asset()["package"], "hard")] = None
        self.assertIn("dependency_query_incomplete", self.codes(audit.audit_snapshot(reader, SCOPE)))

    def test_invalid_dependency_path_does_not_get_queried(self):
        reader = FakeReader()
        reader.dependencies_map[(asset()["package"], "hard")] = ["/Game/../Other"]
        reader.dependency_state = lambda _: self.fail("Invalid dependency reached resolver")
        self.assertIn("dependency_query_incomplete", self.codes(audit.audit_snapshot(reader, SCOPE)))

    def test_texture_becomes_dirty_during_read_dimensions_discarded(self):
        item = asset("Skin", "Texture2D")
        reader = FakeReader([item])
        reader.loaded_callback = lambda: reader.dirty.add(item["package"])
        result = audit.audit_snapshot(reader, SCOPE)
        self.assertIsNone(result["assets"][0]["texture_dimensions_px"])
        self.assertIn("package_changed_during_audit", self.codes(result))

    def test_saved_file_changes_during_read_dimensions_discarded(self):
        reader = FakeReader([asset("Skin", "Texture2D")])
        reader.loaded_callback = lambda: reader.stat.update(mtime_ns=2)
        result = audit.audit_snapshot(reader, SCOPE)
        self.assertIsNone(result["assets"][0]["texture_dimensions_px"])

    def test_unsupported_texture_and_invalid_dimensions_are_explicit(self):
        for dimensions, expected in ((None, "unsupported_texture_type"), ([0, 4], "read_failed"), ([True, 4], "read_failed")):
            reader = FakeReader([asset("Texture", "TextureCube")])
            reader.dimensions = dimensions
            result = audit.audit_snapshot(reader, SCOPE)
            self.assertEqual(result["assets"][0]["dimensions_status"], expected)

    def test_load_exception_is_recorded(self):
        reader = FakeReader([asset("Texture", "Texture2D")])
        def broken(_):
            raise RuntimeError("Not loaded")
        reader.texture_dimensions = broken
        self.assertIn("texture_read_failed", self.codes(audit.audit_snapshot(reader, SCOPE)))

    def test_redirector_is_not_loaded_or_followed(self):
        reader = FakeReader([{**asset("Texture", "Texture2D"), "redirector": True}])
        result = audit.audit_snapshot(reader, SCOPE)
        self.assertEqual(reader.dimension_calls, [])
        self.assertIn("redirector_not_followed", self.codes(result))

    def test_expected_saved_paths_are_compared_with_observed(self):
        expected = {"sha256": "a" * 64, "saved_object_paths": [asset("Absent")["path"]]}
        result = audit.audit_snapshot(FakeReader(), SCOPE, expected)
        self.assertEqual(result["import_receipt_comparison"]["missing_expected_paths"], expected["saved_object_paths"])
        self.assertIn("receipt_saved_paths_missing", self.codes(result))

    def test_metadata_limit_is_explicit(self):
        with patch.object(audit, "MAX_ASSETS", 0), self.assertRaises(audit.AuditError):
            audit.audit_snapshot(FakeReader(), SCOPE)
        reader = FakeReader()
        reader.dependencies_map[(asset()["package"], "hard")] = ["/Game/X"]
        with patch.object(audit, "MAX_DEPENDENCIES", 0):
            self.assertIn("dependency_query_incomplete", self.codes(audit.audit_snapshot(reader, SCOPE)))

    def test_no_external_dirty_paths_are_published(self):
        reader = FakeReader([asset("Texture", "Texture2D")])
        reader.loaded_callback = lambda: reader.dirty.add("/Game/Private/Secret")
        result = audit.audit_snapshot(reader, SCOPE)
        self.assertEqual(result["new_dirty_packages_outside_scope_count"], 1)
        self.assertNotIn("Private", json.dumps(result))


class ArtifactTests(unittest.TestCase):
    def test_default_preparation_does_not_import_unreal(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(sys.modules, {"unreal": None}):
            report = audit.run(SCOPE, Path(folder) / "audit.json")
        self.assertEqual(report["status"], "prepared_not_engine_tested")
        self.assertFalse(report["engine_execution_observed"])

    def test_existing_report_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "audit.json"
            target.write_text("original")
            with self.assertRaises(audit.AuditError):
                audit.run(SCOPE, target)
            self.assertEqual(target.read_text(), "original")

    def test_symlink_report_or_parent_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "real").mkdir()
            (root / "link").symlink_to(root / "real", target_is_directory=True)
            with self.assertRaises(audit.AuditError):
                audit.run(SCOPE, root / "link/audit.json")
            self.assertFalse((root / "real/audit.json").exists())

    def test_report_inside_content_refused_without_error_receipt_write(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "audit.json"
            fake = SimpleNamespace(content=Path(folder), version="5.8.4")
            u = SimpleNamespace(Paths=SimpleNamespace(project_content_dir=lambda: folder))
            with patch.dict(sys.modules, {"unreal": u}), patch.object(audit, "UnrealReader", return_value=fake):
                with self.assertRaises(audit.AuditError):
                    audit.run(SCOPE, target, execute=True)
            self.assertFalse(target.exists())

    def test_missing_engine_failure_does_not_claim_execution(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(sys.modules, {"unreal": None}):
            target = Path(folder) / "audit.json"
            with self.assertRaises(ModuleNotFoundError):
                audit.run(SCOPE, target, execute=True)
            report = json.loads(target.read_text())
            self.assertEqual(report["status"], "audit_not_started")
            self.assertFalse(report["engine_execution_observed"])

    def test_content_output_refused_even_without_engine(self):
        with tempfile.TemporaryDirectory() as folder:
            content = Path(folder) / "Content"
            content.mkdir()
            target = content / "audit.json"
            with self.assertRaises(audit.AuditError):
                audit.run(SCOPE, target)
            self.assertFalse(target.exists())

    def test_import_receipt_requires_actual_execution_and_matching_run(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "import.json"
            doc = {"status": "engine_import_completed", "engine_tested": True,
                   "plan": {"run_id": "a" * 32}, "results": [{"saved_object_paths": [asset()["path"]]}]}
            path.write_text(json.dumps(doc))
            expected = audit.load_expected(path, SCOPE)
            self.assertEqual(expected["saved_object_paths"], [asset()["path"]])
            for change in ({"engine_tested": False}, {"plan": {"run_id": "b" * 32}},
                           {"results": [{"saved_object_paths": ["/Game/Else.X"]}]}):
                path.write_text(json.dumps({**doc, **change}))
                with self.assertRaises(audit.AuditError):
                    audit.load_expected(path, SCOPE)

    def test_duplicate_receipt_json_keys_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "import.json"
            path.write_text('{"engine_tested":true,"engine_tested":false}')
            with self.assertRaises(audit.AuditError):
                audit.load_expected(path, SCOPE)


class UnrealAdapterContractTests(unittest.TestCase):
    """Spies verify read API arguments only, without an installed engine."""
    def fake_unreal(self, folder, version="5.8.4-123", pie=False, loading=False):
        registry = SimpleNamespace(is_loading_assets=lambda: loading)
        u = SimpleNamespace(SystemLibrary=SimpleNamespace(get_engine_version=lambda: version),
                            LevelEditorSubsystem=object,
                            get_editor_subsystem=lambda _: SimpleNamespace(is_in_play_in_editor=lambda: pie),
                            AssetRegistryHelpers=SimpleNamespace(get_asset_registry=lambda: registry),
                            Paths=SimpleNamespace(project_content_dir=lambda: folder))
        return u, registry

    def test_wrong_version_pie_or_discovery_are_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            for options in ({"version": "5.9.0"}, {"pie": True}, {"loading": True}):
                u, _ = self.fake_unreal(folder, **options)
                with self.subTest(options=options), self.assertRaises(audit.AuditError):
                    audit.UnrealReader(u)

    def test_registry_queries_require_disk_data_and_respect_scan_filters(self):
        with tempfile.TemporaryDirectory() as folder:
            u, registry = self.fake_unreal(folder)
            calls = []
            registry.scan_paths_synchronous = lambda *a, **k: calls.append((a, k))
            registry.get_assets_by_path = lambda *a, **k: calls.append((a, k)) or []
            registry.get_assets_by_package_name = lambda *a, **k: calls.append((a, k)) or []
            reader = audit.UnrealReader(u)
            reader.refresh_scope(SCOPE)
            self.assertEqual(reader.saved_assets(SCOPE), [])
            self.assertEqual(reader.dependency_state("/Game/X"), "missing_from_disk_registry")
            self.assertFalse(calls[0][1]["ignore_deny_list_scan_filters"])
            self.assertTrue(calls[1][1]["include_only_on_disk_assets"])
            self.assertTrue(calls[2][1]["include_only_on_disk_assets"])

    def test_hard_soft_and_game_editor_options_are_explicit(self):
        with tempfile.TemporaryDirectory() as folder:
            u, registry = self.fake_unreal(folder)
            collected = []
            class Options:
                def set_editor_property(self, key, value):
                    setattr(self, key, value)
            u.AssetRegistryDependencyOptions = Options
            registry.get_dependencies = lambda package, options: collected.append(vars(options)) or []
            reader = audit.UnrealReader(u)
            reader.dependencies("/Game/X", "hard")
            reader.dependencies("/Game/X", "soft")
            self.assertEqual([x["include_hard_package_references"] for x in collected], [True, False])
            self.assertEqual([x["include_soft_package_references"] for x in collected], [False, True])
            self.assertTrue(all(x["include_game_package_references"] and x["include_editor_only_package_references"] for x in collected))
            self.assertTrue(all(not x["include_hard_management_references"] for x in collected))

    def test_native_stat_refuses_symlink_packages(self):
        with tempfile.TemporaryDirectory() as folder:
            u, _ = self.fake_unreal(folder)
            reader = audit.UnrealReader(u)
            package = asset()["package"]
            native = Path(folder) / (package[len("/Game/"):] + ".uasset")
            native.parent.mkdir(parents=True)
            native.symlink_to(Path(folder) / "outside.uasset")
            with self.assertRaises(audit.AuditError):
                reader.package_stat(package)

    def test_native_stat_tracks_optional_sidecar_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            u, _ = self.fake_unreal(folder)
            reader = audit.UnrealReader(u)
            package = asset()["package"]
            native = Path(folder) / (package[len("/Game/"):] + ".uasset")
            native.parent.mkdir(parents=True)
            native.write_bytes(b"asset")
            first = reader.package_stat(package)
            native.with_suffix(".ubulk").write_bytes(b"bulk")
            second = reader.package_stat(package)
            self.assertNotEqual(first, second)
            self.assertEqual(second["sidecars"][".ubulk"]["bytes"], 4)


if __name__ == "__main__":
    unittest.main()
