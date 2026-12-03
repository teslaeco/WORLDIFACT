# Read-only post-import audit

Status: **prepared_not_engine_tested**. These scripts have not executed in Unreal. Offline fakes exercise failure handling and API argument contracts; they are not an editor compatibility or rendering result.

The audit inspects one exact `/Game/WORLDIFACT/Test20261202/Run_<32-lowercase-hex>` folder in **UE 5.8.4**. It enumerates disk-gathered Asset Registry records, checks their local `.uasset` files, classifies mesh/material/texture/skeleton assets, and reports other asset classes too. It queries direct hard and soft package dependencies separately. An absent dependency is labelled `missing_from_disk_registry`, not asserted to be a deleted file: mounted content, scan filters, native `/Script` modules and package-level registry semantics limit this test.

For clean, saved Texture2D objects it reads `blueprint_get_size_x/y`. Those are the texture dimensions exposed by that API, not a certificate of original image resolution, resident mip count, UV fidelity, material correctness or 8K rendering. Dirty textures and redirectors are not loaded. Unsupported texture types and failed reads remain explicit findings. Changes in package dirty state, `.uasset` size/mtime or optional `.uexp`, `.ubulk`, `.uptnl` sidecars invalidate the dimensions during that snapshot. This is not a hash-level consistency proof or a check of virtualized bulk storage.

No asset save, import, edit, checkout, rename, delete, redirector fixup or unload is called. A scoped registry rescan updates its in-memory index while preserving deny-list filters. Texture loading can trigger Unreal post-load and DDC work; this code cannot prevent independent plugins or editor autosave from acting. Run it in an otherwise idle editor outside PIE, after import and saves finish. It does not recursively load dependency objects or modify the active level.

Prepare without Unreal:

```bash
python audit_import.py \
  --scope /Game/WORLDIFACT/Test20261202/Run_0123456789abcdef0123456789abcdef \
  --report /existing/report-directory/audit-plan.json --dry-run
```

Use the **actual run ID** from the guarded importer's receipt. The example ID above does not refer to an imported project. The default is preparation only. Report paths must be new `.json` files with existing non-symlink parents; nothing is overwritten.

After real import, execute in the editor's Python console, with Python Editor Script Plugin and Editor Scripting Utilities available:

```python
import sys
sys.path.insert(0, "/absolute/path/to/tools/unreal_test/post_import")
import audit_import
report = audit_import.run(
    scope="/Game/WORLDIFACT/Test20261202/Run_ACTUAL_32_HEX_ID",
    report_path="/existing/external-report-directory/audit-001.json",
    receipt_path="/existing/staging/import-execution.json",
    execute=True,
)
```

`Run_ACTUAL_32_HEX_ID` is an intentionally invalid placeholder: replace it with the real ID before running. The optional receipt must be an actual completed/failed engine-import receipt, not a preflight plan. Its SHA256 and only its `saved_object_paths` are used for comparison. Missing expected paths and extra observed paths are reported independently. Supplying no receipt still audits the exact run folder, but cannot prove completeness against an intended import.

Execution refuses a different engine version, active PIE, initial registry discovery and an output path inside project Content. Exit `0` means preparation succeeded or the requested audit completed without findings; `2` means audit findings; `1` means failure. `quality_accepted` and `unreal_render_verified` always remain false. A real execution receipt sets `engine_execution_observed`; that records this audit attempt, not a successful game test.

Metadata safety bounds are 10,000 observed assets, 100,000 dependency entries and a 16 MiB optional receipt. They do not reduce geometry, textures or full-resolution source models. Reports can include project asset names; review them before public publication.

Run the offline contract suite:

```bash
python -m unittest discover -s . -p 'test_audit_import.py' -v
```

Official API references checked on 2026-12-02:

- [AssetRegistry 5.8](https://dev.epicgames.com/documentation/en-us/unreal-engine/python-api/class/AssetRegistry?application_version=5.8): disk-only queries, scoped synchronous scanning, direct package references and class ancestry.
- [AssetData 5.8](https://dev.epicgames.com/documentation/en-us/unreal-engine/python-api/class/AssetData?application_version=5.8): names, class paths, validity, redirectors and object loading.
- [Texture2D 5.8](https://dev.epicgames.com/documentation/en-us/unreal-engine/python-api/class/Texture2D?application_version=5.8): `blueprint_get_size_x/y`.
- [FAssetRegistryDependencyOptions 5.8](https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/AssetRegistry/FAssetRegistryDependencyOptions?application_version=5.8): game/editor, hard/soft package flags. Python query-struct properties follow these reflected fields; the adapter fails rather than suppressing an unavailable flag.
- [EditorLoadingAndSavingUtils](https://dev.epicgames.com/documentation/en-us/unreal-engine/python-api/class/EditorLoadingAndSavingUtils): only the dirty-content-package getter is used. The unversioned page reported Python 5.8 when checked; the version-query URL was unavailable to the research tool.
- [LevelEditorSubsystem](https://dev.epicgames.com/documentation/en-us/unreal-engine/python-api/class/LevelEditorSubsystem): `is_in_play_in_editor`. The unversioned page reported Python 5.8 when checked; the 5.8 query URL was unavailable. Availability still requires real editor verification.

Repository test command (from the checkout root): `python -m unittest discover -s tests/unreal_test -p "test_audit_import.py" -v`.
