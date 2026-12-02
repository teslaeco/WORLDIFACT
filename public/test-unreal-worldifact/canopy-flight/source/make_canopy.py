"""Build the original visual flight asset, in metres, for Blender and glTF."""
from pathlib import Path
from math import sin, cos, sqrt, pi
import json
import bpy
from mathutils import Vector

BASE=Path(__file__).resolve().parents[1]
OUT=BASE/'models'/'ram-air-canopy'
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version=0
sc=bpy.context.scene
sc.unit_settings.system='METRIC'
N=42
def linear(v):
    v=v/255;return v/12.92 if v<.04045 else ((v+.055)/1.055)**2.4
def mat(name,rgb,rough=.6,metal=0.0,weave=False):
    m=bpy.data.materials.new(name);m.diffuse_color=(*[linear(c) for c in rgb],1)
    m.use_nodes=True;n=m.node_tree.nodes;links=m.node_tree.links;p=n.get('Principled BSDF')
    p.inputs['Base Color'].default_value=m.diffuse_color;p.inputs['Roughness'].default_value=rough;p.inputs['Metallic'].default_value=metal
    if weave:
        for channel in ('normal','roughness'):
            im=bpy.data.images.load(str(OUT/'textures'/('nylon-'+channel+'.png')),check_existing=True)
            im.colorspace_settings.name='Non-Color';im.pack()
            t=n.new('ShaderNodeTexImage');t.image=im;t.label='32 mm periodic ripstop'
            if channel=='roughness':links.new(t.outputs['Color'],p.inputs['Roughness'])
            else:
                normal=n.new('ShaderNodeNormalMap');normal.inputs['Strength'].default_value=.58
                links.new(t.outputs['Color'],normal.inputs['Color']);links.new(normal.outputs['Normal'],p.inputs['Normal'])
    return m
fabric=[mat('Ivory ripstop nylon', (237,219,180),weave=True),mat('Grenadine leading edge',(129,38,54),weave=True),
        mat('Sunlit cream cells',(243,229,201),weave=True),mat('Deep carmine tip',(91,29,48),weave=True),
        mat('Pale internal ribs',(215,197,157),weave=True)]
binding=mat('Cell seam | braided binding',(190,158,116)); stitch=mat('Double-needle thread',(245,229,197))
tape=mat('Load patch | amber woven nylon',(199,145,78),weave=True)
matlines=[mat(n,c) for n,c in [('A lines | ochre',(209,159,69)),('B lines | moss',(136,153,110)),('C lines | pearl',(217,210,179)),('Brake lines | coral',(190,87,70))]]
webbing=mat('Woven graphite riser straps',(47,48,48)); alloy=mat('Brushed aluminium links',(182,186,185),.27,.84)
keepers=mat('Carabiner gate sleeves',(169,99,67),.32,.59)

class Mesh:
    def __init__(self):
        self.v=[];self.uv=[];self.f=[];self.mi=[]
    def vertex(self,v,uv=(0,0)):
        self.v.append(v);self.uv.append(uv);return len(self.v)-1
    def face(self,indices,mi=0):
        self.f.append(indices);self.mi.append(mi)
    def finish(self,name,mats):
        me=bpy.data.meshes.new(name);me.from_pydata(self.v,[],self.f)
        for m in mats:me.materials.append(m)
        me.polygons.foreach_set('material_index',self.mi)
        me.polygons.foreach_set('use_smooth',[True]*len(me.polygons))
        uv=me.uv_layers.new(name='Physical mapping')
        uv.data.foreach_set('uv',[a for loop in me.loops for a in self.uv[loop.vertex_index]])
        me.update();o=bpy.data.objects.new(name,me);sc.collection.objects.link(o);return o
def tube(mesh,points,radius,sides=6,material=0,closed=False):
    pts=[Vector(p) for p in points]
    if closed:pts.append(pts[0])
    start=len(mesh.v);distance=0
    for i,p in enumerate(pts):
        if i:distance+=(p-pts[i-1]).length
        d=(pts[min(i+1,len(pts)-1)]-pts[max(i-1,0)]).normalized()
        axis=Vector((0,1,0)) if abs(d.y)<.86 else Vector((1,0,0))
        h=d.cross(axis).normalized();v=d.cross(h)
        for k in range(sides):
            angle=2*pi*k/sides;mesh.vertex(tuple(p+radius*(h*cos(angle)+v*sin(angle))),(k/sides,distance/.032))
        if i:
            j=start+(i-1)*sides
            for k in range(sides):k2=(k+1)%sides;mesh.face((j+k,j+k2,j+sides+k2,j+sides+k),material)

