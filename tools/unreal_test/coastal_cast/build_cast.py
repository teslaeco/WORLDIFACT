# SPDX-License-Identifier: GPL-3.0-or-later
"""Build independently fitted, clothed ensemble members with CC0 MakeHuman resources.
Invoke from Blender with -- ROLE SOURCE. SOURCE contains mpfb2/ and assets/.
Outputs are derived mesh/rig/PBR assets, not photographs of individuals.
"""
import hashlib
import importlib.util
import json
import math
import struct
import sys
import types
from pathlib import Path
import bpy
from mathutils import Vector

ROOT=Path(__file__).resolve().parent
role,source=sys.argv[sys.argv.index('--')+1:][:2]
source=Path(source).resolve()
models={
    "coastal-sound-engineer": {"label":"Coastal sound engineer","age":.44,"gender":.04,"height":.44,
        "muscle":.48,"weight":.54,"family":"african","skin":"young_african_female","hair":"afro01",
        "brow":"eyebrow006","outfit":"female_casualsuit01","shoe":"shoes02"},
    "harbour-mechanic": {"label":"Harbour mechanic","age":.72,"gender":.97,"height":.61,
        "muscle":.67,"weight":.61,"family":"asian","skin":"middleage_asian_male","hair":"short03",
        "brow":"eyebrow001","outfit":"male_worksuit01","shoe":"shoes01"}
}
profile=models[role]
stage=ROOT/"stage"; models_dir=stage/"models"/role; renders=stage/"renders"/role
models_dir.mkdir(parents=True,exist_ok=True);renders.mkdir(parents=True,exist_ok=True)
for name in ("bl_ext","bl_ext.worldifact"):
    if name not in sys.modules:
        mod=types.ModuleType(name);mod.__path__=[];sys.modules[name]=mod
pkg="bl_ext.worldifact.mpfb"; package=source/"mpfb2/src/mpfb"
spec=importlib.util.spec_from_file_location(pkg,str(package/"__init__.py"),submodule_search_locations=[str(package)])
mpfb=importlib.util.module_from_spec(spec);sys.modules[pkg]=mpfb;spec.loader.exec_module(mpfb)
bpy.context.preferences.addons.new().module=pkg;mpfb.register();mpfb.set_preference("mpfb_second_root",str(source/"assets"))
from bl_ext.worldifact.mpfb.services.locationservice import LocationService
from bl_ext.worldifact.mpfb.services.humanservice import HumanService
from bl_ext.worldifact.mpfb.services.assetservice import AssetService
from bl_ext.worldifact.mpfb.services.targetservice import TargetService
from bl_ext.worldifact.mpfb.services.exportservice import ExportService
from bl_ext.worldifact.mpfb.services.objectservice import ObjectService
LocationService.update_second_root()
bpy.ops.object.select_all(action="SELECT");bpy.ops.object.delete(use_global=False)
macros=TargetService.get_default_macro_info_dict()
for attr in ("age","gender","height","muscle","weight"):macros[attr]=profile[attr]
macros["race"]={k:float(k==profile["family"]) for k in ("african","asian","caucasian")}
human=HumanService.create_human(macro_detail_dict=macros)
sub=human.modifiers.new("Facial and body surface","SUBSURF");sub.levels=2;sub.render_levels=2
skin=AssetService.find_asset_absolute_path(profile["skin"]+".mhmat",asset_subdir="skins")
HumanService.set_character_skin(skin,human,skin_type="GAMEENGINE");HumanService.add_builtin_rig(human,"game_engine")
items=[("eyes","high-poly","Eyes"),("eyebrows",profile["brow"],"Eyebrows"),("eyelashes","eyelashes01","Eyelashes"),("teeth","teeth_base","Teeth"),("tongue","tongue01","Tongue"),("hair",profile["hair"],"Hair"),("clothes",profile["outfit"],"Clothes"),("clothes",profile["shoe"],"Clothes")]
for folder,name,kind in items:
    path=AssetService.find_asset_absolute_path(name+".mhclo",asset_subdir=folder)
    if not path:raise ValueError("Missing licensed input: "+name)
    HumanService.add_mhclo_asset(path,human,asset_type=kind,material_type="GAMEENGINE",subdiv_levels=2 if kind=="Clothes" else 1)
for mat in bpy.data.materials:
    if not mat.use_nodes:continue
    p=next((p for p in mat.node_tree.nodes if p.type=='BSDF_PRINCIPLED'),None)
    if not p:continue
    p.inputs["Roughness"].default_value=.62;p.inputs["Specular IOR Level"].default_value=.32
    if mat.name.endswith('.body'):
        p.inputs["Roughness"].default_value=.51;p.inputs["Subsurface Weight"].default_value=.08;p.inputs["Subsurface Scale"].default_value=.017
    eye=mat.node_tree.nodes.get("AlphaMapTexture")
    if "high-poly" in mat.name and eye and eye.image:mat.node_tree.links.new(eye.outputs['Alpha'],p.inputs['Alpha'])
    elif not any(s in mat.name.lower() for s in ("high-poly",profile["hair"],"eyebrow","eyelashes")):
        for link in list(p.inputs["Alpha"].links):mat.node_tree.links.remove(link)
        p.inputs["Alpha"].default_value=1
for im in bpy.data.images:
    if im.source=="FILE":im.pack()
arm=ExportService.create_character_copy(human,name_suffix="_game")
body=ObjectService.find_object_of_type_amongst_nearest_relatives(arm,"Basemesh")
ExportService.bake_modifiers_remove_helpers(body,bake_masks=True,bake_subdiv=True,remove_helpers=True,also_proxy=True)
cast=[arm]+ObjectService.get_list_of_children(arm)
for o in list(bpy.data.objects):
    if o not in cast:bpy.data.objects.remove(o,do_unlink=True)
arm.name=profile["label"]+" rig"
for o in cast:
    o.hide_render=False;o.hide_set(False)
    if o.type=="MESH":
        for face in o.data.polygons:face.use_smooth=True
def aim(bone,direction):
    p=arm.pose.bones[bone];bpy.context.view_layer.update();axis=(p.tail-p.head).normalized()
    matrix=(axis.rotation_difference(Vector(direction).normalized()).to_matrix()@p.matrix.to_3x3()).to_4x4();matrix.translation=p.head;p.matrix=matrix
    bpy.context.view_layer.update()
for side,s in (("l",1),("r",-1)):
    aim("upperarm_"+side,(s*.21,.035,-1))
    aim("lowerarm_"+side,(s*.08,-(.18 if s<0 else .29),-1))
selected=[o for o in cast if o.type in ("MESH","ARMATURE")]
bpy.ops.object.select_all(action="DESELECT")
for o in selected:o.select_set(True)
bpy.context.view_layer.objects.active=arm
glb=models_dir/(role+".glb");blend=models_dir/(role+".blend")
bpy.ops.export_scene.gltf(filepath=str(glb),export_format="GLB",use_selection=True,export_apply=True,export_yup=True,
                         export_rest_position_armature=False,export_current_frame=True)
scene=bpy.context.scene;bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(blend),compress=True)
print("Cast model ready",str(glb),flush=True)
# A fresh Blender process performs the round-trip import and rendering.
