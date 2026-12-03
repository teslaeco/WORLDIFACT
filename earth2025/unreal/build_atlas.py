"""Import two independent field observations and build a separate native level for each."""
import hashlib
import json
from pathlib import Path
import unreal

project = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
source = project / "SourceData"
evidence = project / "Evidence"
evidence.mkdir(exist_ok=True)
levels = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
assets = unreal.get_editor_subsystem(unreal.EditorAssetSubsystem)
tools = unreal.AssetToolsHelpers.get_asset_tools()

def import_file(filename, label, directory, kind):
    destination = f"{directory}/{label}"
    if assets.does_asset_exist(destination):
        existing = assets.load_asset(destination)
        if isinstance(existing, kind):
            return existing
    task = unreal.AssetImportTask()
    settings = {"filename": str(source / filename), "destination_path": directory,
                "destination_name": label, "automated": True, "save": True, "replace_existing": True}
    for key, value in settings.items():
        task.set_editor_property(key, value)
    if kind == unreal.Texture2D:
        task.set_editor_property("factory", unreal.TextureFactory())
    else:
        options = unreal.FbxImportUI()
        for key, value in {"automated_import_should_detect_type": False, "import_mesh": True,
                           "mesh_type_to_import": unreal.FBXImportType.FBXIT_STATIC_MESH,
                           "import_materials": False, "import_textures": False,
                           "import_animations": False}.items():
            options.set_editor_property(key, value)
        mesh_options = options.get_editor_property("static_mesh_import_data")
        for key, value in {"combine_meshes": True, "auto_generate_collision": False,
                           "generate_lightmap_u_vs": False, "build_nanite": False,
                           "normal_import_method": unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS,
                           "vertex_color_import_option": unreal.VertexColorImportOption.REPLACE}.items():
            mesh_options.set_editor_property(key, value)
        task.set_editor_property("factory", unreal.FbxFactory())
        task.set_editor_property("options", options)
    tools.import_asset_tasks([task])
    matches = [assets.load_asset(path) for path in task.get_editor_property("imported_object_paths")]
    matches = [item for item in matches if isinstance(item, kind)]
    if len(matches) != 1:
        raise RuntimeError(f"Failed to create {destination}, received {matches}")
    return matches[0]

def make_material(label, directory, texture):
    name = f"M_{label}"
    path = f"{directory}/{name}"
    material = assets.load_asset(path) if assets.does_asset_exist(path) else tools.create_asset(
            name, directory, unreal.Material, unreal.MaterialFactoryNew())
    editing = unreal.MaterialEditingLibrary
    editing.delete_all_material_expressions(material)
    material.set_editor_property("two_sided", True)
    material.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    kind = unreal.MaterialExpressionTextureSample if texture else unreal.MaterialExpressionVertexColor
    node = editing.create_material_expression(material, kind, -240, 0)
    if texture:
        node.set_editor_property("texture", texture)
    if not editing.connect_material_property(node, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR):
        raise RuntimeError(f"Failed to connect measured color for {label}")
    editing.recompile_material(material)
    return material

def create_level(name, filename, texture_file, scale):
    directory = "/Game/Atlas2025/" + name + "/Assets"
    map_path = "/Game/Atlas2025/" + name + "/" + name
    success = levels.load_level(map_path) if assets.does_asset_exist(map_path) else levels.new_level(map_path)
    if not success:
        raise RuntimeError(f"Cannot create {map_path}")
    scene = {a.get_actor_label(): a for a in actors.get_all_level_actors()}
    tex = import_file(texture_file, "Sentinel2_RGB", directory, unreal.Texture2D) if texture_file else None
    if tex and (tex.blueprint_get_size_x(), tex.blueprint_get_size_y()) != (800, 800):
        raise RuntimeError("The uploaded Sentinel-2 photograph must retain its 800×800 native pixels")
    mesh = import_file(filename, name, directory, unreal.StaticMesh)
    material = make_material(name, directory, tex)
    mesh.set_material(0, material)
    actor = scene.get(name) or actors.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(0, 0, 0))
    actor.set_actor_label(name)
    actor.static_mesh_component.set_static_mesh(mesh)
    actor.set_actor_scale3d(unreal.Vector(scale, scale, scale))
    origin, extent = actor.get_actor_bounds(False)
    extent_horizontal = max(extent.x, extent.y)
    position = origin + unreal.Vector(extent_horizontal * 1.05, -extent_horizontal * 1.45, extent_horizontal * 1.33)
    rotation = unreal.MathLibrary.find_look_at_rotation(position, origin)
    camera = scene.get("Observation camera") or actors.spawn_actor_from_class(unreal.CameraActor, position, rotation)
    camera.set_actor_label("Observation camera")
    camera.set_actor_location_and_rotation(position, rotation, False, True)
    camera.get_component_by_class(unreal.CameraComponent).set_field_of_view(57.)
    camera.set_editor_property("auto_activate_for_player", unreal.AutoReceiveInput.PLAYER0)
    unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).set_level_viewport_camera_info(position, rotation)
    if not levels.save_current_level() or not assets.save_directory(directory, only_if_is_dirty=True, recursive=True):
        raise RuntimeError(f"Could not persist {name}")
    triangles = mesh.get_num_triangles(0)
    if triangles <= 10000 or not actor.static_mesh_component.static_mesh:
        raise RuntimeError(f"Unexpected native triangle count for {name}: {triangles}")
    return {"level": map_path, "actor": name, "mesh": mesh.get_path_name(),
            "material": material.get_path_name(), "triangles": triangles,
            "actor_scale": scale, "display_extent_cm": [extent.x, extent.y, extent.z],
            "texture_px": [800, 800] if tex else None}

checksums = json.loads((source / "source-checksums.json").read_text())
for filename, digest in checksums.items():
    if hashlib.sha256((source / filename).read_bytes()).hexdigest() != digest:
        raise RuntimeError("Input verification failed: "+filename)
receipts = {}
for row in [("Aletsch", "Aletsch.fbx", "AletschRGB.jpg", 0.01),
            ("ArizonaClouds", "ArizonaClouds.fbx", None, 0.0001)]:
    receipts[row[0]] = create_level(*row)
    (evidence / (row[0] + ".json")).write_text(json.dumps(receipts[row[0]], indent=2))
    unreal.log("ATLAS2025_SAVED "+json.dumps(receipts[row[0]]))
(evidence / "import.json").write_text(json.dumps({"engine": unreal.SystemLibrary.get_engine_version(),
                                       "maps": receipts}, indent=2))
