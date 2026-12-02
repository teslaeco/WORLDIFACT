"""Derived coastal material study. Original scene and masters stay unchanged."""
import bpy, json, math, hashlib
from pathlib import Path
from mathutils import Vector

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / 'coastal-assets/coastal-world.blend'
bpy.ops.wm.open_mainfile(filepath=str(SOURCE))
sc = bpy.context.scene
sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = 64
sc.cycles.use_denoising = False
sc.render.threads_mode = 'FIXED'
sc.render.threads = 2
images = {}
provenance = json.loads((ROOT/'material-provenance.json').read_text())
for entry in provenance['render_variants']:
    im = bpy.data.images.load(str(ROOT/'textures'/entry['filename']), check_existing=True)
    assert tuple(im.size) == (8192, 8192), (entry['filename'], tuple(im.size))
    if entry['role'] != 'Diffuse':
        im.colorspace_settings.name = 'Non-Color'
    images[entry['role']] = im
    entry['verified_dimensions'] = list(im.size)
    im.pack()

mat = bpy.data.materials.new('Poly Haven aerial_beach_01 — native 8K scanned sand')
mat.use_nodes = True
nt = mat.node_tree; nt.nodes.clear()
out = nt.nodes.new('ShaderNodeOutputMaterial')
bs = nt.nodes.new('ShaderNodeBsdfPrincipled')
nt.links.new(bs.outputs['BSDF'], out.inputs['Surface'])
uv = nt.nodes.new('ShaderNodeUVMap')
uv.uv_map = 'CoastalMetricUV'
nodes = {}
for i, (role,im) in enumerate(images.items()):
    n = nt.nodes.new('ShaderNodeTexImage'); n.image = im
    n.name = role + ' native 8192'; n.label = n.name
    n.location = (-600, 150-i*220)
    nt.links.new(uv.outputs['UV'], n.inputs['Vector']); nodes[role] = n
nt.links.new(nodes['Diffuse'].outputs['Color'], bs.inputs['Base Color'])
nt.links.new(nodes['Rough'].outputs['Color'], bs.inputs['Roughness'])
normal = nt.nodes.new('ShaderNodeNormalMap')
nt.links.new(nodes['nor_gl'].outputs['Color'], normal.inputs['Color'])
nt.links.new(normal.outputs['Normal'], bs.inputs['Normal'])
bs.inputs['Metallic'].default_value = 0

terrain = bpy.data.objects['Sculpted dune sand terrain']
for obj in [terrain, bpy.data.objects['Wet intertidal sand']]:
    uv_layer = obj.data.uv_layers.get('CoastalMetricUV') or obj.data.uv_layers.new(name='CoastalMetricUV')
    obj.data.uv_layers.active = uv_layer
    uv_layer.active_render = True
    for poly in obj.data.polygons:
        for li in poly.loop_indices:
            p = obj.matrix_world @ obj.data.vertices[obj.data.loops[li].vertex_index].co
            uv_layer.data[li].uv = (p.x/30.0, p.y/30.0)
    obj.data.materials.clear(); obj.data.materials.append(mat)
    for p in obj.data.polygons: p.material_index = 0

# Keep the macro terrain. Additional real vertices carry local relief;
# this amplitude is an artistic setting, not a surveyed beach measurement.
bpy.context.view_layer.objects.active = terrain
bpy.ops.object.select_all(action='DESELECT'); terrain.select_set(True)
sub = terrain.modifiers.new('Additional real geometry for scanned surface relief','SUBSURF')
sub.subdivision_type = 'SIMPLE'; sub.levels = 2
bpy.ops.object.modifier_apply(modifier=sub.name)
tex = bpy.data.textures.new('Native 8K scanned beach height', type='IMAGE')
height_entry = next(x for x in provenance['files'] if x['role']=='Displacement')
height_image = bpy.data.images.load(str(ROOT/'textures'/height_entry['filename']))
height_image.colorspace_settings.name = 'Non-Color'
assert tuple(height_image.size) == (8192,8192)
tex.image = height_image; tex.extension = 'REPEAT'
dis = terrain.modifiers.new('Physical beach microrelief 9cm range','DISPLACE')
dis.texture = tex; dis.texture_coords = 'UV'; dis.uv_layer = 'CoastalMetricUV'
dis.direction = 'NORMAL'; dis.strength = .09; dis.mid_level = .5
bpy.ops.object.modifier_apply(modifier=dis.name)
bpy.data.textures.remove(tex)
bpy.data.images.remove(height_image)
for p in terrain.data.polygons: p.use_smooth = True

