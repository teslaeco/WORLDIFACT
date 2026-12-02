"""Authored textile products, metres, Blender Z up, front -Y; no decimation."""
import bpy, math, json, hashlib, sys, numpy as np
from pathlib import Path
from mathutils import Vector
from mathutils.bvhtree import BVHTree
OUT=Path(__file__).resolve().parent
SOURCE=OUT/'textile_materials.blend'
if not SOURCE.exists():SOURCE=OUT.parent/'textile-assets'/'worldifact_textile_factory.blend'
TAU=math.tau
with bpy.data.libraries.load(str(SOURCE),link=False) as (available, loaded):
    loaded.materials=[n for n in available.materials if n.startswith('Wool ')]
wool={m.name:m for m in loaded.materials}
bpy.data.libraries.write(str(OUT/'textile_materials.blend'),set(wool.values()),fake_user=True,compress=True)
def textile(name,source,color):
    m=wool[source].copy();m.name=name;m.diffuse_color=(*color,1)
    p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(*color,1);p.inputs['Sheen Weight'].default_value=.12
    for node in m.node_tree.nodes:
        if node.type=='NORMAL_MAP':node.inputs['Strength'].default_value=.13
    return m
linen=textile('Ivory linen with 1024px fiber maps','Wool ivory',(.51,.46,.36))
sewing=textile('Warm linen sewing thread','Wool ivory',(.31,.27,.20))
upholstery=textile('Deep teal woven upholstery','Wool pine',(.025,.11,.105))
pipingmat=textile('Teal piping cord','Wool pine',(.018,.075,.069))
def mat(name,color,metal=0,rough=.45):
    m=bpy.data.materials.new(name);m.use_nodes=True;m.diffuse_color=(*color,1)
    p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(*color,1);p.inputs['Metallic'].default_value=metal;p.inputs['Roughness'].default_value=rough
    return m
brass=mat('Brushed antique brass',(.43,.285,.10),.85,.30)
wood=mat('Walnut frame',(.095,.038,.016),0,.38)
black=mat('Blackened steel',(.027,.032,.029),.8,.34)
floor_mat=mat('Warm studio floor',(.22,.205,.18),0,.75)
ASSET=[]
def mesh(name,verts,faces,materials,indices=None,uv=None):
    v=np.asarray(verts,dtype=np.float32);f=np.asarray(faces,dtype=np.int32)
    me=bpy.data.meshes.new(name);me.vertices.add(len(v));me.vertices.foreach_set('co',v.ravel());me.loops.add(f.size);me.loops.foreach_set('vertex_index',f.ravel());me.polygons.add(len(f));me.polygons.foreach_set('loop_start',np.arange(len(f),dtype=np.int32)*f.shape[1]);me.polygons.foreach_set('loop_total',np.full(len(f),f.shape[1],dtype=np.int32));me.polygons.foreach_set('use_smooth',np.ones(len(f),dtype=bool))
    if indices is not None:me.polygons.foreach_set('material_index',np.asarray(indices,dtype=np.int32))
    for m in materials:me.materials.append(m)
    me.update()
    if uv is not None:
        layer=me.uv_layers.new(name='Sewn fabric UV');layer.data.foreach_set('uv',np.asarray(uv,dtype=np.float32)[f.ravel()].ravel())
    o=bpy.data.objects.new(name,me);bpy.context.scene.collection.objects.link(o);ASSET.append(o);return o
def tube_batch(name,paths,radius,material,sides=8):
    verts=[];faces=[];uvs=[];offset=0
    for path in paths:
        pts=np.asarray(path,dtype=np.float64)
        if len(pts)<2:continue
        tan=np.gradient(pts,axis=0);tan/=np.maximum(np.linalg.norm(tan,axis=1)[:,None],1e-12)
        u=np.cross(tan,np.array([0,0,1]));bad=np.linalg.norm(u,axis=1)<.01;u[bad]=np.cross(tan[bad],np.array([0,1,0]));u/=np.maximum(np.linalg.norm(u,axis=1)[:,None],1e-12);v=np.cross(tan,u)
        a=np.arange(sides)*TAU/sides;vertices=pts[:,None,:]+radius*(np.cos(a)[None,:,None]*u[:,None,:]+np.sin(a)[None,:,None]*v[:,None,:]);verts.append(vertices.reshape(-1,3))
        base=np.arange(len(pts)*sides).reshape(len(pts),sides)[:-1];nxt=np.roll(base,-1,axis=1);faces.append(np.stack([base,nxt,nxt+sides,base+sides],axis=-1).reshape(-1,4)+offset)
        uu=np.tile(np.arange(sides)/sides,len(pts));vv=np.repeat(np.linspace(0,max(1,np.linalg.norm(np.diff(pts,axis=0),axis=1).sum()*35),len(pts)),sides);uvs.append(np.stack([uu,vv],axis=1));offset+=len(pts)*sides
    return mesh(name,np.concatenate(verts),np.concatenate(faces),[material],uv=np.concatenate(uvs))
