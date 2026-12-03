"""Load render-ready measured cloud tops and actual 3D ERA5 condensate from OpenVDB."""
from pathlib import Path
import math, bpy
from mathutils import Vector
O=Path(__file__).resolve().parent/'out'
bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene
world=bpy.data.worlds.new('Overcast skylight');world.use_nodes=True
world.node_tree.nodes.get('Background').inputs[0].default_value=(.22,.35,.48,1)
world.node_tree.nodes.get('Background').inputs[1].default_value=.62;scene.world=world
scene.unit_settings.system='METRIC';scene.unit_settings.scale_length=1000.
volume=bpy.data.volumes.new('Arizona · March 14, 2025 · 19 UTC');
volume.filepath=str(O/'arizona-abi-era5.vdb')
cloud=bpy.data.objects.new('Cloud interior · GOES stereo and ERA5',volume)
scene.collection.objects.link(cloud);cloud.scale=(.001,)*3
cloud['Horizontal grid']='2.5 km';cloud['Vertical grid']='250 m';cloud['Quantity']='3D cloud condensate, kg/kg; density grid uses an illustrative optical transfer'
material=bpy.data.materials.new('Cloud droplet scattering');material.use_nodes=True;nt=material.node_tree;nt.nodes.clear()
out=nt.nodes.new('ShaderNodeOutputMaterial');scatter=nt.nodes.new('ShaderNodeVolumeScatter')
scatter.inputs['Color'].default_value=(.97,.985,1,1);scatter.inputs['Anisotropy'].default_value=.43
info=nt.nodes.new('ShaderNodeVolumeInfo');scale=nt.nodes.new('ShaderNodeMath');scale.operation='MULTIPLY';scale.inputs[1].default_value=.075
nt.links.new(info.outputs['Density'],scale.inputs[0]);nt.links.new(scale.outputs[0],scatter.inputs['Density']);nt.links.new(scatter.outputs[0],out.inputs['Volume']);volume.materials.append(material)
sun=bpy.data.lights.new('Directional sun','SUN');sun.energy=3.4;sun.angle=math.radians(1.)
ob=bpy.data.objects.new('Directional sun',sun);scene.collection.objects.link(ob);ob.rotation_euler=Vector((.52,.22,-.83)).to_track_quat('-Z','Y').to_euler()
cam=bpy.data.cameras.new('Cloud field');camera=bpy.data.objects.new('View · SW looking NE',cam);scene.collection.objects.link(camera)
camera.location=(-285,-345,205);camera.rotation_euler=(Vector((0,0,5))-camera.location).to_track_quat('-Z','Y').to_euler()
cam.type='ORTHO';cam.ortho_scale=495;cam.clip_start=.2;cam.clip_end=2000;scene.camera=camera
scene.render.engine='CYCLES';scene.cycles.samples=64;scene.cycles.use_denoising=False;scene.cycles.volume_bounces=2;scene.cycles.volume_step_rate=2.;scene.cycles.volume_max_steps=512
scene.render.resolution_x=1000;scene.render.resolution_y=640;scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG';scene.render.filepath=str(O/'Arizona-volume-render.png')
# The VDB sits adjacent to the .blend in both the output directory and downloadable pack.
bpy.ops.wm.save_as_mainfile(filepath=str(O/'Arizona-atmosfera-2025.blend'),compress=True)
volume.filepath='//arizona-abi-era5.vdb';scene.render.filepath='//Arizona-volume-render.png';bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(O/'Arizona-atmosfera-2025.blend'),compress=True)
bpy.ops.render.render(write_still=True)
