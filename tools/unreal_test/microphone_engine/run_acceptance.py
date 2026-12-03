"""Verify a generated WORLDIFACT package in an isolated Unreal project."""
import json
from pathlib import Path
import sys
import unreal

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from import_worldifact import import_scene
level = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
path = "/Game/WORLDIFACT/Checks/Microphone"
if unreal.EditorAssetLibrary.does_asset_exist(path):
    raise RuntimeError("Acceptance map already exists. Reuse its receipt or start a fresh project.")
if not level.new_level(path):
    raise RuntimeError("Unable to create the acceptance map.")
actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
before = {actor.get_path_name() for actor in actors.get_all_level_actors()}
import_scene(ROOT)
new = [actor for actor in actors.get_all_level_actors() if actor.get_path_name() not in before]
if not new or not level.save_current_level():
    raise RuntimeError("No imported actors or failed to persist acceptance map.")
report = {"engine":unreal.SystemLibrary.get_engine_version(),"map":path,
          "new_actors":[{"label":a.get_actor_label(),"class":a.get_class().get_name()} for a in new]}
(ROOT / "acceptance.json").write_text(json.dumps(report,indent=2))
unreal.log("WORLDIFACT_UNREAL_ACCEPTANCE "+json.dumps(report))
