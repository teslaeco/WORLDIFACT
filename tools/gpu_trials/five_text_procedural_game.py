"""Five real GLB GAME benchmark meshes from owner-authored text scene briefs.

Reuse the project's trimesh/PBR procedural qualification approach. This is a
non-neural baseline, NEVER an assertion that TRELLIS native text inference,
2K/8K original downloads, customer galleries or MAKE print QA are working.
"""
from __future__ import annotations
import hashlib,json,math,os,random
from pathlib import Path
import numpy as np
import trimesh
from PIL import Image

DEST=Path(os.environ.get('WORLDIFACT_PILOT_OUT','five-scene-game'))
DEST.mkdir(parents=True,exist_ok=True)
COL={'ocean':(17,59,138,255),'earth':(62,138,78,255),'ice':(231,239,248,255),
  'glass':(60,145,222,190),'white':(232,239,244,255),'black':(24,29,40,255),
  'silver':(176,189,200,255),'charcoal':(43,53,59,255),
  'emerald':(23,103,75,255),'wing':(62,123,90,210),
  'amber':(240,152,41,255),'cyan':(14,211,224,255),'led':(19,241,174,255),
  'red':(156,48,67,255),'gold':(226,161,50,255),'blue':(25,83,145,255),
  'pink':(215,92,151,255),'purple':(120,75,162,255),'sand':(221,169,100,255),
  'concrete':(159,145,132,255),'skin':(192,131,100,255)}
def surface(name,color):
    image=Image.new('RGBA',(2,2),COL[color])
    return trimesh.visual.material.PBRMaterial(name=name,baseColorTexture=image,
       metallicFactor=.25 if color in ('silver','gold','blue') else .06,
       roughnessFactor=.55,doubleSided=True)
class Kit:
 def __init__(self,name):
    self.name=name;self.scene=trimesh.Scene();self.names=set();self.materials={}
 def put(self,name,mesh,color='silver'):
    assert name not in self.names and len(mesh.vertices)>0 and len(mesh.faces)>0
    self.names.add(name);mesh=mesh.copy()
    if color not in self.materials:self.materials[color]=surface(color,color)
    uv=np.mod(np.asarray(mesh.vertices)[:,:2]*.13,1.0)
    mesh.visual=trimesh.visual.TextureVisuals(uv=uv,material=self.materials[color])
    self.scene.add_geometry(mesh,geom_name=name,node_name=name)
 def box(self,name,center,extents,color='silver'):
    mesh=trimesh.creation.box(extents=extents);mesh.apply_translation(center);self.put(name,mesh,color)
 def sphere(self,name,center,radius,color='silver',scale=(1,1,1),sub=1):
    mesh=trimesh.creation.icosphere(subdivisions=sub,radius=radius);mesh.apply_scale(scale);mesh.apply_translation(center);self.put(name,mesh,color)
 def cylinder(self,name,point1,point2,radius,color='silver'):
    a=np.asarray(point1,float);b=np.asarray(point2,float);height=float(np.linalg.norm(b-a))
    if height<=0:raise ValueError('zero length')
    mesh=trimesh.creation.cylinder(radius=radius,height=height,sections=12)
    mesh.apply_transform(trimesh.geometry.align_vectors([0,0,1],(b-a)/height))
    mesh.apply_translation((a+b)/2);self.put(name,mesh,color)
 def done(self):
    path=DEST/(self.name+'.glb')
    data=self.scene.export(file_type='glb')
    assert 20<len(data)<=10_000_000
    path.write_bytes(data)
    loaded=trimesh.load(path,force='scene')
    assert len(loaded.geometry)==len(self.names)
    return {'name':self.name,'filename':path.name,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),
            'objects':len(loaded.geometry),'triangles':sum(len(g.faces) for g in loaded.geometry.values()),
            'geometryReview':'STRUCTURAL_ONLY','provenance':'PROCEDURAL_NON_NEURAL',
            'gameStatus':'EXPERIMENTAL','makeStatus':'NOT_VALIDATED','printReady':False}
