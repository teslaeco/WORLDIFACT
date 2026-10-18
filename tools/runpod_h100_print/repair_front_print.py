"""Bounded CPU MAKE derivative, with isolated memory stages and unchanged source.

All source surface voxels are retained. A 1.65 mm solid offset and 0.35 mm
Gaussian corner smoothing intentionally thicken details/close small gaps.
This is a separate static FDM candidate, never automatic print approval.
"""
import argparse,hashlib,json,subprocess,sys
from pathlib import Path
import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree
from skimage.measure import marching_cubes
import trimesh

SOURCE_SHA='a3c41ef62a160415de67458b0015a76350a1d58bab9d6880589bd039dd6377e5'
PITCH=.35
RADIUS=1.65


def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024**2),b''):h.update(b)
    return h.hexdigest()


def checkpoint(root,stage,**values):
    path=root/'repair-qa.json'
    report=json.loads(path.read_text()) if path.exists() else {}
    report.update(stage=stage,**values);path.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'stage':stage,**values}),flush=True)
    return report


def grid(source,root):
    assert digest(source)==SOURCE_SHA
    root.mkdir(exist_ok=False)
    scene=trimesh.load_scene(source,file_type='glb',allow_remote=False,resolver={},process=False,skip_materials=True)
    mesh=scene.to_mesh();del scene
    v=mesh.vertices*1000;mesh.vertices=np.column_stack((v[:,0],-v[:,2],v[:,1]));del v
    mesh.vertices[:,2]-=mesh.bounds[0,2]
    mesh.merge_vertices(merge_tex=True,merge_norm=True)
    before=len(mesh.faces);mesh.update_faces(mesh.unique_faces());duplicates=before-len(mesh.faces)
    before=len(mesh.faces);mesh.update_faces(mesh.nondegenerate_faces(height=1e-8));degenerate=before-len(mesh.faces)
    mesh.remove_unreferenced_vertices()
    assert len(mesh.faces)<=1_100_000 and np.isfinite(mesh.vertices).all()
    axes=np.ceil(mesh.extents/PITCH).astype(int)+18;assert int(np.prod(axes))<=80_000_000
    checkpoint(root,'SOURCE_CHECKED',sourceSha256=SOURCE_SHA,sourceUnchanged=True,printReady=False,
        method='ALL_SURFACE_VOXELS_OFFSET_ENCLOSED_VOID_FILL_AND_GAUSSIAN_CORNERS',pitchMm=PITCH,
        thickeningRadiusMm=RADIUS,surfaceSmoothingSigmaMm=PITCH,gridIsNotExactCAD=True,
        intendedChange='Thicken small details and close narrow gaps in a separate static FDM derivative.',
        cavityFillingApplied=True,textureChanged=False,manufacturingCopyHasNeutralMaterial=True,
        sourceTriangles=len(mesh.faces),exactDuplicateFacesRemoved=duplicates,degenerateFacesRemoved=degenerate,
        sourceDimensionsMm=mesh.extents.tolist(),sourceWatertight=bool(mesh.is_watertight))
    samples=np.vstack((mesh.vertices[::max(1,len(mesh.vertices)//25000)],mesh.triangles_center[::max(1,len(mesh.faces)//25000)]))
    voxel=mesh.voxelized(pitch=PITCH,method='subdivide',max_iter=10)
    occupied=np.pad(voxel.matrix,8,constant_values=False);origin=voxel.transform[:3,3]-8*PITCH
    del voxel,mesh
    checkpoint(root,'SOURCE_VOXELIZED',gridShape=list(occupied.shape),sourceSurfaceVoxels=int(occupied.sum()))
    distance=ndimage.distance_transform_edt(~occupied,sampling=PITCH);solid=distance<=RADIUS;del distance
    solid=ndimage.binary_fill_holes(solid)
    retained=int(np.count_nonzero(solid[occupied]));assert retained==int(occupied.sum())
    labels,n=ndimage.label(solid,structure=ndimage.generate_binary_structure(3,1));del labels
    np.savez_compressed(root/'voxel-solid.npz',solid=solid,occupied=occupied,origin=origin,samples=samples)
    checkpoint(root,'GRID_SAVED',sourceSurfaceVoxelsRetained=retained,sourceSurfaceVoxelsTotal=retained,
        gridComponents=int(n),occupiedVolumeMm3=float(solid.sum()*PITCH**3))


def surface(root):
    with np.load(root/'voxel-solid.npz') as archive:
        solid=archive['solid'];occupied=archive['occupied'];origin=archive['origin'];samples=archive['samples']
    # A separate static display base reinforces the measured sole defect and
    # gives both feet a common flat bed-contact surface. Source voxels remain.
    solid=np.pad(solid,8,constant_values=False);occupied=np.pad(occupied,8,constant_values=False)
    origin=origin-8*PITCH
    xs=origin[0]+np.arange(solid.shape[0])*PITCH
    ys=origin[1]+np.arange(solid.shape[1])*PITCH
    zs=origin[2]+np.arange(solid.shape[2])*PITCH
    ellipse=(xs[:,None]/35)**2+(ys[None,:]/30)**2<=1
    layers=(zs>=-2.1)&(zs<=1.4)
    solid|=ellipse[:,:,None]&layers[None,None,:]
    patch_file=root/'reinforcements.json'
    patches=json.loads(patch_file.read_text()) if patch_file.exists() else {'centersMmBeforeGrounding':[],'radiusMm':2.0}
    assert len(patches['centersMmBeforeGrounding'])<=10000 and patches['radiusMm']==2.0
    for center in patches['centersMmBeforeGrounding']:
        center=np.asarray(center,dtype=float);assert center.shape==(3,) and np.isfinite(center).all()
        low=np.maximum(0,np.floor((center-2.0-origin)/PITCH).astype(int))
        high=np.minimum(solid.shape,np.ceil((center+2.0-origin)/PITCH).astype(int)+1)
        xx=xs[low[0]:high[0]]-center[0];yy=ys[low[1]:high[1]]-center[1];zz=zs[low[2]:high[2]]-center[2]
        ball=xx[:,None,None]**2+yy[None,:,None]**2+zz[None,None,:]**2<=4.0
        solid[low[0]:high[0],low[1]:high[1],low[2]:high[2]]|=ball
    checkpoint(root,'LOCAL_REINFORCEMENTS_ADDED',reinforcementCount=len(patches['centersMmBeforeGrounding']),reinforcementRadiusMm=2.0)
    checkpoint(root,'BASE_ADDED',base={'shape':'ellipse','widthMm':70,'depthMm':60,'heightMm':3.5,
        'zMinimumBeforeGroundingMm':-2.1,'zMaximumBeforeGroundingMm':1.4,
        'reason':'Reinforce the measured sole defect and provide stable common bed contact.'})
    field=ndimage.gaussian_filter(solid.astype(np.float32),sigma=1.0);del solid
    assert bool(np.all(field[occupied]>=.5)),'SMOOTHING_LOST_SOURCE_VOXELS'
    retained=int(occupied.sum());del occupied
    inside=field>=.5
    filled=ndimage.binary_fill_holes(inside)
    extra=filled & ~inside
    field[extra]=1.0
    checkpoint(root,'SMOOTHED_VOIDS_FILLED',filledSmoothingVoidVoxels=int(extra.sum()))
    del inside,filled,extra
    vertices,faces,_,_=marching_cubes(field,level=.5,spacing=(PITCH,)*3,allow_degenerate=False);del field
    vertices+=origin
    candidate=trimesh.Trimesh(vertices=vertices,faces=faces,process=True,validate=True);del vertices,faces
    candidate.fix_normals(multibody=True)
    components=trimesh.graph.connected_components(candidate.face_adjacency,nodes=np.arange(len(candidate.faces)),min_len=1)
    topology=bool(candidate.is_watertight and candidate.is_winding_consistent and candidate.volume>0 and len(components)==1)
    distances=cKDTree(candidate.vertices).query(samples)[0]
    reverse=cKDTree(samples).query(candidate.vertices[::max(1,len(candidate.vertices)//25000)])[0]
    checkpoint(root,'SURFACE_REBUILT',sourceSurfaceVoxelsRetainedAfterSmoothing=retained,
        triangles=len(candidate.faces),vertices=len(candidate.vertices),componentCount=len(components),
        watertight=bool(candidate.is_watertight),consistentWinding=bool(candidate.is_winding_consistent),
        positiveSignedVolume=bool(candidate.volume>0),volumeMm3=float(candidate.volume),dimensionsMm=candidate.extents.tolist(),boundsMmBeforeGrounding=candidate.bounds.tolist(),
        sourceToNewSampledVertexDistanceMaxMm=float(distances.max()),newToSourceSampledPointDistanceMaxMm=float(reverse.max()),
        distanceIsExhaustive=False,topologyPassed=topology,
        selfIntersectionAssessment='Lewiner grid isosurface construction; no separate exhaustive triangle-pair test.')
    assert topology and len(candidate.faces)<=2_000_000,'MAKE_TOPOLOGY_OR_RESOURCE_LIMIT'
    floor=float(candidate.bounds[0,2]);candidate.vertices[:,2]-=floor
    candidate.export(root/'make.stl')
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runpod_worker'))
    from print_artifacts import write_3mf
    # Generate 3MF after GLB so each primary mesh can be checkpointed independently.
    mm_vertices=candidate.vertices.copy();mm_faces=candidate.faces.copy()
    v=candidate.vertices/1000;candidate.vertices=np.column_stack((v[:,0],v[:,2],-v[:,1]));del v
    candidate.export(root/'make.glb')
    write_3mf(root/'make.3mf',mm_vertices,mm_faces)
    checkpoint(root,'FILES_EXPORTED',floorTranslationMm=-floor,
        files=[{'name':p.name,'bytes':p.stat().st_size,'sha256':digest(p)} for p in (root/'make.stl',root/'make.3mf',root/'make.glb')])


def thickness(root):
    from trimesh.ray.ray_pyembree import RayMeshIntersector
    if (root/'make.glb').exists():
        scene=trimesh.load_scene(root/'make.glb',process=False,skip_materials=True)
        mesh=scene.to_mesh();del scene
        v=mesh.vertices*1000;mesh.vertices=np.column_stack((v[:,0],-v[:,2],v[:,1]));del v
    else:
        mesh=trimesh.load_mesh(root/'make.stl',file_type='stl',process=True)
    ray=RayMeshIntersector(mesh)
    selected=np.arange(len(mesh.faces),dtype=int)
    normals=mesh.face_normals[selected];centers=mesh.triangles_center[selected];starts=centers-normals*.002
    lengths=[];bad=[];missing=0
    for start in range(0,len(selected),8192):
        pts,indices,_=ray.intersects_location(starts[start:start+8192],-normals[start:start+8192],multiple_hits=False)
        values=np.linalg.norm(pts-starts[start:start+8192][indices],axis=1)+.002
        lengths.extend(values);bad.extend(((centers[start:start+8192][indices[values<2.5]]+pts[values<2.5])/2).tolist())
        missing+=len(starts[start:start+8192])-len(indices)
    values=np.array(lengths)
    wall={'method':'DETERMINISTIC_FACE_NORMAL_INTERIOR_CHORDS_EMBREE','samplesRequested':len(selected),
        'validHits':len(values),'missingHits':missing,'thresholdMm':2.5,
        'minimumSampledMm':float(values.min()) if len(values) else None,
        'firstPercentileMm':float(np.quantile(values,.01)) if len(values) else None,
        'samplesBelowThreshold':int(np.count_nonzero(values<2.5)),'allFaceCentroidsChecked':True,'exhaustive':False,
        'status':'FAIL_SAMPLED' if np.any(values<2.5) else 'NO_LOW_SAMPLES_NOT_CERTIFICATION'}
    (root/'thin-samples.json').write_text(json.dumps({'chordMidpointsMmAfterGrounding':bad},indent=2)+'\n')
    checkpoint(root,'CPU_REPAIR_COMPLETED',wallThickness=wall)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source');p.add_argument('destination');p.add_argument('--phase',choices=['all','grid','surface','thickness'],default='all');a=p.parse_args()
    source,root=Path(a.source),Path(a.destination)
    if a.phase=='all':
        for phase in ('grid','surface','thickness'):
            subprocess.run([sys.executable,__file__,str(source),str(root),'--phase',phase],check=True,timeout=1200)
        assert digest(source)==SOURCE_SHA
    elif a.phase=='grid':grid(source,root)
    elif a.phase=='surface':surface(root)
    else:thickness(root)
