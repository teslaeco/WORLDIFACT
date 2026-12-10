"""Rebuild the authored lighthouse reference kit with Blender, Pillow and ffmpeg.

From the repository root, run:
    blender -b -t 4 --python-exit-code 1 -P scripts/prepare-lighthouse-inputs.py
"""
from pathlib import Path
from math import cos, sin, tau

import random
import subprocess
import tempfile

import bpy
from mathutils import Vector
from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / 'public/experiments/lighthouse/inputs'
OUT.mkdir(parents=True, exist_ok=True)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete()
rng = random.Random(42)


def material(name, color, roughness=.67):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    node = mat.node_tree.nodes.get('Principled BSDF')
    node.inputs['Base Color'].default_value = (*color, 1)
    node.inputs['Roughness'].default_value = roughness
    return mat


def masonry():
    # A repeating authored plaster texture. Export the same PNG embedded in the GLB.
    plate = Image.new('RGB', (256, 256))
    for y in range(256):
        for x in range(256):
            row = y // 16
            joint = y % 16 == 0 or (x + (row % 2) * 32) % 64 == 0
            value = rng.randrange(3, 21) if joint else rng.randrange(-8, 8)
            plate.putpixel((x, y), tuple(base - value for base in (225, 215, 187)))
    plate.save(OUT / 'plaster.png', optimize=True)
    wall = material('Ivory blockwork', (.9, .8, .65))
    tex = wall.node_tree.nodes.new('ShaderNodeTexImage')
    tex.image = bpy.data.images.load(str(OUT / 'plaster.png'))
    wall.node_tree.links.new(tex.outputs['Color'], wall.node_tree.nodes['Principled BSDF'].inputs['Base Color'])
    return wall


ivory = masonry()
red = material('Vermilion paint', (.55, .058, .026))
black = material('Bronze railings', (.035, .063, .065), .36)
gold = material('Lantern panes', (1, .52, .11), .26)
rock = material('Island basalt', (.17, .19, .16))
moss = material('Moss shelf', (.26, .32, .15))


def cylinder(name, x, y, z, bottom, top, height, mat, sides=48):
    bpy.ops.mesh.primitive_cone_add(vertices=sides, radius1=bottom, radius2=top, depth=height, location=(x,y,z))
    obj = bpy.context.object
    obj.name = name
    obj.data.materials.append(mat)
    return obj


def box(name, pos, dimensions, mat):
    bpy.ops.mesh.primitive_cube_add(size=1, location=pos)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dimensions
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    return obj


# Both the tower and annex use the same material set at every camera angle.
for name,z,bottom,top,height,mat in [
    ('Foundation', .27, 1.1, 1.06, .4, black), ('Lower tower', 1.04, .96, .81, 1.2, ivory),
    ('Red belt', 1.9, .81, .75, .52, red), ('Upper tower', 2.64, .75, .64, .96, ivory),
    ('Upper belt', 3.32, .64, .6, .4, red), ('Cornice', 3.57, .65, .86, .15, ivory),
    ('Gallery', 3.7, .93, .93, .15, black), ('Lantern', 4.12, .53, .53, .77, gold),
    ('Roof rim', 4.55, .68, .68, .1, red), ('Copper roof', 4.82, .72, .07, .48, red),
    ('Finial', 5.19, .059, .01, .28, black)]:
    cylinder(name,0,0,z,bottom,top,height,mat)
for i in range(16):
    angle = i * tau / 16
    cylinder('Gallery post',.85*cos(angle),.85*sin(angle),3.94,.027,.027,.38,black,8)
    if i % 2 == 0:
        cylinder('Lantern mullion',.52*cos(angle),.52*sin(angle),4.12,.036,.036,.79,black,8)
for z in [3.91,4.13]:
    bpy.ops.mesh.primitive_torus_add(major_radius=.85,minor_radius=.025,major_segments=48,minor_segments=6,location=(0,0,z))
    bpy.context.object.name='Gallery rail'
    bpy.context.object.data.materials.append(black)