def land(i):
    # Simplified physical relief tiles on a blue globe, explicitly non-satellite.
    u,v=i
    return np.array([math.cos(v)*math.cos(u),math.cos(v)*math.sin(u),math.sin(v)])
def earth():
 s=Kit('01_earth');s.sphere('blue_ocean_globe',(0,0,0),1,'ocean',sub=4)
 randomizer=random.Random(1234)
 for continent,(lon,lat,lonspread,latspread) in enumerate([
   (-.95,.72,.38,.38),(-.85,-.42,.3,.59),(.35,.28,.21,.26),
   (1.0,-.15,.31,.55),(1.95,.64,.75,.42),(2.45,-.75,.27,.22)]):
    # Connected coast-shape strips, 8 slices with undulating widths; not actual GIS boundaries.
    for piece in range(12):
      lon1=lon+(.5-piece/12)*lonspread
      lat1=lat + .13*math.sin(piece*.6)
      point=land((lon1,lat1))*1.012
      s.sphere(f'continental_relief_{continent}_{piece}',point,.10,'earth',scale=(1,.9,.25))
 for k in range(32):
   az=2*math.pi*k/32;point=land((az,.35*math.cos(az*3)))*1.03
   s.sphere(f'cloud_patch_{k}',point,.065,'white',scale=(1,1,.21))
 s.sphere('north_polar_ice',(0,0,.985),.12,'ice')
 s.sphere('south_polar_ice',(0,0,-.985),.12,'ice')
 s.sphere('atmosphere_marker',(0,0,0),1.048,'glass',sub=3)
 return s
def dragon():
 s=Kit('02_dragon')
 s.sphere('body',(0,0,1.35),.76,'emerald',scale=(1.75,.78,.79),sub=3)
 s.sphere('skull',(-1.34,0,2.33),.39,'emerald',scale=(1.2,.75,.8),sub=2)
 s.cylinder('neck',(-.6,0,1.6),(-1.2,0,2.2),.27,'emerald')
 for i in range(9):
   x=1.05+i*.2;s.sphere(f'tail_{i}',(x,0,1.2-i*.09),.32*(1-i/10),'emerald')
 for side in (-1,1):
   name='left' if side==-1 else 'right'
   for forward,x in enumerate((-.72,.7)):
    s.cylinder(f'{name}_leg_{forward}',(x,side*.52,1.2),(x+.24,side*.82,.24),.18,'emerald')
    for toe in range(3):
     s.cylinder(f'{name}_claw_{forward}_{toe}',(x+.1+toe*.08,side*.91,.17),(x-.03+toe*.08,side*1.1,.06),.03,'ice')
   wing=np.array([[-.4,side*.43,1.9],[-.9,side*2.8,3.8],[.75,side*3.4,2.6],[1.4,side*2.15,2.2]])
   s.put(f'{name}_wing_membrane',trimesh.Trimesh(vertices=wing,faces=[[0,1,2],[0,2,3]],process=False),'wing')
   for j,k in enumerate((1,2,3)):s.cylinder(f'{name}_wing_rib_{j}',wing[0],wing[k],.045,'charcoal')
   s.sphere(f'{name}_eye',(-1.56,side*.28,2.39),.08,'amber')
   s.cylinder(f'{name}_horn',(-1.24,side*.2,2.6),(-1.12,side*.55,3.05),.06,'charcoal')
 for i in range(22):s.cylinder(f'back_spike_{i}',(-.7+i*.12,0,1.96-i*.012),(-.74+i*.12,0,2.16-i*.012),.04,'charcoal')
 return s