def cylinder(name,a,b,radius,material,vertices=64):
    a,b=Vector(a),Vector(b);delta=b-a;bpy.ops.mesh.primitive_cylinder_add(vertices=vertices,radius=radius,depth=delta.length,location=(a+b)/2)
    o=bpy.context.object;o.name=name;o.rotation_euler=delta.to_track_quat('Z','Y').to_euler();o.data.materials.append(material)
    for poly in o.data.polygons:poly.use_smooth=True
    bevel=o.modifiers.new('Machined softened edge','BEVEL');bevel.width=min(.003,radius*.14);bevel.segments=3;ASSET.append(o);return o
def torus(name,center,normal,major,minor,material):
    bpy.ops.mesh.primitive_torus_add(major_radius=major,minor_radius=minor,major_segments=80,minor_segments=12,location=center)
    o=bpy.context.object;o.name=name;o.rotation_euler=Vector(normal).to_track_quat('Z','Y').to_euler();o.data.materials.append(material)
    for poly in o.data.polygons:poly.use_smooth=True
    ASSET.append(o);return o
def eyelet_barrel(name,center,normal):
    n=np.asarray(normal);u=np.cross(n,np.array([0,0,1]));u/=np.linalg.norm(u);v=np.cross(n,u);a=np.arange(128)*TAU/128;radial=np.cos(a)[:,None]*u+np.sin(a)[:,None]*v
    section=[(.0245,-.006),(.0355,-.006),(.0355,.006),(.0245,.006)]
    points=np.stack([np.asarray(center)+radial*r+n*z for r,z in section],axis=1).reshape(-1,3)
    base=np.arange(128*4).reshape(128,4);side=np.roll(base,-1,axis=1);next_base=np.roll(base,-1,axis=0);next_side=np.roll(next_base,-1,axis=1);faces=np.stack([base,next_base,next_side,side],axis=-1).reshape(-1,4)
    o=mesh(name,points,faces,[brass]);b=o.modifiers.new('Rolled metal collar edges','BEVEL');b.width=.0007;b.segments=3
    return o
def box(name,loc,dimensions,material,bevel=.012):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc);o=bpy.context.object;o.name=name;o.scale=dimensions;bpy.ops.object.transform_apply(location=False,rotation=False,scale=True);o.data.materials.append(material)
    m=o.modifiers.new('Rounded manufactured edge','BEVEL');m.width=bevel;m.segments=5;ASSET.append(o);return o
def grid_faces(nx,ny):
    a=np.arange(nx*ny).reshape(ny,nx)[:-1,:-1];return np.stack([a,a+1,a+1+nx,a+nx],axis=-1).reshape(-1,4)
def grid_surface(name,points,material,uv,thickness=0):
    ny,nx,_=points.shape;o=mesh(name,points.reshape(-1,3),grid_faces(nx,ny),[material],uv=uv.reshape(-1,2))
    if thickness:
        mod=o.modifiers.new('Actual fabric thickness','SOLIDIFY');mod.thickness=thickness;mod.offset=0;mod.use_even_offset=True
    return o
def clear_scene():
    global ASSET
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False);ASSET=[]
    for collection in [bpy.data.meshes,bpy.data.cameras,bpy.data.lights]:
        for data in list(collection):
            if data.users==0:collection.remove(data)