def shape(u,t,top=True,inflate=0):
    a=abs(u);chord=2.68-1.13*a*a-.53*a**6
    y=.93-1.03*a**2-chord*t
    thick=5*.157*(.2969*sqrt(t)-.126*t-.3516*t*t+.2843*t**3-.1036*t**4)
    camber=.055*sin(pi*t)+.015*(1-t)
    balloon=inflate*(.022 if top else -.014)*(sin(pi*t)**.62)
    z=7.05-1.78*a**2.45+chord*(camber+(thick if top else -thick)+balloon)
    return (u*5.62,y,z)
def uv(p):return (p[0]/.032,p[1]/.032)
def ease(t):return .5-.5*cos(pi*t)
def paint(cell,t,inside):
    edge=abs((cell+.5)*2/N-1)
    if t<.115+.027*(1-edge):return 3 if edge>.88 else 1
    if edge>.89:return 3 if t>.43 or inside else 1
    if .73<edge<.88 and abs(t-(.54+(edge-.73)*1.8))<.023:return 1
    return 2 if cell%6 in (2,3) else 0

skins,ribs,seams,threads,patches,lines,riser,hardware= [Mesh() for _ in range(8)]
ribs_count=0; vents_count=0; stitch_count=0
for c in range(N):
    for top in (True,False):
        across,along=9,48;first=.007 if top else .048;matrix=[]
        for j in range(across+1):
            u=-1+2*(c+j/across)/N;row=[]
            for k in range(along+1):
                t=first+(1-first)*ease(k/along);p=shape(u,t,top,sin(pi*j/across)**.72)
                row.append(skins.vertex(p,uv(p)))
            matrix.append(row)
        for j in range(across):
            for k in range(along):
                t=first+(1-first)*ease((k+.5)/along)
                ids=(matrix[j][k],matrix[j][k+1],matrix[j+1][k+1],matrix[j+1][k])
                skins.face(ids if top else ids[::-1],paint(c,t,not top))
for r in range(N+1):
    u=-1+2*r/N
    # Windows connect adjacent cells. Each polygon band spans from the actual
    # aerofoil envelope to a continuous elliptical hole boundary.
    for segment,(left,right) in enumerate(((.008,.28),(.28,.57),(.57,.82),(.82,1.0))):
        solid=r in (0,N) or segment==3
        K=24
        for k in range(K):
            tt=[left+(right-left)*ease(i/K) for i in (k,k+1)]
            a=[];b=[]
            for t in tt:
                lo=shape(u,t,False);hi=shape(u,t,True);mid=(lo[2]+hi[2])/2
                frac=(t-(left+right)*.5)/((right-left)*.5)
                hole=.27*(hi[2]-lo[2])*sqrt(max(0,1-(frac/.72)**2)) if not solid else 0
                row=[]
                for ht in (lo[2],mid-hole,mid+hole,hi[2]):
                    row.append(ribs.vertex((lo[0],lo[1],ht),(lo[1]/.032,ht/.032)))
                (a if not a else b).extend(row)
            if segment==3 and k==K-1:
                ribs.face((a[0],b[0],a[1]));ribs.face((a[2],b[2],a[3]))
            else:
                ribs.face((a[0],b[0],b[1],a[1]));ribs.face((a[2],b[2],b[3],a[3]))
        if not solid:vents_count+=1
    ribs_count+=1
    for top in (True,False):
        first=.007 if top else .048
        path=[shape(u,first+(1-first)*ease(k/52),top) for k in range(53)]
        tube(seams,path,.0026,5)
        # Visible short lockstitch sections, staggered along each rib.
        for k in range(1,99,2):
            p=[]
            for phase in (k,k+.44):
                x,y,z=shape(u,first+(1-first)*phase/100,top)
                p.append((x+.005,y,z+(.0022 if top else -.0022)))
            tube(threads,p,.00078,4);stitch_count+=1
for top,t in ((True,.007),(False,.048),(True,.998)):
    tube(seams,[shape(-1+2*j/(N*8),t,top,abs(sin(pi*j/8))**.72) for j in range(N*8+1)],.0048,7)