def piece(kind,x,y,color):
 meshes=[]
 def tube(z,r,h):
  g=trimesh.creation.cylinder(radius=r,height=h,sections=12);g.apply_translation((x,y,z));meshes.append(g)
 tube(.14,.29,.11);tube(.33,.16,.38)
 if kind=='pawn':tube(.59,.12,.12)
 elif kind=='knight':
  g=trimesh.creation.icosphere(subdivisions=1,radius=.21);g.apply_translation((x-.08,y,.6));meshes.append(g)
 elif kind=='rook':tube(.66,.23,.2)
 elif kind=='bishop':tube(.62,.13,.24)
 elif kind=='queen':tube(.65,.18,.26);tube(.82,.06,.11)
 elif kind=='king':tube(.7,.20,.30);tube(.94,.07,.14)
 return trimesh.util.concatenate(meshes)
def chess():
 s=Kit('03_led_chess');s.box('board_base',(0,0,-.13),(8.45,8.45,.27),'black')
 for row in range(8):
  for col in range(8):
   x=col-3.5;y=row-3.5
   s.box(f'square_{row}_{col}',(x,y,.05),(.996,.996,.07),'white' if (row+col)%2==0 else 'black')
   s.box(f'led_ring_{row}_{col}',(x,y,-.03),(1,1,.02),'led')
 back=['rook','knight','bishop','queen','king','bishop','knight','rook']
 for col in range(8):
  for side in ('white','black'):
   backrow=0 if side=='white' else 7;pawnrow=1 if side=='white' else 6
   s.put(f'piece_{side}_{back[col]}_{col}',piece(back[col],col-3.5,backrow-3.5,side),side)
   s.put(f'piece_{side}_pawn_{col}',piece('pawn',col-3.5,pawnrow-3.5,side),side)
 assert len([n for n in s.names if n.startswith('piece_')])==32
 assert len([n for n in s.names if n.startswith('square_')])==64
 return s
def person(s,name,x,y,color):
 s.sphere(f'{name}_head',(x,y,1.61),.15,'skin')
 s.sphere(f'{name}_outfit',(x,y,1.06),.38,color,scale=(.70,.65,1.23))
 for side in (-1,1):
  s.cylinder(f'{name}_leg_{side}',(x+side*.12,y,.79),(x+side*.13,y,.11),.055,'skin')
  s.cylinder(f'{name}_arm_{side}',(x+side*.27,y,1.35),(x+side*.35,y,.9),.06,'skin')
