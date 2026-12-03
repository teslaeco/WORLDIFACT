from pathlib import Path
import bpy, json, math, hashlib
from mathutils import Vector
root=Path(__file__).resolve().parent;out=root/'showroom';out.mkdir(exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True);s=bpy.context.scene
def material(name,c,r=.55,m=0):
 mat=bpy.data.materials.new(name);mat.diffuse_color=(*c,1);mat.use_nodes=True
 bs=mat.node_tree.nodes['Principled BSDF'];bs.inputs['Base Color'].default_value=(*c,1);bs.inputs['Roughness'].default_value=r;bs.inputs['Metallic'].default_value=m;return mat
def box(n,loc,d,mat,b=.002):
 bpy.ops.mesh.primitive_cube_add(size=1,location=loc);o=bpy.context.object;o.name=n;o.scale=d;bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
 o.data.materials.append(mat)
 if b:mo=o.modifiers.new('Rolled radius','BEVEL');mo.width=b;mo.segments=3
 return o
def woodboard(name,x,y,z,w,h,deep,mat):
 return box(name,(x,y,z),(w,h,deep),mat,.005)
def cylinder(name,a,b,r,mat,n=28):
 a,b=Vector(a),Vector(b);bpy.ops.mesh.primitive_cylinder_add(vertices=n,radius=r,depth=(b-a).length,location=(a+b)/2);o=bpy.context.object;o.name=name;o.rotation_euler=(b-a).to_track_quat('Z','Y').to_euler();o.data.materials.append(mat)
 for p in o.data.polygons:p.use_smooth=True
 return o
def cable(name,points,r,mat):
 c=bpy.data.curves.new(name,'CURVE');c.dimensions='3D';c.resolution_u=12;c.bevel_depth=r;c.bevel_resolution=3
 sp=c.splines.new('BEZIER');sp.bezier_points.add(len(points)-1)
 for pt,co in zip(sp.bezier_points,points):pt.co=co;pt.handle_left_type='AUTO';pt.handle_right_type='AUTO'
 o=bpy.data.objects.new(name,c);s.collection.objects.link(o);o.data.materials.append(mat)
def add_asset(path,name,xyz,tilt=0):
 before=set(s.objects);bpy.ops.import_scene.gltf(filepath=str(path));added=set(s.objects)-before
 e=bpy.data.objects.new(name,None);s.collection.objects.link(e);e.empty_display_size=.04
 for o in added:
  if o.parent is None:o.parent=e
 e.location=xyz;e.rotation_euler.x=tilt
 return len(added)
metal=material('Satin anthracite uprights',(.035,.045,.054),.38,.62);al=material('Chamfered steel',(.35,.42,.43),.37,.79);black=material('Black elastomer',(.017,.023,.024),.66);wood=material('Walnut laminate',(.195,.082,.040),.49);veneer=material('End grain strip',(.28,.143,.068),.60);floor=material('Mineral floor',(.103,.122,.119),.9);felt=material('Wool runner',(.056,.075,.072),.81);brass=material('Spent brass hardware',(.40,.23,.085),.46,.74)
old=root.parent/'music-assets'/'music-shop-scene.glb';syn=root/'instrument'/'splot-37.glb'
old_count=add_asset(old,'Established instrument display',(0,0,1.016));syn_count=add_asset(syn,'SPLOT 37 | playing tier',(0,-.480,.78),.095)
box('Mineral showroom floor',(0,-.20,-.031),(6,5,.055),floor,.009)
# Perforated uprights use three rails and discrete webs leaving genuine through-slots.
for x in [-.64,.64]:
 for y in [-.30,.36]:
  for dx in [-.013,0,.013]:box('Galvanised upright web',(x+dx,y,.63),(.009,.021,1.20),metal,.0008)
  for j in range(30):
   z=.055+j*.040
   box('Part between paired slots',(x,y,z),(.033,.022,.017),metal,.0009)
  box('Levelling foot',(x,y,.026),(.108,.088,.031),black,.002)
  box('Pressed top plug',(x,y,1.23),(.036,.024,.023),black,.001)
