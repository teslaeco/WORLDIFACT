"""Experimental inset interior core with inward surface attachment ribs.

Separate from the frozen section-core control. Original GAME bytes and surface
voxels are preserved. A recessed core can fill the body without placing a convex
outer envelope across every missing panel. This is inferred manufacturing
geometry; independent core, clearance, wall, slicer and visual checks remain gates.
"""
from __future__ import annotations
import argparse
import json
import os
import zipfile
from pathlib import Path
import subprocess
import sys

import numpy as np
from scipy import ndimage
import trimesh

HERE=Path(__file__).resolve().parent
if str(HERE) not in sys.path:sys.path.insert(0,str(HERE))
import section_core as control


def inset_and_attach(envelope,occupied,protected,pitch_mm,setback_mm,max_rib_mm=3.0):
    """Retreat the internal core; attach existing surface points inward only.

    Rib endpoints are the nearest core voxels and original surface voxels. No
    entire outer convex envelope is restored by this step. Hand/thumb air boxes
    are excluded from core/rib inference and receive only declared surface backing.
    """
    if not .5<=setback_mm<=1.8 or not setback_mm<=max_rib_mm<=3.5:
        raise ValueError('Unreviewed inset or inward attachment length')
    distance=ndimage.distance_transform_edt(envelope,sampling=pitch_mm)
    inset=distance>=setback_mm+pitch_mm/2
    inset[protected]=False
    del distance
    if not inset.any():raise ValueError('Inset erased the internal body')
    distance,nearest=ndimage.distance_transform_edt(~inset,sampling=pitch_mm,return_indices=True)
    points=np.argwhere(occupied&~protected)
    values=distance[tuple(points.T)]
    eligible=(values>0)&(values<=max_rib_mm)
    selected=points[eligible]
    destinations=nearest[:,selected[:,0],selected[:,1],selected[:,2]].T
    result=inset.copy()
    max_steps=int(np.ceil(max_rib_mm/pitch_mm))
    for step in range(max_steps+1):
        indices=np.rint(selected+(destinations-selected)*(step/max_steps)).astype(np.int32)
        result[tuple(indices.T)]=True
    report={'coreSetbackRequestedMm':setback_mm,'maximumInwardRibMm':max_rib_mm,
            'insetCoreVoxels':int(inset.sum()),'surfaceVoxelsAttachedInward':int(eligible.sum()),
            'surfaceVoxelsAlreadyInsideInsetCore':int(np.count_nonzero(values==0)),
            'surfaceVoxelsBeyondInwardRibLimit':int(np.count_nonzero(values>max_rib_mm)),
            'maximumMeasuredInwardRibMm':float(values[eligible].max()) if eligible.any() else 0,
            'sourcePixelsAreNotCAD':True}
    del distance,nearest
    return result,report


def save_grid_checked(path, **arrays):
    temporary=path.with_name(path.name+'.writing')
    with temporary.open('xb') as stream:
        np.savez_compressed(stream,**arrays)
        stream.flush();os.fsync(stream.fileno())
    with zipfile.ZipFile(temporary) as archive:
        if archive.testzip() is not None or set(archive.namelist())!={k+'.npy' for k in arrays}:
            raise ValueError('Incomplete compressed grid checkpoint')
    with np.load(temporary,allow_pickle=False) as readback:
        for key,value in arrays.items():
            actual=readback[key]
            if actual.shape!=np.asarray(value).shape or not np.array_equal(actual,value):
                raise ValueError('Grid checkpoint readback mismatch')
    os.replace(temporary,path)


def verify_grid_checkpoint(path):
    """Refuse truncated archives and lost source material before mesh export."""
    required={'solid','occupied','protected','origin','pitch_mm','samples','scale_factor'}
    with zipfile.ZipFile(path) as archive:
        if archive.testzip() is not None or set(archive.namelist())!={k+'.npy' for k in required}:
            raise ValueError('Incomplete grid checkpoint members')
    with np.load(path,allow_pickle=False) as data:
        solid=data['solid'];occupied=data['occupied'];protected=data['protected']
        pitch=float(data['pitch_mm']);origin=data['origin'];scale=float(data['scale_factor'])
        control.validate_grid(solid,pitch,origin)
        if occupied.shape!=solid.shape or protected.shape!=solid.shape:
            raise ValueError('Mismatched source/grid checkpoint shapes')
        if occupied.dtype!=bool or protected.dtype!=bool or not np.all(solid[occupied]):
            raise ValueError('Checkpoint lost original source material')
        if not 1<=scale<=1.3 or data['samples'].ndim!=2 or data['samples'].shape[1]!=3:
            raise ValueError('Invalid checkpoint physical scale or source samples')
    return {'checkpointSha256':control.sha256(path),'checkpointReadbackVerified':True}


