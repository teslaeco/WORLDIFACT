"""Read-only, sampled four-view exterior comparison of source and MAKE geometry.

Orthographic first-hit depth is a visibility measure, not Hausdorff distance.
Unchanged source surfaces that became internal to a new solid are not treated as
missing exterior detail. New-only rays, reference projection gaps, outer-envelope
changes and matched outward-facing reference hits are reported separately.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

import numpy as np
from scipy import ndimage
from trimesh.ray.ray_pyembree import RayMeshIntersector

REPO=Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path: sys.path.insert(0,str(REPO))
from tools.print_audit.audit import load_mesh, sha256

VIEWS={'front':(1,1,0,1),'back':(1,-1,0,-1),'left':(0,1,1,-1),'right':(0,-1,1,1)}


def save_plot_checked(fig,path,dpi=170):
    """Make the exact diagnostic plot available only after complete PNG readback."""
    from PIL import Image
    temporary=path.with_name(path.name+'.writing')
    with temporary.open('xb') as stream:
        fig.savefig(stream,format='png',dpi=dpi)
        stream.flush();os.fsync(stream.fileno())
    with Image.open(temporary) as check:
        check.load()
        if check.format!='PNG' or min(check.size)<100:
            raise ValueError('Incomplete diagnostic plot')
    os.replace(temporary,path)


def register_source(vertices, floor_translation_mm, scale):
    """Ground original source and apply the recorded forward export transform."""
    if not 1<=scale<=1.3 or not np.isfinite(floor_translation_mm):
        raise ValueError('Invalid physical registration')
    transformed=np.asarray(vertices,dtype=float).copy()
    source_floor=float(transformed[:,2].min())
    transformed[:,2]-=source_floor
    transformed[:,2]+=floor_translation_mm
    transformed*=scale
    return transformed, source_floor


def ray_grid(bounds, view, width, height):
    if view not in VIEWS or not 32<=width<=512 or not 32<=height<=1024:
        raise ValueError('Invalid view or unbounded ray grid')
    axis, direction, horizontal, horizontal_sign=VIEWS[view]
    bounds=np.asarray(bounds,dtype=float)
    if bounds.shape!=(2,3) or not np.isfinite(bounds).all() or np.any(bounds[1]<=bounds[0]):
        raise ValueError('Invalid physical sampling bounds')
    screen=np.sort(bounds[:,horizontal]*horizontal_sign)
    dx=(screen[1]-screen[0])/width; dz=(bounds[1,2]-bounds[0,2])/height
    xs=screen[0]+(np.arange(width)+.5)*dx
    zs=bounds[0,2]+(np.arange(height)+.5)*dz
    xx,zz=np.meshgrid(xs,zs)
    origins=np.zeros((xx.size,3))
    origins[:,horizontal]=xx.ravel()*horizontal_sign
    origins[:,2]=zz.ravel()
    origins[:,axis]=(bounds[0,axis]-20) if direction==1 else (bounds[1,axis]+20)
    directions=np.zeros_like(origins);directions[:,axis]=direction
    return origins,directions,{'pixelWidthMm':float(dx),'pixelHeightMm':float(dz),
        'pixelAreaMm2':float(dx*dz),'horizontalCoordinateMm':screen.tolist(),
        'verticalCoordinateMm':bounds[:,2].tolist(),'viewAxis':axis,'rayDirection':direction,
        'horizontalAxis':horizontal,'horizontalSign':horizontal_sign}


def cast_first(ray,mesh,origins,directions,view,width,height):
    axis,direction,_,_=VIEWS[view]
    positions=np.full(len(origins),np.nan,dtype=float)
    depth=np.full(len(origins),np.nan,dtype=float)
    facing=np.full(len(origins),np.nan,dtype=float)
    for start in range(0,len(origins),16384):
        hits,ids,triangles=ray.intersects_location(origins[start:start+16384],directions[start:start+16384],multiple_hits=False)
        ids=ids+start
        positions[ids]=hits[:,axis]
        depth[ids]=(hits[:,axis]-origins[ids,axis])*direction
        facing[ids]=mesh.face_normals[triangles,axis]*direction
    return {'depth':depth.reshape(height,width),'position':positions.reshape(height,width),
            'normalDotRay':facing.reshape(height,width)}


def stats(values):
    values=np.asarray(values,dtype=float)
    if not len(values):return {'count':0,'medianAbsoluteMm':None,'p95AbsoluteMm':None,'maximumAbsoluteMm':None,'meanSignedTowardCameraMm':None}
    absolute=np.abs(values)
    return {'count':len(values),'medianAbsoluteMm':float(np.median(absolute)),
            'p95AbsoluteMm':float(np.quantile(absolute,.95)),
            'maximumAbsoluteMm':float(absolute.max()),
            'meanSignedTowardCameraMm':float(values.mean()),
            'medianSignedTowardCameraMm':float(np.median(values)),
            'changedOver1Mm':int(np.count_nonzero(absolute>1)),
            'changedOver3Mm':int(np.count_nonzero(absolute>3))}


def projection_metrics(source,candidate,pixel_area_mm2,source_axis_midpoint,view):
    axis,direction,_,_=VIEWS[view]
    old=np.isfinite(source['depth']);new=np.isfinite(candidate['depth'])
    matched=old&new;added=~old&new;lost=old&~new
    old_envelope=ndimage.binary_fill_holes(old);new_envelope=ndimage.binary_fill_holes(new)
    qualified=old & (source['normalDotRay']<-.1) & ((source['position']-source_axis_midpoint)*direction<0)
    qualified_matched=qualified&new
    signed=source['depth']-candidate['depth']
    union=int((old|new).sum());envelope_union=int((old_envelope|new_envelope).sum())
    old_gaps=old_envelope&~old
    result={'sourceHitPixels':int(old.sum()),'candidateHitPixels':int(new.sum()),
        'matchedHitPixels':int(matched.sum()),'sourceOnlyPixels':int(lost.sum()),'candidateOnlyPixels':int(added.sum()),
        'rawSilhouetteIoU':float(matched.sum()/union) if union else None,
        'filledProjectionEnvelopeIoU':float((old_envelope&new_envelope).sum()/envelope_union) if envelope_union else None,
        'referenceEnclosedProjectionGapPixels':int(old_gaps.sum()),
        'referenceEnclosedProjectionGapsNowHitPixels':int((old_gaps&new).sum()),
        'newHitsBeyondReferenceProjectionEnvelopePixels':int((new&~old_envelope).sum()),
        'newHitsBeyondReferenceProjectionEnvelopeAreaMm2':float((new&~old_envelope).sum()*pixel_area_mm2),
        'sourceProjectionEnvelopeLostPixels':int((old_envelope&~new_envelope).sum()),
        'allMatchedFirstHitDepthChange':stats(signed[matched]),
        'qualifyingOutwardSourceHitPixels':int(qualified.sum()),
        'qualifiedSourceHitsMissingInCandidate':int((qualified&~new).sum()),
        'qualifiedOutwardSurfaceDepthChange':stats(signed[qualified_matched])}
    return result,{'sourceHit':old,'candidateHit':new,'qualifiedSource':qualified,
                   'qualifiedMatched':qualified_matched,'added':added,'lost':lost,
                   'referenceEnclosedGap':old_gaps,'signedChange':signed}


def compare(source_path,candidate_path,repair_path,output,*,width=256,height=512,
            baseline_path=None,baseline_offset_mm=None,baseline_scale=1.0,baseline_label='Previous whole-surface offset MAKE'):
    output.mkdir(parents=True,exist_ok=False)
    repair=json.loads(repair_path.read_text())
    source_sha=sha256(source_path);candidate_sha=sha256(candidate_path)
    if repair.get('sourceSha256')!=source_sha or repair.get('sourceUnchanged') is not True:
        raise ValueError('Source identity does not match candidate repair evidence')
    pinned=next((item for item in repair.get('files',[]) if item.get('name')==candidate_path.name),None)
    if pinned is None or pinned.get('sha256')!=candidate_sha:
        raise ValueError('Candidate bytes do not match repair receipt')
    floor=float(repair['floorTranslationMm']);scale=float(repair.get('exportedScaleFactor',repair.get('scaleFactor',1)))
    source,_=load_mesh(source_path);source.vertices,source_floor=register_source(source.vertices,floor,scale)
    bounds=source.bounds.copy();bounds[0]-=4*scale;bounds[1]+=4*scale
    # Elliptical base top0.7mm plus one0.35mm voxel allowance. This exclusion
    # also removes roughly the lowest millimetre of the feet; it is explicit.
    base_allowance=1.75 if baseline_path else 1.05
    cutoff=(floor+base_allowance)*scale;bounds[0,2]=cutoff
    midpoints=source.bounds.mean(axis=0)
    source_ray=RayMeshIntersector(source)
    sources={};grids={};grid_metadata={};maps={}
    for view in VIEWS:
        origins,directions,meta=ray_grid(bounds,view,width,height)
        sources[view]=cast_first(source_ray,source,origins,directions,view,width,height)
        grids[view]=(origins,directions);grid_metadata[view]=meta
        for key,value in sources[view].items():maps[f'source_{view}_{key}']=value
    del source_ray,source
    result={'method':'FOUR_VIEW_ORTHOGRAPHIC_FIRST_HIT_EXTERIOR_SAMPLING',
        'sourceGameSha256':source_sha,'candidateSha256':candidate_sha,'repairReceiptSha256':sha256(repair_path),
        'sourceGroundingMm':source_floor,'sourceForwardTranslationBeforeScaleMm':floor,'sourceForwardScale':scale,
        'coordinateSpace':'EXPORTED_CANDIDATE_MILLIMETERS_Z_UP','samplingWidth':width,'samplingHeight':height,
        'raysPerView':width*height,'viewCount':4,'sampleBoundsMm':bounds.tolist(),'excludedBelowZMm':cutoff,
        'baseAndLowestFootBandExcluded':True,'orthographicCamerasCalibratedToReferenceImages':False,
        'globalFidelityAccepted':False,'printReady':False,'samplingIsExhaustive':False,
        'qualification':'Only source first hits with normal dot ray < -0.1 on the camera-side half of the registered source enter the qualified outward-surface metric.',
        'limitations':['First-hit depth changes are directional visibility measurements, not nearest-surface or Hausdorff distances.',
          'Reference fragmentation and face winding can exclude samples or expose deeper surfaces; matched-depth changes can include repairs.',
          'Candidate-only rays are reported separately from matched reference surface displacement.',
          'Filled 2D projection envelopes remove enclosed image holes only; they do not reconstruct semantic silhouette intent or prove volumetric filling.',
          'Thin features below pixel spacing can be missed. Material appearance and reference-image likeness are not assessed.'],
        'views':{},'baseline':None}
    candidates=[('candidate',candidate_path,None,None)]
    if baseline_path:
        if baseline_offset_mm is None:raise ValueError('Baseline requires its own physical registration')
        candidates.append(('baseline',baseline_path,float(baseline_offset_mm),float(baseline_scale)))
    for name,path,old_floor,old_scale in candidates:
        mesh,_=load_mesh(path)
        if name=='baseline':
            # Bring baseline back to source coordinates, then into current
            # candidate coordinates. offset is pre-scale, matching repair QA.
            mesh.vertices/=old_scale
            mesh.vertices[:,2]-=old_floor
            mesh.vertices[:,2]+=floor
            mesh.vertices*=scale
        visible_vertices=mesh.vertices[mesh.vertices[:,2]>=cutoff]
        if len(visible_vertices)==0 or np.any(visible_vertices.min(0)<bounds[0]-1e-5) or np.any(visible_vertices.max(0)>bounds[1]+1e-5):
            raise ValueError(f'{name} body clips the bounded sampling field')
        ray=RayMeshIntersector(mesh);view_results={}
        for view in VIEWS:
            first=cast_first(ray,mesh,*grids[view],view,width,height)
            metrics,masks=projection_metrics(sources[view],first,grid_metadata[view]['pixelAreaMm2'],midpoints[VIEWS[view][0]],view)
            view_results[view]={'grid':grid_metadata[view],**metrics}
            for key,value in first.items():maps[f'{name}_{view}_{key}']=value
            for key,value in masks.items():maps[f'{name}_{view}_{key}']=value
        del ray,mesh
        if name=='candidate':result['views']=view_results
        else:result['baseline']={'label':baseline_label,'sha256':sha256(path),'sourceFloorTranslationBeforeScaleMm':old_floor,
                                'sourceScale':old_scale,'views':view_results}
    if sha256(source_path)!=source_sha or sha256(candidate_path)!=candidate_sha:
        raise ValueError('Input identity changed during read-only assessment')
    np.savez_compressed(output/'depth-maps.npz',**maps)
    (output/'fidelity-report.json').write_text(json.dumps(result,indent=2)+'\n')
    plot(output,result,maps)
    plot_normal_relief(output,result,maps)
    return result


def plot(output,result,maps):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,axs=plt.subplots(4,4,figsize=(15,18),constrained_layout=True)
    for col,view in enumerate(VIEWS):
        source=maps[f'source_{view}_depth'];candidate=maps[f'candidate_{view}_depth']
        meta=result['views'][view]['grid'];extent=meta['horizontalCoordinateMm']+meta['verticalCoordinateMm']
        vmin=float(np.nanmin(source));vmax=float(np.nanmax(source))
        for row,data,title in [(0,source,'Original GAME first-hit depth'),(1,candidate,'Core MAKE first-hit depth')]:
            axs[row,col].imshow(data,origin='lower',extent=extent,cmap='gray_r',vmin=vmin,vmax=vmax,aspect='equal')
            axs[row,col].set_facecolor('#163046');axs[row,col].set_title(f'{view}: {title}',fontsize=9)
        added=maps[f'candidate_{view}_added'];lost=maps[f'candidate_{view}_lost'];old=maps[f'candidate_{view}_sourceHit']
        colors=np.zeros((*old.shape,3),dtype=float);colors[:]=[.06,.10,.14];colors[old]=[.64,.70,.75]
        colors[added]=[.15,.9,.4];colors[lost]=[1,.12,.55]
        axs[2,col].imshow(colors,origin='lower',extent=extent,aspect='equal')
        axs[2,col].set_title(f'IoU {result["views"][view]["rawSilhouetteIoU"]:.4f}; green=added, pink=lost',fontsize=9)
        changes=np.where(maps[f'candidate_{view}_qualifiedMatched'],maps[f'candidate_{view}_signedChange'],np.nan)
        im=axs[3,col].imshow(changes,origin='lower',extent=extent,cmap='coolwarm',vmin=-3,vmax=3,aspect='equal')
        axs[3,col].set_facecolor('#163046');axs[3,col].set_title('Qualified exterior depth shift, ±3 mm display',fontsize=9)
        for row in range(4):axs[row,col].set_xlabel('Image horizontal / mm');axs[row,col].set_ylabel('Z / mm')
    fig.colorbar(im,ax=axs[3,:],shrink=.7,label='Candidate movement toward camera / mm; display clipped at ±3')
    fig.suptitle('Actual geometry ray samples — not beauty renders or reference-image fidelity approval',fontsize=14)
    save_plot_checked(fig,output/'four-view-exterior-comparison.png')
    plt.close(fig)


def plot_normal_relief(output,result,maps):
    """Diagnostic headlight intensity from actual first-hit triangle normals."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    names=['source','baseline','candidate'] if result.get('baseline') else ['source','candidate']
    labels={'source':'Original GAME','baseline':(result.get('baseline') or {}).get('label','Previous MAKE'),'candidate':'Candidate MAKE'}
    fig,axs=plt.subplots(len(names),4,figsize=(14,5*len(names)),constrained_layout=True)
    for col,view in enumerate(VIEWS):
        meta=result['views'][view]['grid'];extent=meta['horizontalCoordinateMm']+meta['verticalCoordinateMm']
        for row,name in enumerate(names):
            normal=maps[f'{name}_{view}_normalDotRay']
            # Two-sided neutral material; no invented texture, smoothing or mesh.
            intensity=np.where(np.isfinite(normal),.18+.82*np.abs(normal),np.nan)
            axs[row,col].imshow(intensity,origin='lower',extent=extent,cmap='gray',vmin=0,vmax=1,aspect='equal')
            axs[row,col].set_facecolor('#16293c');axs[row,col].set_title(f'{view}: {labels[name]}',fontsize=10)
            axs[row,col].set_xlabel('Image horizontal / mm');axs[row,col].set_ylabel('Z / mm')
    fig.suptitle('Actual first-hit triangle normals under a camera headlight — diagnostic geometry relief',fontsize=13)
    save_plot_checked(fig,output/'four-view-normal-relief.png');plt.close(fig)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--source-game',required=True,type=Path)
    parser.add_argument('--candidate',required=True,type=Path)
    parser.add_argument('--repair-report',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--width',type=int,default=256);parser.add_argument('--height',type=int,default=512)
    parser.add_argument('--baseline-make',type=Path);parser.add_argument('--baseline-floor-translation-mm',type=float)
    parser.add_argument('--baseline-scale',type=float,default=1)
    parser.add_argument('--baseline-label',default='Previous whole-surface offset MAKE')
    args=parser.parse_args()
    result=compare(args.source_game,args.candidate,args.repair_report,args.output,width=args.width,height=args.height,
                   baseline_path=args.baseline_make,baseline_offset_mm=args.baseline_floor_translation_mm,
                   baseline_scale=args.baseline_scale,baseline_label=args.baseline_label)
    print(json.dumps({'candidate':result['candidateSha256'],'views':{name:{k:r[k] for k in ['rawSilhouetteIoU','filledProjectionEnvelopeIoU','qualifiedOutwardSurfaceDepthChange']} for name,r in result['views'].items()}}))


if __name__=='__main__':main()
