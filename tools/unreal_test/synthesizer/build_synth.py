"""Original three-octave subtractive synthesizer with working key action geometry."""
import bpy, math, json, hashlib, os
from pathlib import Path
from mathutils import Vector
from math import sin,cos,pi
ROOT=Path(__file__).resolve().parent;OUT=ROOT/'instrument';OUT.mkdir(exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc=bpy.context.scene
def mat(name,color,rough=.55,metal=0,emit=0):
 m=bpy.data.materials.new(name);m.diffuse_color=(*color,1);m.use_nodes=True
 p=m.node_tree.nodes['Principled BSDF'];p.inputs['Base Color'].default_value=(*color,1);p.inputs['Roughness'].default_value=rough;p.inputs['Metallic'].default_value=metal
 if emit:p.inputs['Emission Color'].default_value=(*color,1);p.inputs['Emission Strength'].default_value=emit
 return m
metal=mat('Midnight blue | powder lacquer',(.027,.051,.071),.40,.52);trim=mat('Glass bead aluminium',(.34,.40,.42),.36,.85);black=mat('Carbon black acetal',(.012,.018,.021),.46)
dark=mat('Black contact rubber',(.028,.033,.032),.73);white=mat('Ivory key moulding',(.82,.803,.70),.34);letter=mat('Warm chalk print',(.76,.80,.74),.59)
rose=mat('Copper marker',(.55,.172,.066),.42,.45);copper=mat('Contact copper',(.65,.325,.100),.33,.82);pcb=mat('Key matrix PCB',(.043,.121,.068),.48)
led=mat('Amber illuminated OLED',(.76,.44,.15),.28,.0,1.1);glass=mat('Recessed display glass',(.016,.039,.046),.16,.21);walnut=mat('Oiled sapele',(.26,.082,.033),.46)
# A packed procedurally authored, continuous grain mapped in Y/Z across both end cheeks.
from mathutils import noise
import numpy as np
n=1024;y,x=np.mgrid[0:n,0:n]/n
wave=np.sin(x*7.2*pi+4.6*np.sin(y*6+x*2)+.7*np.sin(y*20+x*9))
fibre=np.sin(x*1743+8*np.sin(y*17)+np.sin(y*37+x*21))
var=.62+.22*wave+.072*fibre+.08*np.sin(x*392+np.sin(y*15))
data=np.zeros((n,n,4),np.float32)
for i,(base,delta) in enumerate([(.098,.25),(.033,.095),(.014,.045)]):data[:,:,i]=base+delta*var
data[:,:,3]=1
im=bpy.data.images.new('Sapele grain | generated 1024',n,n,alpha=False);im.pixels.foreach_set(data.ravel());im.pack()
nodes=walnut.node_tree.nodes;tex=nodes.new('ShaderNodeTexImage');tex.image=im
walnut.node_tree.links.new(tex.outputs['Color'],nodes['Principled BSDF'].inputs['Base Color'])
assets=[]
def mesh(name,verts,faces,m,uv=None):
 d=bpy.data.meshes.new(name);d.from_pydata(verts,[],faces);d.update();d.materials.append(m)
 if uv:
  layer=d.uv_layers.new(name='Stock grain');layer.data.foreach_set('uv',[elem for lp in d.loops for elem in uv[lp.vertex_index]])
 o=bpy.data.objects.new(name,d);sc.collection.objects.link(o);assets.append(o);return o
def bevel(o,width=.0015,segs=3):
 if width:
  mod=o.modifiers.new('Mould fillet','BEVEL');mod.width=width;mod.segments=segs
  mod=o.modifiers.new('Face normals','WEIGHTED_NORMAL')
 return o
def cube(name,loc,dim,m,b=.001):
 sx,sy,sz=[i/2 for i in dim];verts=[(a*sx,b*sy,c*sz) for c in (-1,1) for b in (-1,1) for a in (-1,1)]
 o=mesh(name,verts,[(0,2,3,1),(4,5,7,6),(0,1,5,4),(2,6,7,3),(0,4,6,2),(1,3,7,5)],m,[(v[1]*1.5+.26,v[2]*7+.5) for v in verts] if m==walnut else None)
 o.location=loc;return bevel(o,b)
def poly(name,loop,z0,z1,m,b=.0008):
 n=len(loop);verts=[(x,y,z) for z in [z0,z1] for x,y in loop]
 return bevel(mesh(name,verts,[tuple(reversed(range(n))),tuple(range(n,n*2))]+[(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)],m),b)
def ring(name,xyz,ring_profiles,m,n=36):
 verts=[(r*cos(a*2*pi/n),r*sin(a*2*pi/n),z) for (z,r) in ring_profiles for a in range(n)]
 fs=[tuple(reversed(range(n))),tuple(range((len(ring_profiles)-1)*n,len(ring_profiles)*n))]
 fs.extend((j*n+k,j*n+(k+1)%n,(j+1)*n+(k+1)%n,(j+1)*n+k) for j in range(len(ring_profiles)-1) for k in range(n))
 o=mesh(name,verts,fs,m);o.location=xyz
 for p in o.data.polygons[2:]:p.use_smooth=True
 return o
def tube(name,pts,r,m):
 c=bpy.data.curves.new(name,'CURVE');c.dimensions='3D';c.bevel_depth=r;c.bevel_resolution=2;c.resolution_u=1
 s=c.splines.new('POLY');s.points.add(len(pts)-1)
 for v,p in zip(s.points,pts):v.co=(*p,1)
 o=bpy.data.objects.new(name,c);sc.collection.objects.link(o);c.materials.append(m);assets.append(o);return o
def label(name,x,y,z,size,text,m=letter):
 d=bpy.data.curves.new(name,'FONT');d.body=text;d.size=size;d.align_x='CENTER';d.align_y='CENTER';d.extrude=.00006;d.resolution_u=4
 o=bpy.data.objects.new(name,d);o.location=(x,y,z);sc.collection.objects.link(o);d.materials.append(m);assets.append(o);return o
def screw(x,y,z):
 ring('Hex socket head',(x,y,z),[(0,.0029),(.0008,.0029),(.0011,.00255)],trim,24)
 ring('Hex dark recess',(x,y,z+.00112),[(0,.00135),(.00014,.00135)],black,6)
# Real-scale 0.73 m housing and removable key chassis.
cube('Sheet metal base',(0,0,.021),(.692,.304,.012),metal,.006)
cube('Rear jack panel',(0,.147,.049),(.69,.010,.063),metal,.003)
cube('Front rolled lip',(0,-.150,.038),(.69,.007,.042),metal,.003)
for x in [-.354,.354]:
 cube('Sapele side cheek',(x,0,.051),(.020,.314,.083),walnut,.005)
 for y in [-.12,.12]:
  ring('Rubber foot',(x*.87,y,.005),[(0,.011),(.002,.014),(.009,.014)],dark)
cube('Key lever tray',(0,-.038,.035),(.686,.20,.008),black,.002)
cube('Control deck',(0,.082,.071),(.686,.127,.012),metal,.004)
cube('Printed key matrix',(0,-.052,.042),(.673,.145,.0022),pcb,.001)
for y in [-.105,-.093,-.078,-.065,-.053]:
 cube('Copper matrix bus',(0,y,.04314),(.662,.00036,.00012),copper,0)
pitch=.0235
natural=[0,2,4,5,7,9,11]
left=-.257
zbase=.045
centres={}
for i in range(22):
 pos=i%7;note=48+12*(i//7)+natural[pos];x=left+(i+.5)*pitch;yfront=-.144
 lo=x-pitch*.477;hi=x+pitch*.477
 notchL=.0063 if i and pos in [1,2,4,5,6] else 0
 notchR=.0063 if i!=21 and pos in [0,1,3,4,5] else 0
 loop=[(lo,yfront),(hi,yfront),(hi,-.058),(hi-notchR,-.058),(hi-notchR,.027),(lo+notchL,.027),(lo+notchL,-.058),(lo,-.058)]
 o=poly(f'Key {note:03} natural',loop,zbase,.067,white,.0011)
 centres[note]=[x,-.103]
 if pos in (0,1,3,4,5) and i<21:
  k=x+pitch*.50
  loop=[(k-.0062,-.055),(k+.0062,-.055),(k+.0065,.027),(k-.0065,.027)]
  p=poly(f'Key {note+1:03} sharp',loop,.0665,.079,black,.0009)
  cube('Black key front bevel cap',(k,-.0545,.072),(.011,.0018,.006),black,.0007)
  centres[note+1]=[k,-.010]
# Each note has a lever, pivot bushing, return spring and individual contact pad.
for j,note in enumerate(sorted(centres)):
 x=(-.252+j*(.504/36))
 cube('Stamped key tail',(x,.010,.044),(.008,.05,.0032),trim,.0005)
 ring('Key pivot bush',(x,.019,.045),[(0,.003),(.0035,.003)],dark,20)
 ring('Key contact pad',(x,-.070,.0435),[(0,.0035),(.0008,.0035)],copper,24)
 pts=[]
 for i in range(49):
  a=i/48*2*pi*5;pts.append((x+.0022*cos(a),-.010+.0022*sin(a),.041+.012*i/48))
 tube('Helical key spring',pts,.00037,trim)
for s in [-1,1]:cube('End filler plate',(s*.300,-.061,.060),(.084,.170,.011),metal,.003)
# Ribbed rubber knob profiles with sixteen real moulded lobes and pointer inlay.
def knob(name,x,y,z,r=.0091):
 ring('Encoder skirt',(x,y,z),[(0,r*1.11),(.0013,r*1.13),(.0020,r*1.02)],trim)
 N=72;verts=[]
 for h,scale in [(0,.93),(.002,1.0),(.012,1.0),(.015,.82)]:
  for i in range(N):
   a=2*pi*i/N;rad=r*scale*(1+.055*cos(18*a));verts.append((rad*cos(a),rad*sin(a),h+.001))
 faces=[tuple(reversed(range(N))),tuple(range(3*N,4*N))]+[(j*N+i,j*N+(i+1)%N,(j+1)*N+(i+1)%N,(j+1)*N+i) for j in range(3) for i in range(N)]
 k=mesh('Rotary | '+name,verts,faces,black);k.location=(x,y,z)
 angle=.4+3.9*((round((x+1)*276)+round(y*119))%31)/31
 pts=[(x+math.cos(angle)*r*t,y+math.sin(angle)*r*t,z+.01615) for t in [.12,.72]]
 tube('Pointer | '+name,pts,.00052,rose)
 for i in range(11):
  a=(-2.24+i*.448);r1=r+.002;r2=r+.0035
  tube('Scale graduation',[(x+sin(a)*r1,y+cos(a)*r1,z+.0003),(x+sin(a)*r2,y+cos(a)*r2,z+.0003)],.00028,letter)
z=.0771
sections=[('OSC A',[-.285,-.253,-.221],['shape','range','fine']),('OSC B',[-.174,-.142,-.110],['shape','range','detune']),('FILTER',[.049,.081,.113],['cutoff','res','drive']),('OUTPUT',[.244,.276,.308],['level','pan','phones'])]
for head,xs,labs in sections:
 label('Section | '+head,sum(xs)/3,.130,z+.0002,.0062,head)
 for x,lab in zip(xs,labs):
  knob(lab,x,.092,z);label('Control | '+lab,x,.0683,z+.00035,.0045,lab.upper())
 for x,lab in zip(xs,['1','2','3']):
  cube('Illuminated switch body',(x,.043,z+.0029),(.014,.009,.0055),black,.0012)
  cube('Switch indicator',(x,.044,z+.0059),(.008,.0016,.00045),led,.0003)
for x in [-.205,-.094,.133,.225]:
 cube('Silkscreen divider',(x,.0775,z+.00016),(.00045,.085,.00022),letter,0)
cube('OLED bevel',( -.017,.087,z+.0015),(.076,.042,.0038),black,.002)
cube('OLED lens',( -.017,.087,z+.00362),(.068,.035,.0005),glass,.0016)
label('Patch title',-.017,.092,z+.004,.008,'01  TIDE',led)
tube('Oscilloscope trace',[(-.046+i*.00057,.080+.004*sin(i*.22)+.0022*sin(i*.44),z+.004) for i in range(100)],.00047,led)
label('Instrument signature',-.017,.044,z+.0003,.008,'SPLOT  /  37',rose)
label('Envelopes',.180,.130,z+.00025,.0055,'ENVELOPE')
for i,ch in enumerate('ADSR'):
 x=.149+i*.020
 cube('Fader slot',(x,.084,z+.0004),(.0040,.059,.0007),black,.0015)
 y=.065+[.012,.034,.018,.002][i]
 cube('Fader cap',(x,y,z+.004),(.013,.008,.007),trim,.0013)
 cube('Fader line',(x,y,z+.0076),(.011,.0009,.0006),rose,.0002)
 label('Fader label',x,.041,z+.00025,.0046,ch)
for x in [-.330,.330]:
 for y in [.029,.134]:screw(x,y,z)
# Rear I/O: stepped jack sleeves, rings, insulated bores and a five-pin MIDI DIN.
for i in range(5):
 x=.290-i*.035;y=.153;zj=.050
 for nm,r,th,ma in [('Signal nut',.0088,.004,trim),('Isolating sleeve',.0059,.0047,black),('Phono socket bore',.0035,.005,copper),('Sleeve aperture',.0028,.0053,black)]:
  c=ring(nm,(x,y,zj),[(0,r),(th,r)],ma,6 if nm=='Signal nut' else 36);c.rotation_euler.x=-pi/2
for x in [-.20,-.14]:
 c=ring('MIDI port trim',(x,.154,.052),[(0,.0105),(.0025,.0105)],trim);c.rotation_euler.x=-pi/2
 c=ring('MIDI inner well',(x,.157,.052),[(0,.008),(.002,.008)],black);c.rotation_euler.x=-pi/2
 for i in range(5):
  a=(i+1)*pi/6;c=ring('DIN 5 contacts',(x+.005*cos(a),.159,.052+.005*sin(a)),[(0,.0009),(.001,.0009)],copper,12);c.rotation_euler.x=-pi/2
# Two performance wheels with rubber fluting and an inset pivot.
for j,x in enumerate([-.323,-.286]):
 cube('Wheel surround',(x,-.085,.067),(.026,.062,.006),black,.004)
 pts=[]
 for n in range(18):
  v=n/17;yy=-.105+v*.042;zz=.069+.012*sin(pi*v)
  tube('Wheel | rib',[(x-.0065,yy,zz),(x+.0065,yy,zz)],.00167,trim if j==0 else rose)
for i in range(11):
 cube('Back convection vent',(i*.012-.057,.128,z+.0004),(.008,.0017,.0006),black,.0006)
bpy.ops.object.select_all(action='DESELECT')
for o in assets:o.select_set(True)
bpy.context.view_layer.objects.active=assets[0]
bpy.ops.object.convert(target='MESH')
bpy.ops.export_scene.gltf(filepath=str(OUT/'splot-37.glb'),export_format='GLB',use_selection=True,export_apply=True,export_yup=True)
sc.render.engine='CYCLES';sc.cycles.use_denoising=False;sc.cycles.samples=48;sc.cycles.max_bounces=4
sc.world=bpy.data.worlds.new('Pewter studio');sc.world.use_nodes=True;sc.world.node_tree.nodes['Background'].inputs['Color'].default_value=(.19,.213,.21,1);sc.world.node_tree.nodes['Background'].inputs['Strength'].default_value=.45
def area(name,pos,power,size,target):
 data=bpy.data.lights.new(name,'AREA');data.energy=power;data.shape='DISK';data.size=size
 o=bpy.data.objects.new(name,data);sc.collection.objects.link(o);o.location=pos;o.rotation_euler=(Vector(target)-o.location).to_track_quat('-Z','Y').to_euler()
area('Softbox 1',(-.5,-.5,.9),37,.62,(0,0,.05));area('Softbox 2',(.54,.38,.6),28,.64,(0,0,.04));area('White card',(.38,-.55,.32),10,.40,(0,0,.06));area('Underside bounce',(0,-.26,-.44),10,.52,(0,0,0))
bpy.ops.object.camera_add();cam=bpy.context.object;sc.camera=cam;cam.data.type='ORTHO';cam.data.ortho_scale=.85
cam.location=(.42,-.90,.68);cam.rotation_euler=(Vector((0,0,.05))-cam.location).to_track_quat('-Z','Y').to_euler()
sc.render.resolution_x=1000;sc.render.resolution_y=700;sc.render.resolution_percentage=100;sc.render.image_settings.file_format='PNG';sc.render.film_transparent=False
bpy.ops.file.pack_all();bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'splot-37.blend'),compress=True)
(OUT/'geometry.json').write_text(json.dumps(dict(id='splot-37',objects=len(assets),note_centres=centres,range='C3-C6',sha256=hashlib.sha256((OUT/'splot-37.glb').read_bytes()).hexdigest()),indent=2)+'\n')