def curtain_point(u,v,offset=0):
    u,v=np.broadcast_arrays(np.asarray(u),np.asarray(v));x=(u-.5)*2.30+.026*np.sin(v*4.2)*np.sin(math.pi*u)
    y=.115*np.cos(u*TAU*10)*(.86+.14*v)+.026*v*v*np.sin(u*TAU*3+v*5)+offset
    z=2.58-v*2.48+.012*np.sin(u*TAU*2)*(v**8)
    return np.stack((x,y,z),axis=-1)
def curtain():
    nx,ny=361,481;u,v=np.meshgrid(np.linspace(0,1,nx),np.linspace(0,1,ny));pts=curtain_point(u,v);uv=np.stack((u*5,v*8),axis=-1);faces=grid_faces(nx,ny)
    centers=[(.05+.1*i,.045) for i in range(10)];keep=np.ones(len(faces),dtype=bool)
    uc=u.ravel()[faces].mean(axis=1);vc=v.ravel()[faces].mean(axis=1)
    for a,b in centers:keep &= ((uc-a)*2.3)**2+((vc-b)*2.48)**2>.0305**2
    o=mesh('Continuous pleated curtain with open eyelet holes',pts.reshape(-1,3),faces[keep],[linen],uv=uv.reshape(-1,2));s=o.modifiers.new('Woven cloth thickness 1.4mm','SOLIDIFY');s.thickness=.0014;s.offset=0;s.use_even_offset=True
    # Physical folded hem layers, tucked behind the draped main surface.
    for name,v0,v1 in [('Bottom doubled hem',.967,1),('Header backing tape',0,.08)]:
        rows=49 if name=='Header backing tape' else 25
        a,b=np.meshgrid(np.linspace(0,1,nx),np.linspace(v0,v1,rows));p=curtain_point(a,b,.0025)
        if name=='Header backing tape':
            ff=grid_faces(nx,rows);aa=a.ravel()[ff].mean(axis=1);bb=b.ravel()[ff].mean(axis=1);kk=np.ones(len(ff),dtype=bool)
            for cu,cv in centers:kk &= ((aa-cu)*2.3)**2+((bb-cv)*2.48)**2>.0305**2
            hh=mesh(name,p.reshape(-1,3),ff[kk],[linen],uv=np.stack((a*5,b*8),axis=-1).reshape(-1,2));mod=hh.modifiers.new('Header tape thickness','SOLIDIFY');mod.thickness=.0014
        else:grid_surface(name,p,linen,np.stack((a*5,b*8),axis=-1),.0014)
    for name,u0,u1 in [('Left folded selvedge',0,.014),('Right folded selvedge',.986,1)]:
        a,b=np.meshgrid(np.linspace(u0,u1,13),np.linspace(.08,.967,ny));grid_surface(name,curtain_point(a,b,.0028),linen,np.stack((a*5,b*8),axis=-1),.0014)
    stitch=[]
    for vv in [.009,.075,.974,.991]:
        for uu in np.arange(.005,.995,.005):stitch.append(curtain_point(np.linspace(uu,uu+.003,4),vv,-.0017))
    for uu in [.007,.993]:
        for vv in np.arange(.08,.967,.0045):stitch.append(curtain_point(uu,np.linspace(vv,vv+.0028,4),-.0017))
    tube_batch('Individual stitched hem and header threads',stitch,.00075,sewing,6)
    for i,(uu,vv) in enumerate(centers):
        c=curtain_point(uu,vv);t=curtain_point(uu+.0001,vv)-curtain_point(uu-.0001,vv);vertical=curtain_point(uu,vv+.0001)-curtain_point(uu,vv-.0001);normal=np.cross(t,vertical);normal/=np.linalg.norm(normal)
        for side in [-1,1]:torus(f'Brass eyelet {i+1} flange {side}',c+side*.0025*normal,normal,.030,.005,brass)
        eyelet_barrel(f'Brass eyelet {i+1} continuous inner barrel',c,normal)
        # Suspension ring and short bent hanger above each fabric eyelet.
        torus(f'Suspension ring {i+1}',(c[0],0,2.704),(1,0,0),.036,.003,brass)
        t=np.linspace(0,1,32);path=np.stack([np.full_like(t,c[0]),(1-t)*0+t*c[1]-.018*np.sin(math.pi*t),2.668*(1-t)+(c[2]+.025)*t],axis=1);tube_batch(f'Eyelet hanger {i+1}',[path],.0025,brass,10)
    cylinder('Walnut curtain pole',(-1.28,0,2.715),(1.28,0,2.715),.022,wood)
    for side in [-1,1]:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=48,ring_count=32,radius=.042,location=(side*1.30,0,2.715));o=bpy.context.object;o.name='Turned pole finial';o.data.materials.append(wood);ASSET.append(o)
    return {'id':'linen-curtain','name':'Pleated linen curtain','description':'Continuous cloth surface with physical thickness, folded hems, separate stitch geometry, open eyelet holes, brass eyelets, hangers and pole.','construction':{'surface_grid':[361,481],'eyelets':10,'fabric_thickness_m':.0014,'stitches':'individual geometric segments'},'hero_direction':[1,-2,.35],'limitations':['Authored linen appearance with existing generated 1024px maps; not a scanned fabric.','Drape is explicitly modeled rather than simulated or approved against measured fabric.']}