box('Door',(.28,-.85,.78),(.33,.16,.71),black)
box('Window',(.02,-.7,2.52),(.2,.14,.31),black)
box('Keeper cottage',(-1.04,.42,.71),(1.05,1.22,.84),ivory)
for sign in [-1,1]:
    pane = box('Cottage roof',(-1.04+sign*.297,.42,1.28),(.72,1.51,.1),red)
    pane.rotation_euler.y = sign * .46
for i in range(37):
    angle = i * tau / 37
    radius = rng.uniform(.26,.65)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=radius,
        location=(2.3*cos(angle)*rng.uniform(.84,1.0),1.85*sin(angle)*rng.uniform(.84,1.0),-.05))
    stone = bpy.context.object
    stone.name='Shore rock'
    stone.scale=(1.15,.85,rng.uniform(.52,1.0))
    stone.rotation_euler.z=angle
    stone.data.materials.append(rock)
island = cylinder('Rock shelf',0,0,-.04,2.28,1.95,.47,rock,13)
island.scale.y=.8
island = cylinder('Island grass',0,0,.2,1.93,1.85,.14,moss,13)
island.scale.y=.8

bpy.ops.export_scene.gltf(filepath=str(OUT/'reference.glb'), export_format='GLB', export_cameras=False, export_lights=False)
# The water and studio lights form the reference backdrop and aren't part of the object.
sea=material('Water',(.10,.31,.33),.40)
box('Water',(0,0,-.51),(180,180,.2),sea)
scene=bpy.context.scene
scene.render.engine='CYCLES'
scene.cycles.samples=12
scene.cycles.use_denoising=False
scene.world.color=(.4,.4,.4)
scene.world.use_nodes=True
scene.world.node_tree.nodes.get('Background').inputs[0].default_value=(.75,.83,.88,1)
scene.world.node_tree.nodes.get('Background').inputs[1].default_value=.65
bpy.ops.object.light_add(type='AREA',location=(-3,-5,9))
bpy.context.object.data.energy=900
bpy.context.object.data.shape='DISK'
bpy.context.object.data.size=6
bpy.context.object.rotation_euler=(Vector((0,0,2))-bpy.context.object.location).to_track_quat('-Z','Y').to_euler()
bpy.ops.object.camera_add()
camera=bpy.context.object
camera.data.type='ORTHO'
camera.data.ortho_scale=8.4
scene.camera=camera
scene.render.image_settings.file_format='PNG'
scene.render.resolution_percentage=100
def view(angle):
    camera.location=(8*cos(angle),8*sin(angle),5.5)
    camera.rotation_euler=(Vector((0,0,2.18))-camera.location).to_track_quat('-Z','Y').to_euler()
def render(path):
    scene.render.filepath=str(path)
    bpy.ops.render.render(write_still=True)
    # Blender writes a render date into PNG text metadata. Keep archive inputs reproducible.
    if path.parent == OUT:
        with Image.open(path) as rendered:
            pixels = Image.frombytes(rendered.mode, rendered.size, rendered.tobytes())
        pixels.save(path)

# Paired orthographic images share pixel scale and vertical alignment for reconstruction.
water=bpy.data.objects['Water']
water.hide_render=True
scene.render.film_transparent=True
scene.render.image_settings.color_mode='RGBA'
scene.render.resolution_x=scene.render.resolution_y=384
camera.data.ortho_scale=7.2
for name,position in [('front',(0,-12,2.45)),('side',(12,0,2.45))]:
    camera.location=position
    camera.rotation_euler=(Vector((0,0,2.45))-camera.location).to_track_quat('-Z','Y').to_euler()
    render(OUT/(name+'.png'))
water.hide_render=False
scene.render.film_transparent=False
camera.data.ortho_scale=8.4

