"""Independently reload both levels and check the saved meshes, materials and camera."""
import json
from pathlib import Path
import unreal
root=Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
levels=unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actors=unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
assets=unreal.get_editor_subsystem(unreal.EditorAssetSubsystem)
receipt=json.loads((root/'Evidence/import.json').read_text())
for name,record in receipt['maps'].items():
    assert levels.load_level(record['level'])
    scene={a.get_actor_label():a for a in actors.get_all_level_actors()}
    assert 'Observation camera' in scene
    comp=scene[name].static_mesh_component
    assert comp.static_mesh.get_path_name()==record['mesh']
    assert comp.static_mesh.get_num_triangles(0)==record['triangles']
    assert comp.get_material(0).get_path_name()==record['material']
    if name=='Aletsch':
        tex=assets.load_asset('/Game/Atlas2025/Aletsch/Assets/Sentinel2_RGB')
        assert (tex.blueprint_get_size_x(),tex.blueprint_get_size_y())==(800,800)
    unreal.log('ATLAS2025_REOPEN '+name+' '+str(record['triangles'])+' triangles')
(root/'Evidence/reopen.json').write_text(json.dumps({'engine':unreal.SystemLibrary.get_engine_version(),
                'maps':list(receipt['maps']),'triangles':{k:v['triangles'] for k,v in receipt['maps'].items()},
                'texture_px':[800,800],'materials':True,'camera':True},indent=2))