for z,y,w,h in [(.25,.02,1.35,.74),(1.005,.03,1.35,.75),(.762,-.484,1.35,.432)]:
 woodboard('Display shelf | sandwich panel',0,y,z,w,h,.024,wood)
 for dz in [-.006,0,.006]:
  box('Laminated shelf edge',(0,y-h/2-.001,z+dz),(w-.008,.002,.0015),veneer,.0004)
 for x in [-.64,.64]:
  box('Angle bracket horizontal',(x,y,z-.031),(.030,h-.04,.011),al,.001)
  cylinder('Diagonal bracket brace',(x,y+.10,z-.17),(x,y-h*.35,z-.035),.0048,al)
  for dy in [-.085,.085]:
   cylinder('Flush shelf fixing',(x,y+dy,z+.012),(x,y+dy,z+.0135),.0051,al)
for x in [-.60,.60]:
 for y in [-.29,.32]:
  cylinder('Rack fastener',(x,y-.009,.995),(x,y+.006,.995),.007,brass,6)
box('Underlay beneath instrument',(0,-.484,.777),(.80,.34,.004),felt,.002)
cable('Balanced output lead',[(.28,-.31,.846),(.39,-.19,.79),(.57,-.20,.71),(.56,-.07,.38),(.57,.16,.27)],.0026,black)
cable('MIDI patch lead',[(-.2,-.31,.849),(-.43,-.21,.81),(-.58,-.25,.74),(-.58,-.05,.55),(-.54,.12,.30)],.0022,black)
s.world=bpy.data.worlds.new('Showroom ambient');s.world.use_nodes=True;s.world.node_tree.nodes['Background'].inputs[0].default_value=(.24,.27,.28,1);s.world.node_tree.nodes['Background'].inputs[1].default_value=.48
s.render.engine='CYCLES';s.cycles.samples=60;s.cycles.use_denoising=False;s.cycles.max_bounces=4
def lamp(name,xyz,power,size,target,col):
 l=bpy.data.lights.new(name,'AREA');l.energy=power;l.color=col;l.shape='DISK';l.size=size;o=bpy.data.objects.new(name,l);s.collection.objects.link(o);o.location=xyz;o.rotation_euler=(Vector(target)-o.location).to_track_quat('-Z','Y').to_euler()
lamp('Daylight strip',(-1.6,-1.35,2.5),170,1.05,(0,0,.93),(1,.90,.77));lamp('Display edge',(.44,.74,2.42),110,.72,(0,-.14,.93),(.74,.85,1));lamp('Reflector',(.90,-1.44,1.24),70,1.02,(0,-.34,.91),(.85,.91,1))
bpy.ops.object.camera_add();c=bpy.context.object;s.camera=c;c.location=(1.57,-2.75,2.02);c.rotation_euler=(Vector((0,-.06,.88))-c.location).to_track_quat('-Z','Y').to_euler();c.data.lens=59
s.render.resolution_x=1152;s.render.resolution_y=800;s.render.resolution_percentage=100
bpy.ops.file.pack_all();bpy.ops.wm.save_as_mainfile(filepath=str(out/'listening-room.blend'),compress=True)
bpy.ops.export_scene.gltf(filepath=str(out/'listening-room.glb'),export_format='GLB',export_apply=True,export_yup=True)
(out/'components.json').write_text(json.dumps({'existing_shop_glb_sha256':hashlib.sha256(old.read_bytes()).hexdigest(),'new_synth_glb_sha256':hashlib.sha256(syn.read_bytes()).hexdigest(),'existing_scene_imported_nodes':old_count,'synth_imported_nodes':syn_count,'unreal_verified':False},indent=2))
s.render.filepath=str(out/'listening-room.png');bpy.ops.render.render(write_still=True)
