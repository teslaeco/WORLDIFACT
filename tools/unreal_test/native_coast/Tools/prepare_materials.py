"""Run once in Unreal editor using -ExecutePythonScript=... to save native material assets."""
from pathlib import Path
import unreal

root=Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
folder='/Game/CoastMaterials'
assets=unreal.EditorAssetLibrary
assets.make_directory(folder)
tools=unreal.AssetToolsHelpers.get_asset_tools()
for source in sorted(p for p in (root/'Tools'/'Textures').iterdir() if p.suffix.lower() in ('.png','.jpg')):
    if assets.does_asset_exist(folder+'/'+source.stem):
        continue
    task=unreal.AssetImportTask()
    task.set_editor_property('filename',str(source))
    task.set_editor_property('destination_path',folder)
    task.set_editor_property('destination_name',source.stem)
    task.set_editor_property('automated',True)
    task.set_editor_property('save',True)
    tools.import_asset_tasks([task])
    tex=assets.load_asset(folder+'/'+source.stem)
    if not tex:raise RuntimeError('Could not import '+str(source))
    if source.stem!='Sand':
        tex.set_editor_property('srgb',False)
        tex.set_editor_property('compression_settings',unreal.TextureCompressionSettings.TC_NORMALMAP if source.stem in ('SandNormal','SandNormalFlat') else unreal.TextureCompressionSettings.TC_MASKS)
        assets.save_loaded_asset(tex,False)
path=folder+'/M_Surface'
mat=assets.load_asset(path) if assets.does_asset_exist(path) else tools.create_asset('M_Surface',folder,unreal.Material,unreal.MaterialFactoryNew())
edit=unreal.MaterialEditingLibrary
edit.delete_all_material_expressions(mat)
mat.set_editor_property('two_sided',True)
def node(kind,x,y):
    return edit.create_material_expression(mat,kind,x,y)
def param(kind,name,val,x,y):
    obj=node(kind,x,y);obj.set_editor_property('parameter_name',name)
    obj.set_editor_property('default_value',val);return obj
def texture(name,default,sampler,y):
    obj=node(unreal.MaterialExpressionTextureSampleParameter2D,-640,y);obj.set_editor_property('parameter_name',name)
    obj.set_editor_property('texture',default);obj.set_editor_property('sampler_type',sampler);return obj
def link(a,output,b,target):
    if not edit.connect_material_expressions(a,output,b,target):raise RuntimeError('Could not connect '+target)
def bind(a,output,prop):
    if not edit.connect_material_property(a,output,prop):raise RuntimeError('Could not connect '+str(prop))
# Texture defaults originate in this project, including neutral white and flat tangent-space normal.
white=assets.load_asset(folder+'/SandWhite')
normal=assets.load_asset(folder+'/SandNormalFlat')
if not white or not normal:raise RuntimeError('Neutral texture assets are missing')
color=param(unreal.MaterialExpressionVectorParameter,'Color',unreal.LinearColor(1,1,1,1),-650,-420)
albedo=texture('AlbedoMap',assets.load_asset('/Engine/EngineResources/WhiteSquareTexture'),unreal.MaterialSamplerType.SAMPLERTYPE_COLOR,-250)
rough=param(unreal.MaterialExpressionScalarParameter,'Roughness',.55,-620,50)
roughtex=texture('RoughnessMap',white,unreal.MaterialSamplerType.SAMPLERTYPE_MASKS,180)
metal=param(unreal.MaterialExpressionScalarParameter,'Metallic',0.,-360,490)
emission=param(unreal.MaterialExpressionVectorParameter,'Emission',unreal.LinearColor(0,0,0,1),-390,650)
norm=texture('NormalMap',normal,unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL,860)
base=node(unreal.MaterialExpressionMultiply,-160,-290);link(color,'',base,'A');link(albedo,'RGB',base,'B')
rm=node(unreal.MaterialExpressionMultiply,-160,100);link(rough,'',rm,'A');link(roughtex,'R',rm,'B')
for a,o,p in [(base,'','MP_BASE_COLOR'),(rm,'','MP_ROUGHNESS'),(metal,'','MP_METALLIC'),(emission,'','MP_EMISSIVE_COLOR'),(norm,'RGB','MP_NORMAL')]:
    bind(a,o,getattr(unreal.MaterialProperty,p))
edit.recompile_material(mat);assets.save_loaded_asset(mat,False)
if not assets.does_asset_exist(path):raise RuntimeError('Native material was not saved')
unreal.log('WORLDIFACT_COAST_MATERIALS_READY '+str(len(assets.list_assets(folder))))