def stripe(i):
    q=i%96
    if q<4 or 45<=q<49:return 2
    if 8<=q<10 or 39<=q<41 or 58<=q<60 or 87<=q<89:return 3
    if 12<=q<36:return 0
    if 62<=q<85:return 1
    return 4
def rug_point(x,y,h=0):
    x,y=np.broadcast_arrays(np.asarray(x),np.asarray(y));z=.026+.008*np.sin(x*3+y*2)*np.sin(y*1.7)+.035*np.exp(-((x+.86)/.2)**2-((y-1.30)/.25)**2)
    return np.stack((x,y,z+h),axis=-1)
def rug():
    mats=[wool['Wool '+n].copy() for n in ['pine','navy','crimson','ivory','moss']]
    for m in mats:m.node_tree.nodes.get('Principled BSDF').inputs['Sheen Weight'].default_value=.08
    N,M=256,384;W,L=1.95,2.85;dx=W/(N-1);dy=L/(M-1);radius=.00375;amplitude=.0055;sides=6
    for warp in [True,False]:
        count=N if warp else M;samples=(M if warp else N)*2;paths=[];ids=[]
        for i in range(count):
            if warp:
                x=np.full(samples,-W/2+i*dx);y=np.linspace(-L/2,L/2,samples);h=amplitude*np.sin(math.pi/2*(i+(y+L/2)/dy+.5))
            else:
                x=np.linspace(-W/2,W/2,samples);y=np.full(samples,-L/2+i*dy);h=-amplitude*np.sin(math.pi/2*((x+W/2)/dx+i+.5))
            paths.append(rug_point(x,y,h));ids.extend([stripe(i)]*((samples-1)*sides))
        o=tube_batch('Individual twill warp yarns' if warp else 'Individual twill weft yarns',paths,radius,mats[0],sides)
        o.data.materials.clear()
        for m in mats:o.data.materials.append(m)
        o.data.polygons.foreach_set('material_index',np.asarray(ids,dtype=np.int32))
    # Overcast binding is a continuous individual thread around both long edges.
    for side in [-1,1]:
        t=np.linspace(-L/2,L/2,2304);phase=np.linspace(0,TAU*192,len(t));base=rug_point(np.full_like(t,side*W/2),t);base[:,0]+=.0048*np.cos(phase);base[:,2]+=.0048*np.sin(phase);tube_batch('Overcast longitudinal selvedge',[base],.00145,mats[3],8)
    fringe=[]
    for end in [-1,1]:
        for i in range(N):
            x=-W/2+i*dx;t=np.linspace(0,1,36)
            for strand in range(3):
                phase=t*TAU*3+strand*TAU/3;xx=x+.0022*np.cos(phase)+.006*np.sin(t*2.8+i*.8)*t
                yy=end*(L/2+.006+.125*t);zz=.021*(1-t)**2+.006+.0022*np.sin(phase)
                fringe.append(np.stack((xx,yy,zz),axis=1))
    tube_batch('Twisted individual three-ply fringe strands',fringe,.00105,mats[3],6)
    return {'id':'tartan-rug','name':'Woven tartan rug with fringe','description':'Full geometric 2/2 twill weave with 256 warp and 384 weft yarns, overcast selvedges and individual three-ply fringe strands.','construction':{'warp_yarns':N,'weft_yarns':M,'fringe_strands':1536,'dimensions_m':[W,L],'weave':'explicit over-under 2/2 twill'},'hero_direction':[1,-1.4,1.5],'limitations':['Modeled as a coarse woven rug; microscopic fiber fuzz is represented by 1024px normal maps.','Drape is authored, without a cloth simulation.']}