def source_voxels(source,cache,pitch):
    if control.sha256(source)!=control.SOURCE_SHA256:raise ValueError('Source identity mismatch')
    if cache:
        if pitch!=.35 or control.sha256(cache)!=control.SOURCE_VOXELS_SHA256:
            raise ValueError('Source voxel cache identity mismatch')
        with np.load(cache,allow_pickle=False) as data:
            occupied=data['occupied'];origin=data['origin'];samples=data['samples']
        cache_sha=control.sha256(cache)
    else:
        scene=trimesh.load_scene(source,file_type='glb',allow_remote=False,resolver={},process=False,skip_materials=True)
        mesh=scene.to_mesh();del scene
        xyz=mesh.vertices*1000;mesh.vertices=np.column_stack((xyz[:,0],-xyz[:,2],xyz[:,1]));del xyz
        mesh.vertices[:,2]-=mesh.bounds[0,2]
        mesh.merge_vertices(merge_tex=True,merge_norm=True);mesh.update_faces(mesh.unique_faces())
        mesh.update_faces(mesh.nondegenerate_faces(height=1e-8));mesh.remove_unreferenced_vertices()
        if len(mesh.faces)>1_100_000 or np.prod(np.ceil(mesh.extents/pitch)+50)>control.MAX_VOXELS:
            raise ValueError('Source resource limit')
        samples=np.vstack((mesh.vertices[::max(1,len(mesh.vertices)//25000)],mesh.triangles_center[::max(1,len(mesh.faces)//25000)]))
        voxel=mesh.voxelized(pitch=pitch,method='subdivide',max_iter=10)
        occupied=np.pad(voxel.matrix,8);origin=voxel.transform[:3,3]-8*pitch
        del mesh,voxel;cache_sha=None
    occupied=np.pad(occupied,12);origin=origin-12*pitch
    control.validate_grid(occupied,pitch,origin)
    return occupied,origin,samples,cache_sha


def grid(source,root,cache=None,*,pitch=.35,setback=1.2,backing=.35,hand_backing=.7,scale=1.0):
    if not pitch<=backing<=.7 or not backing<=hand_backing<=1 or not 1<=scale<=1.3:
        raise ValueError('Unreviewed manufacturing profile')
    root.mkdir(parents=True,exist_ok=False)
    occupied,origin,samples,cache_sha=source_voxels(source,cache,pitch)
    boxes=[[[-55,-35,77],[-29,35,107]],[[29,-35,77],[55,35,107]]]
    protected=control.protected_mask(occupied.shape,pitch,origin,boxes)
    envelope,layers=control.section_envelopes(occupied,pitch,bridge_mm=.7,context_mm=1.4,protected=protected)
    envelope,gap_count=control.fill_short_vertical_core_gaps(envelope,pitch,protected,max_gap_mm=3.5)
    envelope=ndimage.binary_fill_holes(envelope)
    inset,attachment= inset_and_attach(envelope,occupied,protected,pitch,setback)
    del envelope
    skin=ndimage.binary_dilation(occupied,structure=control.sphere_mask(backing,pitch))
    hand_skin=ndimage.binary_dilation(occupied&protected,structure=control.sphere_mask(hand_backing,pitch))
    solid=inset|skin|hand_skin;del inset,skin,hand_skin
    # Fill genuinely enclosed voids and declared short internal interruptions;
    # open panel recesses remain exterior-connected and are not filled globally.
    voids,void_layers=control.enclosed_section_voids(solid,pitch,protected)
    solid|=voids;del voids
    solid,post_gap_count=control.fill_short_vertical_core_gaps(solid,pitch,protected,max_gap_mm=3.5)
    solid=ndimage.binary_fill_holes(solid)
    control.add_base(solid,pitch,origin)
    solid,connections=control.connect_near_fragments(solid,pitch,origin)
    labels,count=ndimage.label(solid);sizes=np.bincount(labels.ravel())[1:];del labels
    if not np.all(solid[occupied]):raise AssertionError('Original surface voxel lost')
    save_grid_checked(root/'core-grid.npz',solid=solid,occupied=occupied,protected=protected,
                        origin=origin,pitch_mm=pitch,samples=samples,scale_factor=scale)
    checkpoint=verify_grid_checkpoint(root/'core-grid.npz')
    (root/'section-fill.json').write_text(json.dumps(layers,indent=2)+'\n')
    control.write_report(root,'RECESSED_CORE_GRID_SAVED',sourceSha256=control.SOURCE_SHA256,
        sourceUnchanged=control.sha256(source)==control.SOURCE_SHA256,sourceVoxelCacheSha256=cache_sha,
        method='INSET_SECTION_CORE_WITH_BOUNDED_INWARD_SURFACE_RIBS',pitchMm=pitch,
        surfaceBackingMm=backing,handBackingMm=hand_backing,scaleFactor=scale,
        contextMm=1.4,sectionConnectivityRadiusMm=.7,sourceSurfaceVoxels=int(occupied.sum()),
        sourceSurfaceVoxelsRetained=int(solid[occupied].sum()),
        sourceBoundProtectedAirBoxesMm=boxes,verticalCoreGapLimitMm=3.5,
        preInsetVerticalGapFillVolumeMm3=gap_count*pitch**3,
        postUnionVerticalGapFillVolumeMm3=post_gap_count*pitch**3,
        enclosedSectionVoidFillVolumeMm3=sum(x['voidAreaMm2'] for x in void_layers)*pitch,
        localConnections=connections,gridComponents=int(count),
        componentVolumesMm3=sorted((sizes*pitch**3*scale**3).tolist(),reverse=True),
        occupiedVoxels=int(solid.sum()),volumeGridMm3=float(solid.sum()*pitch**3*scale**3),
        recessAttachment=attachment,printReady=False,physicalPrintVerified=False,
        inferredInteriorRequiresVisualReview=True,**checkpoint)


def refine(parent,root,radius):
    previous=json.loads((parent/'core-qa.json').read_text())
    verify_grid_checkpoint(parent/'core-grid.npz')
    control.refine(parent,root,radius)
    checkpoint=verify_grid_checkpoint(root/'core-grid.npz')
    control.write_report(root,'RECESSED_CORE_MEASURED_REFINEMENT_SAVED',
                         recessAttachment=previous['recessAttachment'],**checkpoint)


def wrist_load_paths(solid,pitch,origin,scale=1.0):
    """Declare physical wrist cores, without expanding every body surface.

    Four millimetres is the source-specific provisional load-path diameter.
    The 0.35 mm radial allowance accommodates the sampled grid and export
    anti-aliasing. These short cylinders end above the protected thumb regions;
    they are a separate engineering addition, not another thin-chord iteration.
    """
    control.validate_grid(solid,pitch,origin)
    if pitch!=.35 or not 1<=scale<=1.3:
        raise ValueError('Wrist load paths require the reviewed physical grid')
    result=solid.copy();before=int(result.sum())
    x=origin[0]+np.arange(result.shape[0])*pitch
    y=origin[1]+np.arange(result.shape[1])*pitch
    z=origin[2]+np.arange(result.shape[2])*pitch
    height=(z>=107.5)&(z<=115.5)
    if not height.any():raise ValueError('Wrist load paths outside source grid')
    definitions=[]
    for side,cx in [('left',-40.),('right',40.)]:
        disk=(x[:,None]-cx)**2+(y[None,:]+1.)**2<=2.35**2
        if not disk.any():raise ValueError('Wrist load paths outside source grid')
        mask=disk[:,:,None]&height[None,None,:]
        prior=int(result.sum());result|=mask
        definitions.append({'name':side+'-wrist','sourceCenterXYMm':[cx,-1.],
             'sourceZRangeMm':[107.5,115.5],'nominalMinimumCoreDiameterMm':4.*scale,
             'declaredRadiusBeforeScaleMm':2.35,'radialVoxelAllowanceBeforeScaleMm':.35,
             'addedVolumeMm3':(int(result.sum())-prior)*pitch**3*scale**3})
    return result,{'method':'EXPLICIT_SOURCE_BOUND_WRIST_LOAD_PATHS',
          'definitions':definitions,'addedVolumeMm3':(int(result.sum())-before)*pitch**3*scale**3,
          'independentJointContinuityRequired':True,'physicalStrengthVerified':False}


def structural_joints(parent,root):
    previous=json.loads((parent/'core-qa.json').read_text())
    if previous.get('sourceSha256')!=control.SOURCE_SHA256 or previous.get('refinementPass')!=2:
        raise ValueError('Structural stage requires the reviewed two-pass source-bound candidate')
    if previous.get('wristLoadPaths') is not None:
        raise ValueError('Structural wrist stage already applied')
    verify_grid_checkpoint(parent/'core-grid.npz')
    root.mkdir(parents=True,exist_ok=False)
    with np.load(parent/'core-grid.npz',allow_pickle=False) as data:
        arrays={name:data[name] for name in data.files}
    solid,paths=wrist_load_paths(arrays['solid'],float(arrays['pitch_mm']),arrays['origin'],float(arrays['scale_factor']))
    if not np.array_equal(solid[arrays['protected']],arrays['solid'][arrays['protected']]):
        raise ValueError('Wrist reinforcement entered protected hand region')
    arrays['solid']=solid
    save_grid_checked(root/'core-grid.npz',**arrays)
    checkpoint=verify_grid_checkpoint(root/'core-grid.npz')
    (root/'wrist-load-paths.json').write_text(json.dumps(paths,indent=2)+'\n')
    carry={name:previous[name] for name in ['sourceSha256','sourceUnchanged','sourceVoxelCacheSha256',
        'method','pitchMm','surfaceBackingMm','handBackingMm','scaleFactor','contextMm',
        'sectionConnectivityRadiusMm','sourceSurfaceVoxels','sourceSurfaceVoxelsRetained',
        'sourceBoundProtectedAirBoxesMm','refinementPass','recessAttachment']}
    control.write_report(root,'WRIST_LOAD_PATH_GRID_SAVED',**carry,**checkpoint,
        parentGlbSha256=control.sha256(parent/'make.glb'),
        parentRepairReceiptSha256=control.sha256(parent/'repair-qa.json'),
        wristLoadPaths=paths,automaticThinRepairPassesAlreadyUsed=2,
        printReady=False,physicalPrintVerified=False,inferredInteriorRequiresVisualReview=True)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('source',type=Path);parser.add_argument('destination',type=Path)
    parser.add_argument('--source-voxels',type=Path);parser.add_argument('--pitch-mm',type=float,default=.35)
    parser.add_argument('--core-setback-mm',type=float,default=1.2)
    parser.add_argument('--backing-mm',type=float,default=.35);parser.add_argument('--hand-backing-mm',type=float,default=.7)
    parser.add_argument('--scale-factor',type=float,default=1.0)
    parser.add_argument('--phase',choices=['all','grid','surface','thickness','refine','joints'],default='all')
    parser.add_argument('--parent-candidate',type=Path);parser.add_argument('--reinforcement-radius-mm',type=float,default=.9)
    a=parser.parse_args()
    if control.sha256(a.source)!=control.SOURCE_SHA256:raise ValueError('Source identity mismatch')
    if a.phase=='grid':grid(a.source,a.destination,a.source_voxels,pitch=a.pitch_mm,setback=a.core_setback_mm,backing=a.backing_mm,hand_backing=a.hand_backing_mm,scale=a.scale_factor)
    elif a.phase=='surface':
        checkpoint=verify_grid_checkpoint(a.destination/'core-grid.npz')
        control.write_report(a.destination,'GRID_READBACK_VERIFIED',**checkpoint)
        control.surface(a.destination)
    elif a.phase=='thickness':control.thickness(a.destination)
    elif a.phase=='refine':
        if not a.parent_candidate:raise ValueError('Parent candidate required')
        refine(a.parent_candidate,a.destination,a.reinforcement_radius_mm)
    elif a.phase=='joints':
        if not a.parent_candidate:raise ValueError('Parent candidate required')
        structural_joints(a.parent_candidate,a.destination)
    else:
        for phase in ['grid','surface','thickness']:
            command=[sys.executable,__file__,str(a.source),str(a.destination),'--phase',phase,
                     '--pitch-mm',str(a.pitch_mm),'--core-setback-mm',str(a.core_setback_mm),
                     '--backing-mm',str(a.backing_mm),'--hand-backing-mm',str(a.hand_backing_mm),'--scale-factor',str(a.scale_factor)]
            if a.source_voxels:command+=['--source-voxels',str(a.source_voxels)]
            subprocess.run(command,check=True,timeout=1200)


if __name__=='__main__':main()
