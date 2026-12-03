# SPDX-License-Identifier: GPL-3.0-or-later
"""Fit a root-to-tip fibre groom to the anatomical scalp and bake reusable skinned game meshes."""
import bpy,json,sys,random,math
import numpy as np
from pathlib import Path
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from math import sin,cos,pi,sqrt
here=Path(__file__).resolve().parent
role=sys.argv[-1];curly=role=='coastal-sound-engineer'
inputs=here/'baseline' if (here/'baseline').is_dir() else here.parent/'stage'
archive=inputs/'models'/role
out=here/'candidate'/'models'/role;out.mkdir(exist_ok=True,parents=True)
bpy.ops.wm.open_mainfile(filepath=str(archive/(role+'.blend')))
bpy.context.preferences.filepaths.save_version=0
arm=next(o for o in bpy.context.scene.objects if o.type=='ARMATURE')
body=next(o for o in bpy.context.scene.objects if o.name=='Human_game')
oldhair=next(o for o in bpy.context.scene.objects if o.type=='MESH' and any(x in o.name for x in ['afro01','short03']))
bpy.data.objects.remove(oldhair,do_unlink=True)
def image(filename,noncolor=False):
 im=bpy.data.images.load(str(here/'textures'/filename),check_existing=True)
 im.colorspace_settings.name='Non-Color' if noncolor else 'sRGB';im.pack();return im
for material in bpy.data.materials:
 if not material.node_tree or not material.users:continue
 nodes=material.node_tree.nodes;links=material.node_tree.links
 p=next((o for o in nodes if o.type=='BSDF_PRINCIPLED'),None)
 if not p:continue
 if material.name.endswith('.body'):
  nodes['DiffuseTexture'].image=image(role+'-albedo.jpg')
  if 'AlphaMapTexture' in nodes:nodes.remove(nodes['AlphaMapTexture'])
  for ch in ('roughness','normal'):
   t=nodes.new('ShaderNodeTexImage');t.image=image(role+'-'+ch+'.png',True)
   if ch=='normal':
    normal=nodes.new('ShaderNodeNormalMap');normal.inputs['Strength'].default_value=.52;links.new(t.outputs['Color'],normal.inputs['Color']);links.new(normal.outputs['Normal'],p.inputs['Normal'])
   else:links.new(t.outputs['Color'],p.inputs['Roughness'])
  p.inputs['Subsurface Weight'].default_value=.10;p.inputs['Subsurface Scale'].default_value=.002
  p.inputs['Specular IOR Level'].default_value=.31
 if 'high-poly' in material.name:
  p.inputs['Roughness'].default_value=.21;p.inputs['Specular IOR Level'].default_value=.43;p.inputs['IOR'].default_value=1.376
 if 'eyebrow' in material.name or 'eyelashes' in material.name:
  p.inputs['Roughness'].default_value=.72;p.inputs['Specular IOR Level'].default_value=.20
def lin(v):
 v=v/255;return v/12.92 if v<.04045 else ((v+.055)/1.055)**2.4
def hairmat(name,colour,rough):
 m=bpy.data.materials.new(name);m.use_nodes=True;n=m.node_tree.nodes['Principled BSDF']
 rgb=(*[lin(c) for c in colour],1.0);m.diffuse_color=rgb;n.inputs['Base Color'].default_value=rgb
 n.inputs['Roughness'].default_value=rough;n.inputs['Specular IOR Level'].default_value=.30;n.inputs['IOR'].default_value=1.48
 return m
palette=[((28,20,18),.62),((46,31,27),.53),((59,41,33),.51),((37,27,22),.55)] if curly else [((38,28,24),.58),((58,40,32),.49),((74,53,43),.52),((85,73,63),.62)]
mats=[hairmat('Hair / root' if i==0 else 'Hair / fibre '+str(i),col,r) for i,(col,r) in enumerate(palette)]
root_shader=mats[0].node_tree.nodes['Principled BSDF'];root_shader.inputs['Roughness'].default_value=.84;root_shader.inputs['Specular IOR Level'].default_value=.19
bv=BVHTree.FromPolygons([body.matrix_world@v.co for v in body.data.vertices],[p.vertices[:] for p in body.data.polygons])
center=Vector((0,-.035,1.458 if curly else 1.620));rng=random.Random(377159 if curly else 8773)
radius=Vector((.085 if curly else .088,.097 if curly else .104,.118 if curly else .116))
def hairline(ph):
 front=(1+cos(ph))*.5
 base = 2.11-.99*front**1.8-.085*(sin(ph)**8)+.055*cos(2*ph+.35)
 if curly: return base+.040*sin(6*ph+.5)+.012*sin(17*ph)
 return base-.16*front*(abs(sin(1.8*ph))**1.5)+.065*sin(ph+.30)*front+.022*sin(5*ph+.30)