# Riser straps and branch tree. Pilot is already seated at its calibrated origin.
anchor_measurements=[];line_groups=0;tips=0
for sign in (-1,1):
    clip=Vector((sign*.215,.075,1.20));wrist=Vector((sign*.3196,.437,1.3204))
    anchor_measurements.append({'side':sign,'riser_base_blender_m':list(clip),'brake_hand_blender_m':list(wrist)})
    loop=[clip+Vector((.035*cos(k*2*pi/32),.008*sin(k*2*pi/32),.057*sin(k*2*pi/32)+.034)) for k in range(32)]
    tube(hardware,loop,.0062,10,0,True)
    tube(hardware,[clip+Vector((.028,0,.00)),clip+Vector((.028,0,.055))],.007,10,1)
    ring=wrist+Vector((0,.015,.04))
    grip=[ring+Vector((.034*cos(k*2*pi/32),.012*cos(k*2*pi/32),.043*sin(k*2*pi/32))) for k in range(32)]
    tube(riser,grip,.006,8,closed=True)
    for col,t in enumerate((.16,.39,.66,.94)):
        bottom=clip+Vector((sign*col*.008,(1-col)*.013,.07))
        top=clip+Vector((sign*(.034+col*.014),.066-col*.058,.43+.012*col)) if col<3 else ring+Vector((0,0,.04))
        if col<3:
            v=top-bottom
            # A tape has two separate woven faces and narrow edges.
            widths=[(-.011,-.0015),(.011,-.0015),(.011,.0015),(-.011,.0015)]
            ids=[]
            for k in range(9):
                p=bottom+v*k/8
                ids.append([riser.vertex((p.x+xx,p.y+yy,p.z),(i/4,k/8)) for i,(xx,yy) in enumerate(widths)])
            for k in range(8):
                for i in range(4):riser.face((ids[k][i],ids[k][(i+1)%4],ids[k+1][(i+1)%4],ids[k+1][i]))
            maillon=[top+Vector((.016*cos(k*2*pi/24),0,.023*sin(k*2*pi/24))) for k in range(24)]
            tube(hardware,maillon,.0032,8,0,True)
        for branch in range(3):
            center=(branch+.53)/3
            fork=Vector((sign*(.30+center*2.9),.28-t*1.14,3.78-.32*center))
            tube(lines,[top,(top+fork)/2+Vector((0,-.015,0)),fork],.0027,7,col);line_groups+=1
            for pair in range(2):
                middle=Vector((sign*((branch*2+pair+.5)*.66+.39),.52-t*1.62,4.83-.60*center))
                tube(lines,[fork,middle],.0021,6,col)
                for end in range(2):
                    # Seams are integer rib locations, not arbitrary positions on cloth.
                    rib=round(1+(branch*4+pair*2+end)*19/11)
                    uu=sign*rib/(N/2)
                    p=Vector(shape(uu,t,False))
                    lug=p+Vector((0,0,-.028))
                    tube(lines,[middle,lug],.00155,6,col);tips+=1
                    tube(seams,[p+Vector((-.01,0,0)),lug,p+Vector((.01,0,0))],.0032,6)
                    patch=[shape(uu+du,t+dt,False) for du,dt in ((-.012,-.012),(0,-.032),(.012,-.012),(.012,.004),(0,.031),(-.012,.004))]
                    patch_ids=[patches.vertex((x,y,z-.0015),uv((x,y,z))) for x,y,z in patch]
                    for i in range(1,len(patch_ids)-1):patches.face((patch_ids[0],patch_ids[i],patch_ids[i+1]))
models=[skins.finish('01 | Forty-two pressurised fabric cells',fabric),ribs.finish('02 | Cross-vented full-depth ribs',[fabric[4]]),
        seams.finish('03 | Intake hems, rib seams and attachment loops',[binding]),threads.finish('04 | Double-needle lockstitch',[stitch]),
        patches.finish('05 | Load spreading reinforcement patches',[tape]),lines.finish('06 | Four colour-coded line cascades',matlines),
        riser.finish('07 | Woven riser straps and hand loops',[webbing]),hardware.finish('08 | Harness carabiners, gates and maillons',[alloy,keepers])]
for m in [*fabric,binding,tape,webbing]:m.use_backface_culling=False
for ob in models:ob['units']='metres'
sc['design']='WORLDIFACT original visual wing. No flight or manufacturing certification.'
sc['cells']=N;sc['ribs']=ribs_count;sc['crossports']=vents_count
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'ram-air-canopy.blend'),compress=True)
bpy.ops.export_scene.gltf(filepath=str(OUT/'ram-air-canopy.glb'),export_format='GLB',export_yup=True,export_tangents=True,export_extras=True)
stats={'cells':N,'full_depth_ribs':ribs_count,'rib_crossports':vents_count,'suspension_attachment_points':tips,
       'primary_line_groups':line_groups,'individual_lockstitches':stitch_count,'anchors':anchor_measurements}
(BASE/'evidence'/'construction.json').write_text(json.dumps(stats,indent=2))
