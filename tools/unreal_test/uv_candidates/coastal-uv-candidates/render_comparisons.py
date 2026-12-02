"""CPU-only exact-GLB before/after details. Launch through shared flock, -t 2."""
import bpy
import hashlib
import json
from pathlib import Path
import sys
from mathutils import Vector

ROOT=Path(__file__).resolve().parent
SITE=ROOT.parent/'publication/site'
SHOTS={'lighthouse':[('plaque','Plaque inscription',1.22,0,0),
                     ('letter-detail','Plaque inscription',.34,.04,.05)],
       'viewing-binoculars':[('coin-label','Coin text',.085,0,0),
                              ('operator-panel','Operator panel',.145,0,0)]}


def point(obj,target):
    obj.rotation_euler=(target-obj.location).to_track_quat('-Z','Y').to_euler()


def setup(path,name,span,right_offset,up_offset):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path),loglevel=40)
    bpy.context.view_layer.update()
    obj=next(o for o in bpy.context.scene.objects if o.type=='MESH' and o.name==name)
    points=[obj.matrix_world@Vector(v)for v in obj.bound_box]
    center=Vector([(min(p[k]for p in points)+max(p[k]for p in points))/2 for k in range(3)])
    normal=(obj.matrix_world.to_3x3()@Vector((0,0,1))).normalized()
    right=(obj.matrix_world.to_3x3()@Vector((1,0,0))).normalized()
    up=(obj.matrix_world.to_3x3()@Vector((0,1,0))).normalized()
    center+=right*right_offset+up*up_offset
    sc=bpy.context.scene
    sc.render.engine='CYCLES';sc.cycles.device='CPU';sc.cycles.samples=64
    sc.cycles.use_denoising=False;sc.cycles.use_adaptive_sampling=False;sc.cycles.seed=17
    sc.render.threads_mode='FIXED';sc.render.threads=2
    sc.render.resolution_x=1200;sc.render.resolution_y=800;sc.render.resolution_percentage=100
    sc.render.image_settings.file_format='PNG';sc.render.image_settings.color_mode='RGB'
    sc.world=bpy.data.worlds.new('Inspection ambient');sc.world.use_nodes=True
    sc.world.node_tree.nodes['Background'].inputs[0].default_value=(.24,.27,.3,1)
    sc.world.node_tree.nodes['Background'].inputs[1].default_value=.55
    sc.view_settings.view_transform='AgX';sc.view_settings.look='AgX - Medium High Contrast'
    for label,offset,energy,size in [('Key',normal*2.8+right*.9+up*1.6,230,1.3),
                                    ('Fill',normal*2.1-right*1.5+up*.1,100,1.8)]:
        bpy.ops.object.light_add(type='AREA',location=center+offset*span)
        light=bpy.context.object;light.name=label;light.data.energy=energy*span*span;light.data.shape='DISK';light.data.size=size*span
        point(light,center)
    bpy.ops.object.camera_add(location=center+normal*span*2.6)
    camera=bpy.context.object;camera.name='UV evidence camera';camera.data.type='ORTHO';camera.data.ortho_scale=span
    camera.data.clip_start=.00005;camera.data.clip_end=1000
    # Local text up, avoiding a roll ambiguity on upright labels.
    rotation=(center-camera.location).to_track_quat('-Z','Y')
    camera.rotation_euler=rotation.to_euler();sc.camera=camera
    return {'camera_position':list(camera.location),'camera_rotation':list(camera.rotation_euler),
            'target':list(center),'normal':list(normal),'span':span,'label_object':name,
            'resolution':[1200,800],'samples':64,'seed':17,'engine':'Blender Cycles CPU',
            'threads':2,'unchanged_geometry_and_materials':True}


records=[]
for slug,shots in SHOTS.items():
    for shot,name,span,ro,uo in shots:
        matching=None
        for variant in ('before','candidate'):
            path=SITE/'models'/slug/(slug+'.glb') if variant=='before' else ROOT/(slug+'-uv-candidate.glb')
            setup_info=setup(path,name,span,ro,uo)
            if matching is None:matching=setup_info
            else:assert matching==setup_info,'Before/after setup differs'
            output=ROOT/(slug+'-'+shot+'-'+variant+'.png')
            assert not output.exists(),'Never overwrite previous evidence'
            bpy.context.scene.render.filepath=str(output);bpy.ops.render.render(write_still=True)
            records.append({'asset':slug,'shot':shot,'variant':variant,'image':output.name,
                'source_glb_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'settings':setup_info})
            (ROOT/'render-receipts-progress.json').write_text(json.dumps(records,indent=2))
            if variant=='candidate' and shot==shots[0][0]:
                bpy.ops.file.pack_all()
                bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/(slug+'-uv-candidate.blend')))
            print('EVIDENCE_RENDER '+output.name,flush=True)
(ROOT/'render-receipts.json').write_text(json.dumps({'status':'candidate_pending_visual_and_engine_review','renders':records},indent=2))