def baseline(d):
 return 1/sqrt(sum((d[i]/radius[i])**2 for i in range(3)))
def harmonics(d):
 x,y,z=d;return [1,x,y,z,x*y,x*z,y*z,x*x-y*y,3*z*z-1]
# A low-frequency least-squares fit bridges missing scalp polygons below the old cards.
# Direct per-strand ray hits at boundaries made implausible furrows in the first groom.
rows=[];offsets=[]
for i in range(64):
 ph=2*pi*i/64
 for j in range(1,27):
  t=hairline(ph)*j/26;d=Vector((sin(t)*sin(ph),-sin(t)*cos(ph),cos(t)))
  hit,_,_,_=bv.ray_cast(center+d*.2,-d,.17)
  if hit is not None:
   delta=(hit-center).dot(d)-baseline(d)
   if abs(delta)<.018:rows.append(harmonics(d));offsets.append(delta)
coef=np.linalg.lstsq(rows,offsets,rcond=None)[0]
def sample(ph,t):
 d=Vector((sin(t)*sin(ph),-sin(t)*cos(ph),cos(t)))
 radial=baseline(d)+max(-.008,min(.008,sum(a*b for a,b in zip(harmonics(d),coef))))
 # Hair body fullness tapers to nothing at the individually fitted hairline.
 smooth=max(0,min(1,(hairline(ph)-t)/.26));smooth=smooth*smooth*(3-2*smooth)
 fullness=(.012+.006*(.5+.5*sin(ph*2+.4)*sin(t)) if curly else .004+.010*(1+cos(t))*.5)*smooth
 if curly:fullness+=smooth*(.0018*sin(19*ph+17*t)*sin(t)+.0018*sin(29*t+6*sin(ph))*sin(t))
 return center+d*(radial+fullness+.00045),d
P=144;R=55;V=[];F=[];MI=[]
def idx(r,c):return 1+(r-1)*P+(c%P)
q,_=sample(0,0);V.append(q[:])
for r in range(1,R+1):
 for i in range(P):
  ph=2*pi*i/P;t=hairline(ph)*r/R-.035*(r/R)**8;q,_=sample(ph,t);V.append(q[:])
  if r==1:F.append((0,idx(r,i),idx(r,i+1)))
  else:F.append((idx(r-1,i),idx(r,i),idx(r,i+1),idx(r-1,i+1)))
  MI.append(0)
def build(name):
 mesh=bpy.data.meshes.new(name);mesh.from_pydata(V,[],F);mesh.materials.clear()
 for col in mats:mesh.materials.append(col)
 mesh.polygons.foreach_set('material_index',MI);mesh.polygons.foreach_set('use_smooth',[True]*len(F));mesh.update()
 ob=bpy.data.objects.new(name,mesh);bpy.context.scene.collection.objects.link(ob)
 world=ob.matrix_world.copy();ob.parent=arm;ob.matrix_world=world
 weight=ob.vertex_groups.new(name='head');weight.add(list(range(len(V))),1,'REPLACE')
 mod=ob.modifiers.new('Bind to head','ARMATURE');mod.object=arm
 return ob
scalp=build('Groom • fitted opaque roots');V=[];F=[];MI=[]
# The guides sit on a raycast, regularised scalp. Interpolate the lattice for repeatable nearby fibres.
from functools import lru_cache
@lru_cache(None)
def node(i,j):
 ph=2*pi*(i%P)/P;t=hairline(ph)*max(0,min(R,j))/R
 return sample(ph,t)[0]