def spow(x,e):return np.sign(x)*np.abs(x)**e
def rotate_x(points,angle):
    p=np.array(points,copy=True);c,s=math.cos(angle),math.sin(angle);y=p[...,1].copy();z=p[...,2].copy();p[...,1]=y*c-z*s;p[...,2]=y*s+z*c;return p
def superellipse(t,a,b,e=.5):return np.stack([a*spow(np.cos(t),e),b*spow(np.sin(t),e)],axis=-1)
def cushion(name,axes,center,material,angle=0,tufts=False):
    nx,ny=193,97;u,v=np.meshgrid(np.linspace(0,TAU,nx),np.linspace(-math.pi/2,math.pi/2,ny));a,b,c=axes
    p=np.stack([a*spow(np.cos(v),.52)*spow(np.cos(u),.52),b*spow(np.cos(v),.52)*spow(np.sin(u),.52),c*spow(np.sin(v),.52)],axis=-1)
    # Fine, restrained seam tension wrinkles around the cushion perimeter.
    p[...,2]+=.0025*np.sin(u*17+v*4)*np.cos(v)**4
    if tufts:
        front=np.clip(-p[...,1]/b,0,1)**8
        for xx,zz in [(-.18,.06),(0,.12),(.18,.06)]:p[...,1]+=.019*np.exp(-((p[...,0]-xx)/.075)**2-((p[...,2]-zz)/.075)**2)*front
    p=rotate_x(p,angle)+np.asarray(center);o=grid_surface(name,p,material,np.stack([u/TAU*7,(v/math.pi+.5)*7],axis=-1));w=o.modifiers.new('Closed sewn cushion hull','WELD');w.merge_threshold=.00001
    return o
def seam_ring(name,center,axes,plane,angle=0,material=pipingmat,surface=None):
    t=np.linspace(0,TAU,513);a,b=axes;xy=superellipse(t,a,b);p=np.zeros((len(t),3))
    if plane=='xy':p[:,:2]=xy
    elif plane=='xz':p[:,0]=xy[:,0];p[:,2]=xy[:,1]
    elif plane=='yz':p[:,1:]=xy
    p=rotate_x(p,angle)+np.array(center);tube_batch(name+' piping',[p],.0042,material,10)
    # Project sewing-thread centers onto the evaluated cloth, then expose them
    # by 0.65 mm along its actual normal; piping and cushions stay unchanged.
    radial=p-np.asarray(center);radial/=np.maximum(np.linalg.norm(radial,axis=1)[:,None],1e-12)
    candidate=p+rotate_x(np.array([0,0,.018]),angle) if plane=='xy' else p-radial*.012
    bpy.context.view_layer.update();tree=BVHTree.FromObject(surface,bpy.context.evaluated_depsgraph_get());projected=[]
    for point in candidate:
        hit,normal,index,distance=tree.find_nearest(Vector(point))
        if hit is None:raise RuntimeError('Cannot place stitch on cushion surface')
        projected.append(tuple(hit+normal*.00065))
    projected=np.asarray(projected);stitches=[]
    for k in range(0,len(p)-3,4):stitches.append(projected[k:k+3])
    tube_batch(name+' individual topstitches',stitches,.0008,sewing,6)