# Water is a dielectric. Its roughness now reflects the sky softly.
water = bpy.data.materials.get('Coastal sea surface')
if water:
    wbs = water.node_tree.nodes.get('Principled BSDF')
    wbs.inputs['Metallic'].default_value = 0
    wbs.inputs['IOR'].default_value = 1.333
    wbs.inputs['Roughness'].default_value = .12
    wbs.inputs['Transmission Weight'].default_value = .45

sky_path = ROOT/'textures/kloppenheim_03_puresky_8k.hdr'
if sky_path.exists():
    sky = bpy.data.images.load(str(sky_path)); assert tuple(sky.size) == (8192,4096)
    sky.pack()
    wn = sc.world.node_tree; wn.nodes.clear()
    wo = wn.nodes.new('ShaderNodeOutputWorld'); bg = wn.nodes.new('ShaderNodeBackground')
    env = wn.nodes.new('ShaderNodeTexEnvironment'); env.image = sky
    coords = wn.nodes.new('ShaderNodeTexCoord'); mapping = wn.nodes.new('ShaderNodeMapping')
    mapping.inputs['Rotation'].default_value[2] = .7
    wn.links.new(coords.outputs['Generated'], mapping.inputs['Vector'])
    wn.links.new(mapping.outputs['Vector'], env.inputs['Vector'])
    wn.links.new(env.outputs['Color'],bg.inputs['Color']); bg.inputs['Strength'].default_value=.65
    wn.links.new(bg.outputs['Background'], wo.inputs['Surface'])
    bpy.data.objects['Coastal afternoon sunlight'].data.energy = 0

sc.view_settings.view_transform = 'AgX'
sc.view_settings.exposure = 0
sc.render.image_settings.file_format='PNG'
cam=sc.camera;cam.data.lens=24;cam.data.dof.use_dof=False
cam.location=(22,-33,17)
cam.rotation_euler=(Vector((-6,10,14))-cam.location).to_track_quat('-Z','Y').to_euler()
sc.render.resolution_x=1920;sc.render.resolution_y=1280;sc.render.resolution_percentage=100
terrain.data.calc_loop_triangles()
stats={'source_scene':str(SOURCE),'source_sha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
       'terrain_triangles':len(terrain.data.loop_triangles),'native_material_resolution':[8192,8192],
       'physical_tile_m':30,'artistic_displacement_range_m':.09,
       'render_map_encoding':'native vendor 8K JPEG; unmodified EXR/PNG masters retained separately',
       'unreal_import_tested':False,'photogrammetric_site_reconstruction':False,
       'quality_status':'material and lighting candidate; full scene realism pending'}
(ROOT/'material-provenance.json').write_text(json.dumps(provenance,indent=2))
(ROOT/'scene-evidence.json').write_text(json.dumps(stats,indent=2))
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'coastal-world-8k-material-study.blend'),compress=True)
sc.render.filepath=str(ROOT/'coastal-world-8k-hero.png')
bpy.ops.render.render(write_still=True)
cam.location=(7.1,-13,9.0);target=Vector((3.5,-8,7.3))
cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler();cam.data.lens=60
sc.render.resolution_x=1200;sc.render.resolution_y=1400
sc.render.filepath=str(ROOT/'coastal-viewpoint-8k.png')
bpy.ops.render.render(write_still=True)
print('COASTAL_8K_MATERIAL_STUDY_COMPLETE',json.dumps(stats),flush=True)
