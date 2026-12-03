"""Pure Python policy/adapter tests. These are NOT Unreal integration tests."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("worldifact_importer", Path(__file__).parents[2] / "tools/unreal_test/importer/import_assets.py")
importer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(importer)


def minimal_glb(extra=None):
    document = {"asset": {"version": "2.0"}, "buffers": [{"byteLength": 4}]}
    document.update(extra or {})
    data = json.dumps(document).encode()
    data += b" " * (-len(data) % 4)
    return (struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(data) + 8 + 4)
            + struct.pack("<II", len(data), 0x4E4F534A) + data
            + struct.pack("<II", 4, 0x004E4942) + b"\x00" * 4)


class StagingFixture(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        (self.root / "models").mkdir()
        self.glb = self.root / "models" / "asset.glb"
        self.glb.write_bytes(minimal_glb())
        self.manifest = {"assets": [{"id": "test-asset", "glb": "models/asset.glb",
                                    "glb_sha256": importer.sha256_file(self.glb)}]}
        self.write_manifest()

    def tearDown(self):
        self.temporary.cleanup()

    def write_manifest(self):
        (self.root / "manifest.json").write_text(json.dumps(self.manifest))

    def plan(self):
        return importer.make_plan(self.root, "manifest.json", run_id="a" * 32)

    def set_glb(self, data):
        self.glb.write_bytes(data)
        self.manifest["assets"][0]["glb_sha256"] = importer.sha256_file(self.glb)
        self.write_manifest()


class ImportPolicyTests(StagingFixture):
    def test_valid_plan_has_exact_hash_and_fixed_destination(self):
        plan = self.plan()
        self.assertEqual(plan["status"], "prepared_not_engine_tested")
        self.assertFalse(plan["engine_tested"])
        self.assertEqual(plan["assets"][0]["sha256"], hashlib.sha256(self.glb.read_bytes()).hexdigest())
        self.assertEqual(plan["assets"][0]["destination"], importer.CONTENT_ROOT + "/Run_" + "a" * 32 + "/test_asset")

    def test_manifest_paths_are_relative_to_manifest_directory(self):
        self.manifest["assets"][0]["glb"] = "asset.glb"
        (self.root / "models" / "nested.json").write_text(json.dumps(self.manifest))
        plan = importer.make_plan(self.root, "models/nested.json")
        self.assertEqual(plan["assets"][0]["source_relative"], "models/asset.glb")

    def test_path_escape_absolute_url_and_windows_paths_rejected(self):
        for value in ("../asset.glb", "/etc/a.glb", "https://example.com/a.glb", "C:/a.glb",
                      "models/../a.glb", "models//asset.glb", "models\\asset.glb", "models/.hidden.glb"):
            with self.subTest(value=value):
                self.manifest["assets"][0]["glb"] = value
                self.write_manifest()
                with self.assertRaises(importer.ValidationError): self.plan()

    def test_outward_and_inward_symlinks_rejected(self):
        for target in (self.glb, Path("/etc/hosts")):
            link = self.root / "link.glb"
            link.symlink_to(target)
            self.manifest["assets"][0]["glb"] = "link.glb"
            self.write_manifest()
            with self.assertRaisesRegex(importer.ValidationError, "Symlink"): self.plan()
            link.unlink()

    def test_symlink_directory_rejected(self):
        (self.root / "alias").symlink_to(self.root / "models", target_is_directory=True)
        self.manifest["assets"][0]["glb"] = "alias/asset.glb"
        self.write_manifest()
        with self.assertRaisesRegex(importer.ValidationError, "Symlink"): self.plan()

    def test_same_size_corruption_rejected(self):
        data = bytearray(self.glb.read_bytes()); data[-1] = 1; self.glb.write_bytes(data)
        with self.assertRaisesRegex(importer.ValidationError, "SHA256 mismatch"): self.plan()

    def test_conflicting_hash_and_wrong_size_rejected(self):
        self.manifest["assets"][0]["source_sha256"] = "0" * 64
        self.write_manifest()
        with self.assertRaisesRegex(importer.ValidationError, "Conflicting"): self.plan()
        self.manifest["assets"][0].pop("source_sha256")
        self.manifest["assets"][0]["glb_bytes"] = self.glb.stat().st_size + 1
        self.write_manifest()
        with self.assertRaisesRegex(importer.ValidationError, "byte length"): self.plan()

    def test_duplicate_or_unsafe_id_rejected(self):
        self.manifest["assets"].append(copy.deepcopy(self.manifest["assets"][0])); self.write_manifest()
        with self.assertRaisesRegex(importer.ValidationError, "duplicate"): self.plan()
        self.manifest["assets"].pop()
        for value in ("../Game", "test_asset", "TEST", "x/y", ""):
            self.manifest["assets"][0]["id"] = value; self.write_manifest()
            with self.assertRaises(importer.ValidationError): self.plan()

    def test_selection_rejects_unknown_asset(self):
        with self.assertRaisesRegex(importer.ValidationError, "Unknown"):
            importer.make_plan(self.root, "manifest.json", ["missing"])

    def test_external_image_buffer_and_extension_uris_rejected(self):
        for extra in ({"images": [{"uri": "https://example.com/map.png"}]},
                      {"buffers": [{"uri": "../secret.bin", "byteLength": 4}]},
                      {"extensions": {"custom": {"uri": "file:///etc/hosts"}}}):
            self.set_glb(minimal_glb(extra))
            with self.assertRaisesRegex(importer.ValidationError, "external URI"): self.plan()

    def test_embedded_data_image_allowed(self):
        self.set_glb(minimal_glb({"images": [{"uri": "data:image/png;base64,AAAA"}]}))
        self.assertFalse(self.plan()["assets"][0]["container_check"]["external_resources"])

    def test_truncation_wrong_magic_wrong_chunk_bound_rejected(self):
        for data in (minimal_glb()[:-1], b"bad!" + minimal_glb()[4:],
                     minimal_glb()[:12] + struct.pack("<I", 0xFFFFFFFC) + minimal_glb()[16:]):
            self.set_glb(data)
            with self.assertRaises(importer.ValidationError): self.plan()

    def test_buffer_bin_length_mismatch_rejected(self):
        self.set_glb(minimal_glb({"buffers": [{"byteLength": 12}]}))
        with self.assertRaisesRegex(importer.ValidationError, "BIN"): self.plan()

    def test_duplicate_json_keys_rejected(self):
        (self.root / "manifest.json").write_text('{"assets":[],"assets":[]}')
        with self.assertRaisesRegex(importer.ValidationError, "Duplicate JSON"): self.plan()

    def test_plan_cannot_be_retargeted_or_inputs_changed(self):
        plan = self.plan()
        plan["assets"][0]["destination"] = "/Game/Production"
        with self.assertRaisesRegex(importer.ValidationError, "plan changed"): importer.validate_plan_again(plan)
        plan = self.plan()
        self.manifest["changed"] = True; self.write_manifest()
        with self.assertRaisesRegex(importer.ValidationError, "changed"): importer.validate_plan_again(plan)

    def test_dry_run_never_loads_unreal_and_report_is_exclusive(self):
        import builtins
        original = builtins.__import__
        def guarded(name, *args, **kwargs):
            if name == "unreal": raise AssertionError("dry-run imported Unreal")
            return original(name, *args, **kwargs)
        with patch("builtins.__import__", guarded):
            result = importer.run(self.root, "manifest.json", "receipt.json")
        self.assertEqual(result["status"], "prepared_not_engine_tested")
        self.assertEqual(result["results"], [])
        old = (self.root / "receipt.json").read_bytes()
        with self.assertRaises(FileExistsError): importer.run(self.root, "manifest.json", "receipt.json")
        self.assertEqual(old, (self.root / "receipt.json").read_bytes())

    def test_failure_writes_truthful_preflight_receipt(self):
        self.glb.write_bytes(b"corrupt")
        with self.assertRaises(importer.ValidationError):
            importer.run(self.root, "manifest.json", "failure.json", execute=True)
        receipt = json.loads((self.root / "failure.json").read_text())
        self.assertEqual(receipt["status"], "preflight_failed")
        self.assertFalse(receipt["engine_tested"])
        self.assertIsNone(receipt["engine_version"])


class FakeObject:
    def __init__(self, path): self.path = path
    def get_path_name(self): return self.path
    def get_class(self): return SimpleNamespace(get_name=lambda: "StaticMesh")


class FakeEditor:
    """Explicit test double for policy, never evidence of engine compatibility."""
    def __init__(self, content, objects=True):
        self.calls, self.saved, self.tasks = [], [], []
        self.existing = False; self.escape = False; self.save_ok = True; self.objects = objects
        self.path_suffix = "/Mesh.Mesh"
        self.version = "5.8.4-123+++UE5+Release-5.8"
        self.SystemLibrary = SimpleNamespace(get_engine_version=lambda: self.version)
        self.SourceControl = SimpleNamespace(is_enabled=lambda: False)
        self.Paths = SimpleNamespace(project_content_dir=lambda: str(content))
        self.EditorAssetLibrary = SimpleNamespace(
            does_directory_exist=lambda _: self.existing, list_assets=lambda *args: [],
            save_loaded_asset=self.save, load_asset=lambda path: FakeObject(path))
        self.AssetToolsHelpers = SimpleNamespace(get_asset_tools=lambda: self)
        self.AssetImportTask = self.new_task

    def new_task(self):
        values = {"imported_object_paths": []}
        task = SimpleNamespace(values=values, set_editor_property=lambda k, v: values.__setitem__(k, v),
                               get_editor_property=lambda k: values[k], get_objects=lambda: task.objects,
                               objects=[])
        self.tasks.append(task)
        return task

    def import_asset_tasks(self, tasks):
        self.calls.extend(tasks)
        for task in tasks:
            path = "/Game/Production/A.A" if self.escape else task.values["destination_path"] + self.path_suffix
            task.objects = [FakeObject(path)] if self.objects else []
            task.values["imported_object_paths"] = [path] if self.objects else []

    def save(self, obj, dirty):
        if self.save_ok: self.saved.append(obj.path)
        return self.save_ok


class EditorPolicyTests(StagingFixture):
    # Engine tests below are fake policy tests only.
    def execute_fake(self, fake, plan=None):
        report = {"results": [], "engine_tested": False}
        importer.import_in_editor(plan or self.plan(), report, lambda: None, fake)
        return report

    def fake(self): return FakeEditor(self.root)

    def test_wrong_version_blocks_before_import(self):
        fake = self.fake(); fake.version = "5.8.3"
        with self.assertRaisesRegex(importer.ValidationError, "targets UE"): self.execute_fake(fake)
        self.assertEqual(fake.calls, [])

    def test_existing_destination_blocks_before_import(self):
        fake = self.fake(); fake.existing = True
        with self.assertRaisesRegex(importer.ValidationError, "already exists"): self.execute_fake(fake)
        self.assertEqual(fake.calls, [])

    def test_source_control_enabled_blocks_before_import(self):
        fake = self.fake(); fake.SourceControl.is_enabled = lambda: True
        with self.assertRaisesRegex(importer.ValidationError, "without source control"): self.execute_fake(fake)
        self.assertEqual(fake.calls, [])

    def test_native_unregistered_destination_blocks_before_import(self):
        plan = self.plan()
        (self.root / plan["assets"][0]["destination"].removeprefix("/Game/")).mkdir(parents=True)
        fake = self.fake()
        with self.assertRaisesRegex(importer.ValidationError, "on disk"): self.execute_fake(fake, plan)
        self.assertEqual(fake.calls, [])

    def test_policy_flags_sync_no_overwrite_no_autosave_and_actual_result_paths(self):
        fake = self.fake()
        report = self.execute_fake(fake)
        flags = fake.tasks[0].values
        self.assertTrue(flags["automated"])
        for key in ("async_", "replace_existing", "replace_existing_settings", "save"):
            self.assertIs(flags[key], False)
        self.assertNotIn("destination_name", flags)
        self.assertEqual(report["status"], "engine_import_completed")
        self.assertEqual(report["results"][0]["saved_object_paths"], fake.saved)
        self.assertEqual(report["results"][0]["objects"][0]["class"], "StaticMesh")

    def test_empty_import_is_failure_not_success(self):
        fake = FakeEditor(self.root, objects=False)
        with self.assertRaisesRegex(importer.ValidationError, "no imported objects"): self.execute_fake(fake)
        self.assertEqual(fake.saved, [])

    def test_outside_result_never_saved(self):
        fake = self.fake(); fake.escape = True
        with self.assertRaisesRegex(importer.ValidationError, "outside"): self.execute_fake(fake)
        self.assertEqual(fake.saved, [])

    def test_noncanonical_result_paths_never_saved(self):
        for suffix in ("/../Production/X.X", "/./X.X", "//X.X", "/Nested\\X.X", "/X.X:Child"):
            with self.subTest(suffix=suffix):
                fake = self.fake(); fake.path_suffix = suffix
                with self.assertRaisesRegex(importer.ValidationError, "noncanonical"): self.execute_fake(fake)
                self.assertEqual(fake.saved, [])

    def test_failed_save_is_not_reported_complete(self):
        fake = self.fake(); fake.save_ok = False
        with self.assertRaisesRegex(importer.ValidationError, "failed to save"): self.execute_fake(fake)
        self.assertEqual(fake.saved, [])

    def test_skinned_source_cannot_pass_as_static_mesh(self):
        self.set_glb(minimal_glb({"meshes": [{}], "skins": [{"joints": [0]}]}))
        fake = self.fake()
        with self.assertRaisesRegex(importer.ValidationError, "no SkeletalMesh"): self.execute_fake(fake)
        self.assertEqual(fake.saved, [])


if __name__ == "__main__":
    unittest.main()