def paris():
 s=Kit('04_paris_runway');s.box('ground',(0,0,-.13),(22,19,.25),'concrete')
 s.box('catwalk',(0,-1,.08),(3.2,14,.15),'white')
 for k in range(5):person(s,f'adult_runway_model_{k}',(-.3 if k%2 else .3),-6+k*2.3,['red','gold','purple','emerald','pink'][k])
 for side in (-1,1):
  for row in range(2):
   for col in range(11):
    x=side*(2.65+row*.55);y=-7+col*1.3
    s.box(f'chair_{side}_{row}_{col}',(x,y,.12),(.4,.5,.24),'charcoal')
    s.sphere(f'spectator_{side}_{row}_{col}',(x,y,.57),.22,'purple',scale=(.75,.75,1.0))
 for k in range(12):
  x=-8 if k%2==0 else 8;y=-7+(k//2)*2.6;h=3+(k%3)*1.3
  s.box(f'facade_{k}',(x,y,h/2),(3,2.2,h),'concrete')
  for j in range(3):s.box(f'window_{k}_{j}',(x-.75+j*.75,y-1.12,1.3),(.45,.04,.6),'glass')
 for side in (-1,1):
  for fore in (-1,1):s.cylinder(f'tower_leg_{side}_{fore}',(side*3,7+fore,0),(0,7,8),.08,'charcoal')
 for height in [2,4,6]:s.box(f'tower_platform_{height}',(0,7,height),(2.5,1.4,.12),'silver')
 s.cylinder('tower_antenna',(0,7,8),(0,7,9.5),.045,'silver')
 return s
def desert():
 s=Kit('05_desert_pv_excavation');n=56;vertices=[];faces=[]
 for row in range(n+1):
  for col in range(n+1):
   x=-28+col;y=-28+row
   trench=abs(x-2*math.sin(y*.07))
   z=.6*math.sin(x*.18)*math.cos(y*.17) - (7.5 if trench<3 else 5.5 if trench<5 else 2.6 if trench<8 else 0)
   vertices.append([x,y,z])
 for row in range(n):
  for col in range(n):
   a=row*(n+1)+col;b=a+n+1
   faces.extend(((a,a+1,b),(a+1,b+1,b)))
 s.put('terrain_excavated_trench',trimesh.Trimesh(vertices=vertices,faces=faces,process=False),'sand')
 for row in range(7):
  for col in range(7):
   x=-25+col*8;y=-25+row*8
   if abs(x-2*math.sin(y*.07))<10:continue
   s.box(f'pv_array_panel_{row}_{col}',(x,y,1.8),(4.5,2.2,.12),'blue')
   s.box(f'pv_array_steel_frame_{row}_{col}',(x,y,1.63),(4.6,2.3,.08),'silver')
   for side in (-1,1):s.cylinder(f'pv_post_{row}_{col}_{side}',(x+side*1.5,y,.15),(x+side*1.5,y,1.6),.09,'charcoal')
 for i,(x,y) in enumerate([(-20,-18),(21,15),(-21,19)]):
  prefix=f'excavator_{i}';s.box(prefix+'_tracks',(x,y,.31),(2.8,1.9,.6),'charcoal')
  s.box(prefix+'_body',(x,y,1.02),(2.1,1.55,.8),'gold')
  s.box(prefix+'_cab',(x-.35,y,1.7),(.9,1.3,.85),'glass')
  a=(x+.55,y,1.3);b=(x+2.7,y,2.8);c=(x+3.8,y,.85)
  s.cylinder(prefix+'_boom',a,b,.18,'gold');s.cylinder(prefix+'_arm',b,c,.14,'gold')
  s.box(prefix+'_bucket',c,(.8,.95,.5),'charcoal')
 for i in range(6):
  x=-25+i*8;s.sphere(f'biomimetic_photovoltaic_leaf_{i}',(x,25,2.5),.8,'blue',scale=(2.1,.9,.13))
  s.cylinder(f'biomimetic_leaf_mast_{i}',(x,25,.1),(x,25,2.4),.08,'silver')
 return s
BRIEFS={
 '01_earth':'Earth sphere with landmass geometry, oceans, clouds and atmosphere',
 '02_dragon':'Four-legged dragon with two wings, body, legs, claws and scales',
 '03_led_chess':'64-square LED chessboard with precisely 32 distinct pieces',
 '04_paris_runway':'Paris runway, adult fashion figures, public seating and landmark',
 '05_desert_pv_excavation':'Navigable desert trench, photovoltaic panels and excavators'}
def build_all():
 manifest={'revision':'worldifact-five-text-procedural-game-v1',
 'source':'WORLDIFACT owner five text briefs #452–456',
 'conditioning':'TEXT-SELECTED PROCEDURAL REFERENCE (not neural text-to-3D)',
 'aiInference':False,'referenceImagesRequired':False,
 'makeStatus':'NOT_VALIDATED','printReady':False,
 'hasOriginal8KTextures':False,'ownerGalleryRegistered':False,
 'models':[]}
 for fn in (earth,dragon,chess,paris,desert):
  scene=fn();metadata=scene.done();metadata['brief']=BRIEFS[scene.name]
  manifest['models'].append(metadata)
 manifest_file=DEST/'manifest.json';manifest_file.write_text(json.dumps(manifest,sort_keys=True,indent=2)+'\n')
 return manifest
if __name__=='__main__':
 summary=build_all()
 print(json.dumps({'status':'FIVE_PROCEDURAL_GLB_CREATED','results':[{
  'name':r['name'],'sha256':r['sha256'],'bytes':r['bytes'],'meshes':r['objects'],'triangles':r['triangles']} for r in summary['models']],
  'neuralInference':False,'r2Published':False,'printReady':False},sort_keys=True))
