# WORLDIFACT GLB importer — prepared, not engine tested

This tool has passed offline policy tests and preflight on all 12 GLBs in the final gallery staging directory; earlier music/pilot receipts are retained too. It has **not been executed inside Unreal Engine**. The adapter requires the editor to report version `5.8.4` at runtime; another version is refused rather than silently treated as compatible.

`import_assets.py` uses the documented editor `AssetImportTask` / `AssetTools.import_asset_tasks` path. GLB is handled by the editor's enabled glTF/Interchange importer. No deprecated legacy `GLTFImportFactory` is selected, no engine files are installed, and no credentials, download, cloud or billing API is used.

## Stage and preflight

Keep the manifest and original GLBs together in a local staging directory. Both the existing per-batch `manifest.json` and the gallery `catalog.json` work when their `assets` entries contain `id`, relative `glb`, and `glb_sha256`. `glb_bytes`, when present, is also checked. Asset paths are relative to the manifest's directory; the manifest itself must be inside the explicitly allowed staging root.

```bash
python import_assets.py --staging-root /data/worldifact-stage \
  --manifest manifest.json --report preflight-001.json --dry-run
python -m unittest discover -s tests/unreal_test -p 'test_import_assets.py' -v
```

The report path is relative to staging and its parent must already exist. Existing reports are refused. Select a subset with repeated `--asset performance-sampler` arguments. The default is all manifest assets. Dry-run is also the default when neither mode flag is supplied; it does not import the `unreal` Python module.

Preflight verifies SHA-256, optional byte receipts, GLB version and container/chunk bounds, embedded BIN length, and absence of external resource URIs. It rejects absolute paths, traversal, URL paths, symlink files/directories, duplicate JSON keys, conflicting hashes and duplicate or unsafe asset IDs. It hashes large BIN payloads in chunks; the 64 MiB limit applies only to JSON metadata, not to triangles, texture data or total model size. Embedded `data:` resources are allowed. This validation is not a substitute for glTF mesh conformance or visual inspection.

## Actual import in an isolated editor

Use a disposable local UE **5.8.4** test project, outside Play In Editor, with the Python Editor Script, Editor Scripting Utilities and the engine's glTF/Interchange import support enabled. Use its standard trusted import pipelines. Keep source control disabled; the adapter refuses an enabled provider because editor save operations can attempt a checkout. For a strict offline run, deny network access to the editor process at the operating-system/container level as well: the script does not implement a sandbox for Unreal's analytics, plugins or native code.

In that editor's Python console, load this reviewed script and call:

```python
import sys
sys.path.insert(0, "/data/worldifact-tools/importer")
import import_assets
receipt = import_assets.run(
    staging_root="/data/worldifact-stage",
    manifest_relative="manifest.json",
    report_relative="engine-import-001.json",
    selected_ids=["performance-sampler"],
    execute=True,
)
```

Use forward-slash absolute local paths on Windows, for example `D:/Worldifact/stage`. The script's callable entry point avoids assuming any particular editor command-line quoting or startup timing. `--execute` is equivalent when the editor launches the script with its arguments correctly provided. Running that flag under ordinary system Python fails with an explicit missing-`unreal` error; it never simulates import.

Every run derives a fresh destination below the fixed prefix:

`/Game/WORLDIFACT/Test20261202/Run_<random-UUID>/<asset_id>/`

The manifest cannot choose a Content destination. Before any import, and again before each task, the adapter refuses existing destinations both in the editor and on disk. Existing files are never deleted or replaced. Tasks explicitly use `automated=True`, `async_=False`, `replace_existing=False`, `replace_existing_settings=False`, `save=False`. It deliberately does not rely on `destination_name`, which Interchange can ignore.

After the synchronous task, `get_objects()` obtains completed results. The script records returned object paths, classes, engine version and save outcomes. It checks every returned/reported path belongs to that asset's isolated destination before saving only those objects. A GLB containing meshes must return a mesh asset; a skinned GLB must return a `SkeletalMesh`, so a static-only pilot import cannot pass as completed. An empty result, path escape, redirect to another object, exception or save failure fails the run. Failed imports may leave new unsaved or partially saved assets in their isolated folder; the report records observed paths and never deletes them automatically. Run one editor/import at a time with the staging inputs held unchanged; this is not a transaction against another process editing the same files or project.

## Read the receipt accurately

| Status | Meaning |
| --- | --- |
| `prepared_not_engine_tested` | Offline checks passed; no engine import occurred. |
| `preflight_failed` | Inputs, target version, prerequisites or destination check failed before importing. |
| `engine_import_started` | An actual editor import was attempted; this can remain after a crash. |
| `engine_import_failed` | A real attempt failed; inspect per-asset errors and the Unreal log. |
| `engine_import_completed` | The editor returned objects and reported successful saves for all selected inputs. |

`engine_tested` means an engine import was attempted, not that quality or gameplay passed. A completed import does not certify material equivalence, skin weights, skeleton animation, Nanite, Lumen, collisions, shader compilation, FPS or visual acceptance. Those report claims remain false. The script records Python/API errors; retain the editor's normal log for native importer diagnostics.

The tests use an explicitly named `FakeEditor` only to verify safety policy and failure reporting. A passing fake does not establish that the real Unreal APIs accept these assets. `music-preflight.json` and `pilot-preflight.json` are real offline receipts, not mocked engine results.

## Official API sources checked on 2026-12-02

- [UE 5.8 UAssetImportTask](https://dev.epicgames.com/documentation/unreal-engine/API/Editor/UnrealEd/UAssetImportTask?application_version=5.8): overwrite, async, automation, save flags and Interchange destination-name caveat.
- [UE 5.8 GetObjects](https://dev.epicgames.com/documentation/unreal-engine/API/Editor/UnrealEd/UAssetImportTask/GetObjects): returns imported objects and waits for asynchronous results.
- [Python AssetImportTask](https://dev.epicgames.com/documentation/en-us/unreal-engine/python-api/class/AssetImportTask?application_version=5.7): Python property names; cross-checked with the [5.8 Python index](https://dev.epicgames.com/documentation/en-us/unreal-engine/python-api/genindex-A) and current 5.8 C++ API above. The version-pinned 5.8 Python class page was unavailable during retrieval.
- [Python AssetTools, current 5.8 API](https://dev.epicgames.com/documentation/en-us/unreal-engine/python-api/class/AssetTools): `import_asset_tasks`.
- [Python EditorAssetLibrary 5.8](https://dev.epicgames.com/documentation/en-us/unreal-engine/python-api/class/EditorAssetLibrary?application_version=5.8): object enumeration/loading/saving; save may attempt source-control checkout.
- [Source control helpers 5.8](https://dev.epicgames.com/documentation/unreal-engine/API/Developer/SourceControl/USourceControlHelpers) and [Python SourceControl](https://dev.epicgames.com/documentation/en-us/unreal-engine/python-api/class/SourceControl?application_version=5.7): enabled-provider check.
- [Importing with Interchange, current guide](https://dev.epicgames.com/documentation/en-us/unreal-engine/importing-assets-using-interchange-in-unreal-engine): GLB/glTF Python workflow. The guide currently labels itself 5.9; it is context, not proof of a 5.8.4 execution.

The engine version is checked at runtime because documentation alone cannot prove which binary is installed or that an import succeeded.

Final staged-gallery preflight: `evidence/gallery-preflight.json` records12 actual GLBs from the complete publication staging directory, with SHA/size/container checks passed. It is an offline preparation receipt and explicitly sets engine_tested=false.
