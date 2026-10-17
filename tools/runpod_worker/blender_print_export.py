"""Fixed H100 experiment exporter; no LLM text is executed.

The native neural GLB remains a separate immutable artifact. GAME receives one
tested V-convention correction and a declared uniform 200 mm pilot scale.
MAKE is an independently screened copy. Bounded repairs may be refused, and a
closed candidate is never described as supplier-approved or print-certified.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from contracts import validate_print_profile
from print_artifacts import file_evidence,write_stl,write_3mf,print_export_set
from print_geometry import (AnalysisLimits,GeometryRejected,assess_mesh,
                            blender_mesh_arrays,repair_blender_copy)


LIMITS=AnalysisLimits(max_workspace_bytes=2*1024**3,max_voxel_cells=128_000_000,
                      max_voxel_axis=1024)
VOXEL_REQUEST={'voxelSizeMm':0.30,'maxSurfaceDeviationMm':0.60,
               'maxRelativeVolumeChange':0.15,'allowOpenSurface':True,
               'allowComponentFusion':True}
_FAILURE_OUTPUT=None


def main():
    global _FAILURE_OUTPUT
    _FAILURE_OUTPUT=None
    import bpy
    import numpy as np
    from mathutils import Matrix,Vector
    from mathutils.bvhtree import BVHTree

    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path);parser.add_argument('output',type=Path)
    parser.add_argument('--checkpoint-acks',action='store_true')
    parser.add_argument('--print-profile-json',required=True)
    args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    profile=validate_print_profile(json.loads(args.print_profile_json))
    source,out=args.source,args.output
    if (source.is_symlink() or not source.is_file() or not out.is_dir()
            or out.is_symlink() or not 28<=source.stat().st_size<=256*1024*1024):
        raise ValueError('INVALID_PRINT_EXPORT_INPUT')
    _FAILURE_OUTPUT=out.resolve()
    with source.open('rb') as stream:
        if stream.read(4)!=b'glTF':raise ValueError('INVALID_SOURCE_GLB')
    source_hash=file_evidence(source)['sha256']

    def checkpoint(path):
        if not args.checkpoint_acks:return
        directory=out/'.checkpoints';directory.mkdir(exist_ok=True)
        pending=directory/(path.name+'.tmp');ready=directory/(path.name+'.ready')
        if ready.exists():raise ValueError('DUPLICATE_EXPORT_CHECKPOINT')
        with pending.open('x') as stream:
            json.dump(file_evidence(path),stream);stream.flush();os.fsync(stream.fileno())
        pending.replace(ready)
        until=time.monotonic()+120
        while not (directory/(path.name+'.ack')).is_file():
            if time.monotonic()>=until:raise TimeoutError('EXPORT_CHECKPOINT_ACK_TIMEOUT')
            time.sleep(.1)

    def json_output(name,value):
        path=out/name
        raw=(json.dumps(value,indent=2,allow_nan=False)+'\n').encode()
        if len(raw)>262144:raise ValueError('QA_REPORT_TOO_LARGE')
        with path.open('xb') as stream:stream.write(raw)
        checkpoint(path)

    def select(objects):
        bpy.ops.object.select_all(action='DESELECT')
        for obj in objects:obj.select_set(True)
        bpy.context.view_layer.objects.active=objects[0]

    def export_glb(name,objects):
        select(objects)
        bpy.ops.export_scene.gltf(filepath=str((out/name).resolve()),
            export_format='GLB',use_selection=True,export_animations=False)
        checkpoint(out/name)

    def bounds(objects):
        points=[obj.matrix_world @ Vector(point) for obj in objects for point in obj.bound_box]
        if not points or not all(math.isfinite(x) for p in points for x in p):
            raise GeometryRejected('NONFINITE_GEOMETRY')
        low=Vector(tuple(min(p[i] for p in points) for i in range(3)))
        high=Vector(tuple(max(p[i] for p in points) for i in range(3)))
        if min(high-low)<=0:raise GeometryRejected('EMPTY_GEOMETRY')
        return low,high

    def arrays(objects):
        vertices=[];faces=[];offset=0;triangles=0
        for obj in objects:
            v,f=blender_mesh_arrays(obj,limits=LIMITS)
            offset_next=offset+len(v);triangles+=len(f)
            if offset_next>LIMITS.max_vertices or triangles>LIMITS.max_faces:
                raise GeometryRejected('GEOMETRY_RESOURCE_LIMIT')
            vertices.append(v);faces.append(f+offset);offset=offset_next
        return np.concatenate(vertices),np.concatenate(faces)

    def mesh_copy(name,vertices,faces):
        # Array transfer avoids millions of temporary Python lists. This new
        # object cannot alter imported meshes, material maps or the raw source.
        mesh=bpy.data.meshes.new(name)
        mesh.vertices.add(len(vertices));mesh.vertices.foreach_set('co',vertices.ravel())
        mesh.loops.add(len(faces)*3);mesh.loops.foreach_set('vertex_index',faces.ravel())
        mesh.polygons.add(len(faces))
        mesh.polygons.foreach_set('loop_start',np.arange(0,len(faces)*3,3,dtype=np.int32))
        mesh.polygons.foreach_set('loop_total',np.full(len(faces),3,dtype=np.int32))
        mesh.update()
        obj=bpy.data.objects.new(name,mesh);bpy.context.scene.collection.objects.link(obj)
        return obj

    def remove_object(obj):
        data=obj.data;bpy.data.objects.remove(obj,do_unlink=True)
        if data.users==0:bpy.data.meshes.remove(data)

    def sampled_thickness(vertices,faces):
        # Interior face-normal chords are useful defect witnesses. They are
        # not an exhaustive wall/rod measurement and cannot certify a minimum.
        tree=BVHTree.FromPolygons(vertices.tolist(),faces.tolist(),all_triangles=True)
        selected=np.unique(np.linspace(0,len(faces)-1,min(6000,len(faces)),dtype=int))
        values=[];missed=0;offset_mm=.002
        for index in selected:
            triangle=vertices[faces[index]]
            normal=np.cross(triangle[1]-triangle[0],triangle[2]-triangle[0])
            norm=float(np.linalg.norm(normal))
            if norm<=1e-16:missed+=1;continue
            normal/=norm;center=triangle.mean(axis=0)
            start=center-normal*(offset_mm/1000)
            hit=tree.ray_cast(Vector(start),Vector(-normal))
            if hit[0] is None or hit[3] is None:missed+=1;continue
            value=float(hit[3])*1000+offset_mm
            if not math.isfinite(value) or value<=0:missed+=1;continue
            values.append(value)
        measured=np.asarray(values,dtype=float)
        minimum=float(measured.min()) if len(measured) else None
        below=int(np.count_nonzero(measured<profile['minWallMm']))
        return {'status':'FAIL_SAMPLED' if below else 'UNKNOWN',
            'method':'DETERMINISTIC_FACE_NORMAL_INTERIOR_RAYS','samplesRequested':len(selected),
            'validHits':len(values),'missingHits':missed,'minimumSampledMm':minimum,
            'firstPercentileSampledMm':float(np.quantile(measured,.01)) if len(measured) else None,
            'samplesBelowWallRequirement':below,'wallRequirementMm':profile['minWallMm'],
            'globalMinimumMm':None,'exhaustive':False,
            'limitation':'No low samples is not proof that every wall or structural joint passes.'}

    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.ops.import_scene.gltf(filepath=str(source.resolve()))
    meshes=[obj for obj in bpy.context.scene.objects if obj.type=='MESH']
    if not meshes:raise GeometryRejected('NO_MESH')
    native_low,native_high=bounds(meshes)
    native_height=float(native_high.z-native_low.z)
    factor=(profile['heightMm']/1000)/native_height
    if not math.isfinite(factor) or not 1e-9<factor<1e9:raise GeometryRejected('INVALID_SCALE_FACTOR')
    # Store every original world matrix before changing anything in the scene.
    old_matrices=[obj.matrix_world.copy() for obj in meshes]
    move=Matrix.Translation(Vector((-(native_low.x+native_high.x)/2,
                                    -(native_low.y+native_high.y)/2,-native_low.z)))
    transform=Matrix.Scale(factor,4) @ move
    for obj,matrix in zip(meshes,old_matrices):obj.matrix_world=transform @ matrix
    bpy.context.view_layer.update()
    scene=bpy.context.scene;scene.unit_settings.system='METRIC'
    scene.unit_settings.scale_length=1;scene.unit_settings.length_unit='MILLIMETERS'
    # Pinned TRELLIS+trimesh and the DRTK row convention are independently
    # exercised in test_h100_print_contract.py. Correct the derivative once.
    uv_count=0
    for mesh in {obj.data for obj in meshes}:
        for layer in mesh.uv_layers:
            values=np.empty(len(layer.data)*2,dtype=np.float32)
            layer.data.foreach_get('uv',values)
            values[1::2]=1-values[1::2];layer.data.foreach_set('uv',values)
            uv_count+=len(layer.data)

    low,high=bounds(meshes);center=(low+high)/2;span=max(high-low)
    vertices,faces=arrays(meshes)
    geometry=assess_mesh(vertices,faces,mm_per_unit=1000,weld_tolerance_mm=0,
                         profile=profile,limits=LIMITS)
    common={'profile':'h100_print','experiment':'H100_PRINT_V1','sourceSha256':source_hash,
        'nativeOriginalPreservedSeparately':True,'printReady':False,'visualAccepted':False,
        'supplierAccepted':False,'physicalPrintVerified':False,'slicerVerified':False}
    scene_report={**common,'composition':'NATIVE_ROBOT','nativeUvCorrection':'V_TO_ONE_MINUS_V_ONCE',
        'uvCornersCorrected':uv_count,'sourceTopologyChangedForGame':False,
        'scaleSource':'OPERATOR_PILOT_TARGET_HEIGHT','uniformScaleFactor':factor,
        'targetHeightMm':profile['heightMm'],'supplierScaleConfirmed':False,
        'boundsBeforeNativeUnits':[list(native_low),list(native_high)],
        'boundsAfterMm':[(np.asarray(low)*1000).tolist(),(np.asarray(high)*1000).tolist()]}
    qa={**common,'meshObjects':len(meshes),'triangles':len(faces),'vertices':len(vertices),
        'printProfile':profile,'gameGeometry':geometry,'views':{},
        'selfIntersections':'NOT_CERTIFIED','wallThickness':'NOT_CERTIFIED',
        'referenceFidelity':'REQUIRES_SEPARATE_MULTIVIEW_VISUAL_REVIEW'}

    # Durable usable models precede repair, high-memory BVHs and renders.
    export_glb('game.glb',meshes)
    json_output('scene-report.json',scene_report)
    json_output('qa.initial.json',{**qa,'renderStatus':'PENDING','makeStatus':'PENDING'})
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str((out/'source.blend').resolve()),compress=True)
    checkpoint(out/'source.blend')

    make_report={**common,'status':'REFUSED','makeArtifactsExported':False,
        'printProfile':profile,'gameGeometry':geometry,'repairPolicy':VOXEL_REQUEST,
        'manufacturingRelease':'BLOCKED_PENDING_SLICER_AND_SUPPLIER_REVIEW'}
    make_source=None;candidate=None
    try:
        # A glTF can split equal positions at UV/material seams. Weld exactly
        # equal positions in this manufacturing copy so indexed 3MF topology
        # agrees with the assessment. No coordinate is moved or part discarded.
        make_vertices_unique,inverse=np.unique(vertices,axis=0,return_inverse=True)
        make_faces_unique=inverse[faces].astype(np.int32,copy=False)
        seam_indexing={'operation':'EXACT_POSITION_SEAM_WELD_ON_MAKE_COPY',
            'sourceVertexCount':len(vertices),'indexedVertexCount':len(make_vertices_unique),
            'coordinateDisplacementMm':0,'facesRemoved':0}
        make_source=mesh_copy('WORLDIFACT MAKE source copy',make_vertices_unique,make_faces_unique)
        if geometry['topologyPassed']:
            candidate=make_source;make_source=None
            repair={'operations':[],'reason':'SOURCE_TOPOLOGY_ALREADY_CLOSED',
                    'sourceGeometryPreserved':True,'after':geometry,'printReady':False,'supplierAccepted':False}
        else:
            # Normals-only correction never changes positions or deletes parts.
            candidate,normal_report=repair_blender_copy(make_source,mm_per_unit=1000,
                profile=profile,recalculate_normals=True,limits=LIMITS)
            if normal_report['after']['topologyPassed']:
                repair=normal_report
            else:
                normal_copy=candidate;candidate=None
                try:
                    candidate,repair=repair_blender_copy(normal_copy,mm_per_unit=1000,
                        profile=profile,voxel=VOXEL_REQUEST,limits=LIMITS)
                    repair['precedingNormalsOperation']=normal_report['operations']
                finally:remove_object(normal_copy)
        make_vertices,make_faces=blender_mesh_arrays(candidate,limits=LIMITS)
        measured=assess_mesh(make_vertices,make_faces,mm_per_unit=1000,
                             profile=profile,limits=LIMITS)
        if not measured['topologyPassed']:raise GeometryRejected('MAKE_TOPOLOGY_NOT_ACCEPTED')
        thickness=sampled_thickness(make_vertices,make_faces)
        material=bpy.data.materials.new('MAKE inspection gray');material.diffuse_color=(.50,.53,.57,1)
        candidate.data.materials.clear();candidate.data.materials.append(material)
        # The millimeter coordinate array is shared by both manufacturing files.
        # glTF remains in meters, as required by glTF, with explicit conversion.
        mm=make_vertices*1000
        export_glb('make.glb',[candidate])
        write_stl(out/'make.stl',mm,make_faces);checkpoint(out/'make.stl')
        write_3mf(out/'make.3mf',mm,make_faces);checkpoint(out/'make.3mf')
        make_scene=bpy.data.scenes.new('WORLDIFACT MAKE experimental candidate')
        make_scene.unit_settings.system='METRIC';make_scene.unit_settings.scale_length=1
        make_scene.unit_settings.length_unit='MILLIMETERS';make_scene.collection.objects.link(candidate)
        # A scene with one MAKE object; no GAME duplicate, camera or studio props.
        bpy.data.libraries.write(str((out/'make.blend').resolve()),{make_scene},
                                 path_remap='RELATIVE',fake_user=True,compress=True)
        checkpoint(out/'make.blend')
        bpy.data.scenes.remove(make_scene)
        make_report.update(status='REVIEW_REQUIRED',makeArtifactsExported=True,seamIndexing=seam_indexing,
            repair=repair,makeGeometry=measured,wallThickness=thickness,
            makeTexture='NEUTRAL_INSPECTION_MATERIAL; ORIGINAL_8K_PBR_IS_IN_GAME',
            exportUnits={'game.glb':'meter','make.glb':'meter','make.stl':'millimeter coordinates; STL has no unit field',
                         'make.3mf':'millimeter','make.blend':'meter coordinates; millimeter display'},
            files=[file_evidence(out/name) for name in ('make.glb','make.stl','make.3mf','make.blend')])
    except GeometryRejected as error:
        make_report['refusalReason']=str(error)
    finally:
        if candidate is not None:remove_object(candidate)
        if make_source is not None:remove_object(make_source)
    print_export_set(make_report,{path.name for path in out.iterdir() if path.is_file()})
    json_output('print-qa.json',make_report)
    qa['makeStatus']=make_report['status'];qa['makeArtifactsExported']=make_report['makeArtifactsExported']

    # Eight fixed actual geometry views. Light/camera objects are never exports.
    scene=bpy.context.scene;scene.render.engine='CYCLES';scene.cycles.device='CPU';scene.cycles.samples=8
    scene.render.resolution_x=768;scene.render.resolution_y=960;scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG';scene.render.film_transparent=False
    world=bpy.data.worlds.new('WORLDIFACT neutral inspection world');scene.world=world;world.use_nodes=True
    world.node_tree.nodes.get('Background').inputs['Color'].default_value=(.14,.17,.21,1)
    world.node_tree.nodes.get('Background').inputs['Strength'].default_value=.6
    for name,pos,power in [('Key',(-3,-4,4),1300),('Fill',(3,-2,2),650),('Rim',(1,3,3),1000)]:
        light=bpy.data.lights.new(name,'AREA');light.energy=power*span*span;light.size=span*3
        obj=bpy.data.objects.new(name,light);scene.collection.objects.link(obj)
        obj.location=center+Vector(pos)*span;obj.rotation_euler=(center-obj.location).to_track_quat('-Z','Y').to_euler()
    camera=bpy.data.objects.new('Inspection camera',bpy.data.cameras.new('Inspection camera'))
    scene.collection.objects.link(camera);scene.camera=camera;camera.data.type='ORTHO'
    camera.data.ortho_scale=span*1.35
    original_materials={obj.name:list(obj.data.materials) for obj in meshes}
    clay=bpy.data.materials.new('Inspection neutral clay');clay.diffuse_color=(.52,.55,.60,1)
    for kind in ('pbr','clay'):
        if kind=='clay':
            for obj in meshes:
                obj.data.materials.clear();obj.data.materials.append(clay)
        for view,yaw in [('front',0),('three_quarter',30),('side',90),('back',180)]:
            angle=math.radians(yaw)
            camera.location=center+Vector((math.sin(angle)*3,-math.cos(angle)*3,.12))*span
            camera.rotation_euler=(center-camera.location).to_track_quat('-Z','Y').to_euler()
            path=out/f'{kind}_{view}.png';scene.render.filepath=str(path.resolve())
            bpy.ops.render.render(write_still=True)
            qa['views'][f'{kind}_{view}']={**file_evidence(path),'geometry':'GAME','renderer':'Blender Cycles CPU'}
            checkpoint(path)
    for obj in meshes:
        obj.data.materials.clear()
        for material in original_materials[obj.name]:obj.data.materials.append(material)
    if file_evidence(source)['sha256']!=source_hash:raise ValueError('NATIVE_SOURCE_CHANGED')
    qa['renderStatus']='COMPLETE';json_output('qa.json',qa)


def run_with_diagnostics():
    try:
        main()
    except Exception as error:
        # A private local marker, never a new output artifact. The parent reads
        # only fixed fields after a failed process; all process streams stay
        # suppressed. Unknown exception strings and tracebacks are not saved.
        try:
            if _FAILURE_OUTPUT is not None and _FAILURE_OUTPUT.is_dir() and not _FAILURE_OUTPUT.is_symlink():
                from engine import h100_failure_fields
                raw=json.dumps(h100_failure_fields(error,'BLENDER'),separators=(',',':')).encode()
                if len(raw)<=2048:
                    pending=_FAILURE_OUTPUT/'.h100-failure.tmp'
                    marker=_FAILURE_OUTPUT/'.h100-failure.json'
                    if not marker.exists() and not marker.is_symlink():
                        with pending.open('xb') as stream:
                            stream.write(raw);stream.flush();os.fsync(stream.fileno())
                        pending.replace(marker)
        except Exception:
            pass  # Failure diagnostics cannot hide the original failed exit.
        raise


if __name__=='__main__':run_with_diagnostics()
