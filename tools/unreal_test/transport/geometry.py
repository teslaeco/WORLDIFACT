"""Surface construction for the original Estuary transport series. Blender metres, +Y forward."""
import math
from collections import defaultdict
import bpy
import bmesh
from mathutils import Vector

TAU = 2 * math.pi
materials = {}
parts = {}


def finish(name, rgb, metal=0, rough=.35, coat=0, glow=0):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, 1)
    m.use_nodes = True
    p = m.node_tree.nodes.get("Principled BSDF")
    for socket, value in {"Base Color": (*rgb, 1), "Metallic": metal, "Roughness": rough,
                          "Coat Weight": coat, "Coat Roughness": .16,
                          "Emission Color": (*rgb, 1), "Emission Strength": glow}.items():
        p.inputs[socket].default_value = value
    materials[name] = m
    return name


def palette():
    finish("Atlantic enamel", (.025,.215,.23), .6,.22,.7)
    finish("Ceramic pearl", (.74,.78,.75), .52,.28,.65)
    finish("Marine enamel", (.012,.075,.11), .58,.27,.65)
    finish("Cabin glazing", (.018,.046,.068), .43,.115,.73)
    finish("Brushed alloy", (.44,.48,.50), .89,.29)
    finish("Polished alloy", (.69,.72,.75), .95,.17)
    finish("Milled graphite", (.052,.063,.069), .78,.28)
    finish("Elastomer", (.015,.018,.02), .03,.64)
    finish("Tread land", (.024,.027,.029), .02,.70)
    finish("Brake steel", (.29,.315,.33), .87,.43)
    finish("Ceramic amber", (.82,.19,.033), .42,.27,.55)
    finish("Lamp white", (.83,.93,1.0), .19,.19,.6,2.4)
    finish("Red optics", (.64,.014,.009), .22,.19,.55,1.2)
    finish("Cell glass", (.018,.054,.15), .63,.18,.6)
    finish("Cell silver", (.39,.54,.66), .76,.32)
    finish("Seat hide", (.24,.092,.047), .02,.58)
    finish("Graphite carpet", (.036,.04,.046), .04,.82)
    finish("Indicator", (.9,.31,.02), .19,.22,.5,.9)


class Part:
    def __init__(self, name, origin=(0,0,0)):
        self.name, self.origin = name, Vector(origin)
        self.vertices, self.faces, self.shaders, self.smooth = [], [], [], []
        parts[name] = self

    def patch(self, vertices, polygons, material, smooth=False):
        offset = len(self.vertices)
        self.vertices.extend(tuple(Vector(v)-self.origin) for v in vertices)
        self.faces.extend(tuple(offset+i for i in f) for f in polygons)
        self.shaders.extend([material]*len(polygons))
        self.smooth.extend([smooth]*len(polygons))

    def grid(self, rows, material, smooth=True, loop=False, cap=False):
        cols = len(rows[0]); polygons=[]
        for i in range(len(rows)-1):
            for j in range(cols if loop else cols-1):
                k=(j+1)%cols
                polygons.append((i*cols+j,i*cols+k,(i+1)*cols+k,(i+1)*cols+j))
        if cap:
            polygons.extend([tuple(reversed(range(cols))),tuple((len(rows)-1)*cols+j for j in range(cols))])
        self.patch([p for row in rows for p in row],polygons,material,smooth)

    def mesh(self):
        me=bpy.data.meshes.new(self.name); me.from_pydata(self.vertices,[],self.faces); me.update()
        slots={s:i for i,s in enumerate(dict.fromkeys(self.shaders))}
        for s in slots: me.materials.append(materials[s])
        for i,p in enumerate(me.polygons):
            p.material_index=slots[self.shaders[i]]
            p.use_smooth=self.smooth[i]
        bm=bmesh.new(); bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
        bm.to_mesh(me); bm.free(); me.update()
        uv=me.uv_layers.new(name="Metric projection")
        for poly in me.polygons:
            axis=max(range(3),key=lambda k:abs(poly.normal[k]))
            a,b=((1,2),(0,2),(0,1))[axis]
            for idx in poly.loop_indices:
                v=me.vertices[me.loops[idx].vertex_index].co
                uv.data[idx].uv=(v[a],v[b])
        obj=bpy.data.objects.new(self.name,me); bpy.context.collection.objects.link(obj)
        obj.location=self.origin
        return obj


def gridnum(a,b,n):
    return [a+(b-a)*i/(n-1) for i in range(n)]


def interpolate(keys,y):
    if y<=keys[0][0]: return keys[0][1]
    for i in range(1,len(keys)):
        x1,z1=keys[i]
        if y<=x1:
            x0,z0=keys[i-1]
            xm,zm=keys[max(0,i-2)]
            xp,zp=keys[min(len(keys)-1,i+1)]
            t=(y-x0)/(x1-x0)
            m0=(z1-zm)/(x1-xm); m1=(zp-z0)/(xp-x0)
            return (2*t**3-3*t*t+1)*z0+(t**3-2*t*t+t)*(x1-x0)*m0+(-2*t**3+3*t*t)*z1+(t**3-t*t)*(x1-x0)*m1
    return keys[-1][1]


def tube(part,path,radius,mat,sides=10):
    points=[Vector(p) for p in path]
    rows=[]; prev=None
    for i,p in enumerate(points):
        tangent=(points[min(i+1,len(points)-1)]-points[max(0,i-1)]).normalized()
        if prev is None:
            v=Vector((1,0,0)) if abs(tangent.x)<.85 else Vector((0,1,0))
        else: v=prev
        v=(v-tangent*v.dot(tangent)).normalized()
        w=tangent.cross(v); prev=v
        rows.append([p+radius*(v*math.cos(j*TAU/sides)+w*math.sin(j*TAU/sides)) for j in range(sides)])
    part.grid(rows,mat,True,True,True)


def box(part,center,dim,mat,bevel=0):
    x,y,z=center; a,b,c=[v*.5 for v in dim]; r=min(bevel,a*.99,b*.99,c*.99)
    rows=[]
    for zz,shrink in ([(-c,r),(-c+r,0),(c-r,0),(c,r)] if r else [(-c,0),(c,0)]):
        aa=a-shrink;bb=b-shrink
        if r:
            rr=max(.00001,r-shrink+.00001); row=[]
            for sx,sy,start in [(1,1,0),(-1,1,90),(-1,-1,180),(1,-1,270)]:
                for angle in gridnum(start,start+90,5):
                    t=math.radians(angle);row.append((x+sx*(aa-rr)+rr*math.cos(t),y+sy*(bb-rr)+rr*math.sin(t),z+zz))
        else: row=[(x+aa,y+bb,z+zz),(x-aa,y+bb,z+zz),(x-aa,y-bb,z+zz),(x+aa,y-bb,z+zz)]
        rows.append(row)
    part.grid(rows,mat,False,True,True)


def revolve(part,center,profile,mat,n=80):
    x,y,z=center
    rows=[[(x+offset,y+radius*math.cos(i*TAU/n),z+radius*math.sin(i*TAU/n)) for i in range(n)] for offset,radius in profile]
    part.grid(rows,mat,True,True)