def draw_elevation(name, side):
    # World-space pen strokes for a separate pair of same-scale orthographic drawings.
    image=Image.new('RGBA',(768,768),(0,0,0,0))
    pen=ImageDraw.Draw(image)
    ink=(52,59,58,255)
    def xy(x,z): return (round((192+x*384/7.2)*2),round((192-(z-2.45)*384/7.2)*2))
    def shape(points,fill):
        path=[xy(x,z) for x,z in points]
        pen.polygon(path,fill=fill)
        pen.line(path+path[:1],fill=ink,width=3,joint='curve')
    def stroke(points):
        pen.line([xy(x,z) for x,z in points],fill=ink,width=3,joint='curve')
    width=1.96 if side else 2.45
    shape([(-width,.02),(-width*.94,.22),(-width*.73,.34),(-width*.45,.28),(0,.31),
           (width*.72,.33),(width*.98,.18),(width,-.06),(width*.89,-.29),(width*.4,-.36),
           (width*.08,-.32),(-width*.45,-.4),(-width*.72,-.34),(-width*.96,-.24)],'#a5a18e')
    offset=.42 if side else -1.04
    shape([(offset-.53,.24),(offset-.53,1.14),(offset,1.42),(offset+.53,1.14),(offset+.53,.24)],'#ddd2bb')
    shape([(offset-.64,1.13),(offset,1.51),(offset+.64,1.13),(offset+.55,1.08),(offset,1.37),(offset-.55,1.08)],'#b97a62')
    shape([(-1.09,.12),(-1.03,.47),(-.63,3.55),(.63,3.55),(1.03,.47),(1.09,.12)],'#e5d9bb')
    for low,high,r in [(1.64,2.16,.83),(3.12,3.54,.66)]:
        shape([(-r,low),(-r+.055,high),(r-.055,high),(r,low)],'#b97a62')
    shape([(-.94,3.63),(-.94,3.79),(.94,3.79),(.94,3.63)],'#68665c')
    shape([(-.53,3.78),(-.53,4.52),(.53,4.52),(.53,3.78)],'#dfc391')
    for x in [-.84,-.63,-.42,-.21,0,.21,.42,.63,.84]:
        stroke([(x,3.79),(x,4.13)])
    stroke([(-.86,4.13),(.86,4.13)])
    for x in [-.48,-.17,.17,.48]: stroke([(x,4.13),(x,4.51)])
    shape([(-.7,4.51),(-.71,4.61),(-.06,5.06),(0,5.33),(.06,5.06),(.71,4.61),(.7,4.51)],'#b97a62')
    if not side:
        shape([(.12,.45),(.12,1.11),(.43,1.11),(.43,.45)],'#6a6960')
        shape([(-.1,2.36),(-.1,2.66),(.1,2.66),(.1,2.36)],'#6a6960')
    image.resize((384,384),Image.Resampling.LANCZOS).save(OUT/(name+'-sketch.png'),optimize=True)

draw_elevation('front',False)
draw_elevation('side',True)

def make_paired_clip():
    # The two-shot calibration clip holds each true orthographic view for two seconds.
    with tempfile.TemporaryDirectory() as temp:
        images=[]
        for name in ['front','side']:
            with Image.open(OUT/(name+'.png')) as im:
                matte=Image.new('RGB',im.size,'white')
                matte.paste(im,mask=im.getchannel('A'))
                path=Path(temp)/(name+'.png')
                matte.save(path)
                images.extend(['-loop','1','-framerate','8','-t','2','-i',str(path)])
        subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y',*images,'-filter_complex_threads','1',
            '-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0[v]','-map','[v]','-c:v','libx264','-threads','2',
            '-pix_fmt','yuv420p','-crf','15','-movflags','+faststart',str(OUT/'front-side.mp4')],check=True)
make_paired_clip()

start=-1.05
view(start)
scene.render.resolution_x,scene.render.resolution_y=900,720
render(OUT/'reference.png')