def leg(name,top,bottom):
    t=np.linspace(0,1,49);top=np.asarray(top);bottom=np.asarray(bottom);p=(1-t[:,None])*bottom+t[:,None]*top;p[:,1]+=.015*np.sin(math.pi*t)
    # Turned/tapered wood geometry rather than a rectangular prism.
    rings=64;a=np.arange(rings)*TAU/rings;radius=.023+.010*t+.003*np.sin(math.pi*t);v=p[:,None,:]+np.stack([radius[:,None]*np.cos(a),radius[:,None]*np.sin(a),np.zeros((len(t),rings))],axis=-1)
    base=np.arange(len(t)*rings).reshape(len(t),rings)[:-1];nxt=np.roll(base,-1,axis=1);f=np.stack([base,nxt,nxt+rings,base+rings],axis=-1).reshape(-1,4);uv=np.stack([np.tile(np.arange(rings)/rings,len(t)),np.repeat(t*4,rings)],axis=1);mesh(name,v.reshape(-1,3),f,[wood],uv=uv)
    cylinder(name+' brass foot',bottom+np.array([0,0,-.002]),bottom+np.array([0,0,.026]),.024,brass)
def chair():
    # Seat, back and arms are continuous rounded parametric cushion surfaces.
    seat=cushion('Sewn seat cushion',(.38,.345,.098),(0,-.045,.53),upholstery)
    seam_ring('Seat perimeter', (0,-.045,.53),(.382,.347),'xy',surface=seat)
    angle=math.radians(-11);center=np.array([0,.27,.92]);back=cushion('Inclined tufted back cushion',(.365,.095,.34),center,upholstery,angle,True)
    # Piping follows the front/back cushion panel perimeter rather than an enclosing box.
    seam_ring('Back front panel',center+rotate_x(np.array([0,-.077,0]),angle),(.337,.312),'xz',angle,surface=back)
    for xx,zz in [(-.18,.06),(0,.12),(.18,.06)]:
        local=np.array([xx,-.081,zz]);c=center+rotate_x(local,angle);normal=rotate_x(np.array([0,-1,0]),angle);cylinder('Fabric covered tuft button',c-normal*.003,c+normal*.003,.013,upholstery,48)
    for side in [-1,1]:
        arm=cushion('Rounded upholstered arm',(.075,.35,.08),(side*.445,-.015,.77),upholstery)
        seam_ring('Arm sewn edge',(side*.445,-.015,.77),(.077,.351),'xy',surface=arm)
        # Curving timber arm stanchions connect into the seat support.
        for yy in [-.24,.23]:
            t=np.linspace(0,1,48);path=np.stack([side*(.345+.095*t+.008*np.sin(math.pi*t)),np.full_like(t,yy)+.02*np.sin(math.pi*t),.425+.28*t],axis=1);tube_batch('Steam bent arm support',[path],.025,wood,16)
    for xx in [-.31,.31]:
        for yy in [-.26,.27]:leg('Tapered walnut chair leg',(xx,yy,.46),(xx*1.2,yy*1.2,.045))
    for yy in [-.27,.28]:box('Walnut seat support rail',(0,yy,.425),(.73,.055,.07),wood,.015)
    for xx in [-.345,.345]:box('Walnut seat side rail',(xx,.005,.425),(.055,.60,.07),wood,.015)
    for xx in [-.30,.30]:
        t=np.linspace(0,1,72);path=np.stack([np.full_like(t,xx),.28+.07*t+.025*np.sin(math.pi*t),.44+.67*t],axis=1);tube_batch('Shaped rear back support',[path],.026,wood,16)
    # A functioning-shaped zip assembly on the rear seat edge, with separate teeth.
    toothpaths=[]
    for side in [-1,1]:
        for xx in np.arange(-.21,.21,.006):toothpaths.append(np.array([[xx,.289,.519+side*.004],[xx+.002,.296,.519+side*.004],[xx+.004,.289,.519+side*.004]]))
    tube_batch('Individual zipper teeth',toothpaths,.0014,brass,6);torus('Zipper pull loop',(.215,.294,.512),(0,1,0),.011,.002,brass)
    return {'id':'upholstered-chair','name':'Sewn upholstered walnut chair','description':'Continuous rounded seat, inclined tufted back and arm cushions, geometric piping, individual stitches, zipper teeth, turned timber legs and brass feet.','construction':{'cushions':4,'cushion_parameter_grid':[193,97],'tuft_buttons':3,'legs':4,'seams':'geometric piping and separate stitch segments'},'hero_direction':[1.1,-1.7,.7],'limitations':['Original modeled furniture candidate, not a measured replica or manufacturing plan.','Upholstery microstructure uses existing generated 1024px maps; no 8K scan or cloth dynamics.']}