def track(ph,t):
 a=ph%(2*pi)*P/(2*pi);i=int(a);b=max(0,min(R-.00001,t/hairline(ph)*R));j=int(b)
 u=a-i;v=b-j
 p=node(i,j).lerp(node(i+1,j),u).lerp(node(i,j+1).lerp(node(i+1,j+1),u),v)
 extension=min(.135,max(0,t-hairline(ph)))
 if extension:
  edge0=node(i,R-1).lerp(node(i+1,R-1),u);edge1=node(i,R).lerp(node(i+1,R),u)
  p+=(edge1-edge0)*(extension*R/hairline(ph))
 d=(p-center).normalized();return p,d
def strand(points,base_rad,material):
 start=len(V);ref=None
 for i,q in enumerate(points):
  tangent=(points[min(i+1,len(points)-1)]-points[max(i-1,0)]).normalized()
  if ref is None or abs(tangent.dot(ref))>.94:ref=Vector((0,.90,.32)) if abs(tangent.y)<.88 else Vector((1,0,0))
  a=tangent.cross(ref).normalized();b=tangent.cross(a);ref=b
  width=base_rad*(.97-.88*(i/(len(points)-1))**1.4)
  for k in range(3):
   ang=k*(2*pi/3)
   V.append((q+width*(a*cos(ang)+b*sin(ang)))[:])
  if i:
   j=start+(i-1)*3
   for k in range(3):
    kk=(k+1)%3;F.append((j+k,j+kk,j+3+kk,j+3+k));MI.append(material)
guides=5500 if curly else 6400
for guide in range(guides):
 ph=rng.random()*2*pi;tmax=hairline(ph)
 t=math.acos(1-rng.random()*(1-cos(tmax)))
 drift=rng.uniform(-1,1);phase=rng.uniform(0,2*pi);width=rng.uniform(.00016,.00029)
 material=rng.choices((0,1,2,3),(.19,.48,.22,.11) if curly else (.20,.48,.28,.04))[0]
 pts=[]
 if curly:
  steps=17;coil=rng.uniform(.0017,.0034);spirals=rng.uniform(1.1,1.95);strand_rise=rng.uniform(.004,.0093)
  for j in range(steps+1):
   f=j/steps;p,n=track(ph+f*.075*drift,t+.10*f)
   az=Vector((cos(ph),sin(ph),0));b=n.cross(az).normalized()
   aperture=(.45+.55*sin(pi*f*.8))*coil;ang=phase+spirals*2*pi*f
   pts.append(p+n*(-.0005+strand_rise*sin(pi*f*.70))+aperture*(az*cos(ang)+b*sin(ang)))
 else:
  steps=11
  # Brushed side part with a shorter nape and softly irregular outer tips.
  length=rng.uniform(.20,.43)*(1.03-.28*t/tmax);slide=rng.uniform(.16,.34)
  length=min(length,max(.025,tmax-t+rng.uniform(-.015,.090)))
  for j in range(steps+1):
   f=j/steps;phi=ph-f*slide*(1.08-.39*t/tmax)+.017*sin(f*pi+phase)*f
   p,n=track(phi,t+f*length)
   pts.append(p+n*(-.0004+.0031*sin(pi*f)+.00080*f*(drift+.4)))
 strand(pts,width,material)
fibres=build('Groom • '+str(guides)+(' coiled fibres' if curly else ' swept fibres'));fibres['guides']=guides
for o in (scalp,fibres):o['provenance']='Original WORLDIFACT groom fitted using CC0 MakeHuman anatomy'
# Original model already contains only deliverable meshes and armature. Selection keeps draft lights/cameras out.
bpy.ops.object.select_all(action='DESELECT')
for o in bpy.context.scene.objects:
 if o.type in ('MESH','ARMATURE'):o.select_set(True)
bpy.context.view_layer.objects.active=arm
bpy.ops.wm.save_as_mainfile(filepath=str(out/(role+'.blend')),compress=True)
bpy.ops.export_scene.gltf(filepath=str(out/(role+'.glb')),export_format='GLB',use_selection=True,export_apply=True,export_yup=True,export_rest_position_armature=False,export_current_frame=True)
print('NEW_GROOM',role,guides,len(F))