# Independently specified pencil strokes follow the object's outline and details.
# This is authored line art on a 500 × 400 drawing grid, not a photograph or filter.
def draw_sketch():
    paper = Image.new('RGB',(1000,800),(242,233,208))
    pen = ImageDraw.Draw(paper)
    graphite = (59,66,61)
    pigment = (151,70,53)
    def line(points, color=graphite, width=2):
        pen.line([(round(2*x),round(2*y)) for x,y in points],fill=color,width=width*2,joint='curve')
    def arc(bounds, start, end, color=graphite):
        pen.arc(tuple(v*2 for v in bounds),start,end,fill=color,width=3)
    line([(250,29),(248,43),(210,64),(207,69),(216,76),(247,82),(276,79),(291,70),(289,65),(253,42),(250,29)])
    for x in [220,233,257,279]: line([(x,81),(x,112)])
    line([(208,84),(201,88),(200,118),(206,127),(220,133),(247,137),(279,133),(298,123),(300,90),(289,84)])
    for lo,hi in [(80,112),(91,124),(100,133)]: arc((200,lo,300,hi),0,180)
    for x,y in [(205,101),(216,108),(231,112),(249,114),(270,112),(287,107),(296,99)]: line([(x,y),(x,y+16)])
    line([(215,135),(210,176),(204,212),(199,239),(191,291),(191,302),(202,311),(225,318),(253,320),(282,317),(305,308),(310,301),(303,262),(299,235),(294,201),(287,141)])
    for l,t,r,b in [(211,130,289,159),(204,185,294,216),(201,217,299,246),(188,280,311,319),(186,292,314,327)]:
        arc((l,t,r,b),0,180,pigment if t<250 else graphite)
    line([(224,186),(236,190),(235,207),(222,204),(224,186)])
    line([(228,315),(229,278),(248,282),(246,319)])
    line([(163,291),(164,246),(154,246),(188,224),(205,215)],pigment)
    line([(159,246),(183,234),(198,247),(194,292),(164,290)])
    rim=[(139,269),(161,261),(177,265),(183,272),(173,285),(194,305),(220,321),(245,325),(272,325),(309,317),(321,303),(318,284),(350,290),(376,298),(391,296),(400,316),(389,327),(393,348),(379,359),(362,356),(347,374),(327,369),(304,381),(286,378),(269,385),(248,381),(231,386),(208,374),(188,376),(169,363),(147,360),(134,343),(113,345),(103,329),(99,314),(111,303),(113,284),(128,278),(139,269)]
    line(rim)
    for x,y in [(122,312),(153,330),(180,346),(204,353),(237,359),(263,360),(291,353),(323,344),(356,335),(379,314)]:
        line([(x-11,y+2),(x,y-6),(x+8,y+5),(x+4,y+16),(x-3,y+11),(x-11,y+2)],(104,102,83),1)
    for x,y in [(222,174),(217,187),(214,201),(208,258),(205,270),(198,284),(265,256),(274,173)]:
        for i in range(3): line([(x+i*4,y),(x+i*4-4,y+8)],(132,127,108),1)
    line([(82,349),(101,350),(114,348)],(140,145,127),1)
    line([(355,381),(381,377),(392,378),(410,374)],(140,145,127),1)
    paper.save(OUT/'sketch.png',optimize=True)

draw_sketch()

scene.render.resolution_x,scene.render.resolution_y=420,336
scene.cycles.samples=6
with tempfile.TemporaryDirectory() as temp:
    for frame in range(32):
        view(start+tau*frame/32)
        render(Path(temp)/f'{frame:03}.png')
    subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-threads','2','-framerate','8',
                    '-i',str(Path(temp)/'%03d.png'),'-c:v','libx264','-threads','2','-pix_fmt','yuv420p',
                    '-crf','20','-movflags','+faststart',str(OUT/'orbit.mp4')],check=True)