def studio(bounds):
    scene=bpy.context.scene;scene.render.engine='CYCLES';scene.cycles.device='CPU';scene.render.threads_mode='FIXED';scene.render.threads=2;scene.cycles.use_denoising=False;scene.cycles.samples=64;scene.view_settings.view_transform='AgX';scene.view_settings.exposure=-1;scene.world.color=(.20,.20,.20)
    mn,mx=np.array(bounds[0]),np.array(bounds[1]);center=(mn+mx)/2;size=max(mx-mn)
    for name,position,power,temp in [('Key',(-size,-size,size*1.7),900,(1,.89,.73)),('Fill',(size,-.5*size,size),650,(.78,.87,1)),('Rim',(0,size,size*1.4),1000,(1,.95,.85))]:
        d=bpy.data.lights.new(name,'AREA');d.energy=power*max(.5,size*.55);d.shape='DISK';d.size=size*1.4;d.color=temp;o=bpy.data.objects.new(name,d);scene.collection.objects.link(o);o.location=center+np.array(position);o.rotation_euler=(Vector(center)-o.location).to_track_quat('-Z','Y').to_euler()
    bpy.ops.object.camera_add();scene.camera=bpy.context.object;scene.camera.name='Inspection camera'
    bpy.ops.mesh.primitive_plane_add(size=size*200,location=(0,0,mn[2]-.008));o=bpy.context.object;o.name='Studio floor not exported';o.data.materials.append(floor_mat)
    scene.render.resolution_x=1200;scene.render.resolution_y=1100;scene.render.resolution_percentage=100
def save_asset(meta):
    folder=OUT/meta['id'];folder.mkdir(exist_ok=True);(folder/'views').mkdir(exist_ok=True)
    deps=bpy.context.evaluated_depsgraph_get();triangles=vertices=0;corners=[]
    for o in ASSET:
        ev=o.evaluated_get(deps);me=ev.to_mesh();me.calc_loop_triangles();vertices+=len(me.vertices);triangles+=len(me.loop_triangles);ev.to_mesh_clear();corners.extend([tuple(o.matrix_world@Vector(c)) for c in ev.bound_box])
    corners=np.asarray(corners);bounds=[corners.min(axis=0).tolist(),corners.max(axis=0).tolist()];meta['bounds_blender_m']=bounds;meta['geometry']={'mesh_objects':len(ASSET),'triangles_evaluated':triangles,'vertices_evaluated':vertices,'decimation':False};meta['coordinate_frame']='z_up_front_negative_y';meta['engine']='Blender 4.3.2 Cycles CPU; Unreal import/test pending';meta['texture_resolution']=[1024,1024];meta['status']='authored candidate; visual review pending';meta['views']=[]
    bpy.ops.object.select_all(action='DESELECT')
    for o in ASSET:o.select_set(True)
    bpy.context.view_layer.objects.active=ASSET[0];glb=folder/(meta['id']+'.glb');bpy.ops.export_scene.gltf(filepath=str(glb),export_format='GLB',use_selection=True,export_apply=True,export_yup=True)
    meta['glb']=glb.name;meta['blend']=meta['id']+'.blend';meta['glb_sha256']=hashlib.sha256(glb.read_bytes()).hexdigest()
    studio(bounds);bpy.ops.file.pack_all();bpy.ops.wm.save_as_mainfile(filepath=str(folder/meta['blend']),compress=True)
    (folder/'asset-manifest.json').write_text(json.dumps(meta,indent=2));print('BUILT_ASSET',meta['id'],json.dumps(meta['geometry']),flush=True);return meta
selection=sys.argv[sys.argv.index('--asset')+1] if '--asset' in sys.argv else None
catalog=json.loads((OUT/'products-manifest.json').read_text()) if selection else []
for ident,builder in [('linen-curtain',curtain),('tartan-rug',rug),('upholstered-chair',chair)]:
    if selection and ident!=selection:continue
    clear_scene();new=save_asset(builder())
    if selection:catalog=[new if m['id']==ident else m for m in catalog]
    else:catalog.append(new)
(OUT/'products-manifest.json').write_text(json.dumps(catalog,indent=2));print('ALL_TEXTILE_PRODUCTS_BUILT',flush=True)
