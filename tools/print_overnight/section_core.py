"""Source-preserving, bounded section-core reconstruction for static FDM figures.

This is an explicit manufacturing derivative. The section envelope is an inferred
inner body, not recovered CAD. Never use a global convex hull, discard components,
or call a watertight mesh print-ready. Intentional air gaps can be protected in
physical millimetres. Source textures and original bytes are never edited.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree
from skimage.measure import marching_cubes
from skimage.morphology import convex_hull_image, disk
import trimesh

SOURCE_SHA256 = 'a3c41ef62a160415de67458b0015a76350a1d58bab9d6880589bd039dd6377e5'
MAX_VOXELS = 90_000_000
SOURCE_VOXELS_SHA256 = 'a791c3d94908e9996b8608e9ac11f1c04504a97da7accfea4957b1a586edca95'


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def write_report(root: Path, stage: str, **fields):
    path = root / 'core-qa.json'
    report = json.loads(path.read_text()) if path.exists() else {}
    report.update(stage=stage, **fields)
    path.write_text(json.dumps(report, indent=2) + '\n')
    (root / 'repair-qa.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({'stage': stage, **fields}), flush=True)
    return report


def validate_grid(occupied, pitch_mm, origin_mm):
    if occupied.ndim != 3 or occupied.dtype != bool:
        raise ValueError('A three-dimensional boolean surface grid is required')
    if occupied.size > MAX_VOXELS or not 0.1 <= pitch_mm <= 1.0:
        raise ValueError('Grid resolution/resource limit')
    if np.asarray(origin_mm).shape != (3,) or not np.isfinite(origin_mm).all():
        raise ValueError('Invalid physical grid origin')
    if not occupied.any():
        raise ValueError('Empty source surface')
    for axis in range(3):
        if occupied.take(0, axis=axis).any() or occupied.take(-1, axis=axis).any():
            raise ValueError('Surface touches grid border; physical padding required')


def protected_mask(shape, pitch_mm, origin_mm, boxes):
    result = np.zeros(shape, dtype=bool)
    for box in boxes:
        lower, upper = np.asarray(box, dtype=float)
        if lower.shape != (3,) or not np.isfinite([lower, upper]).all() or np.any(lower >= upper):
            raise ValueError('Invalid protected-air box')
        lo = np.maximum(0, np.ceil((lower - origin_mm) / pitch_mm).astype(int))
        hi = np.minimum(shape, np.floor((upper - origin_mm) / pitch_mm).astype(int) + 1)
        if np.all(lo < hi):
            result[tuple(slice(a, b) for a, b in zip(lo, hi))] = True
    return result


def section_envelopes(occupied, pitch_mm, *, bridge_mm=0.7, context_mm=1.4,
                      minimum_points=4, protected=None):
    """Fill per-part horizontal envelopes; retain all input surface samples.

    Only neighbouring layers establish connectivity. Disconnected limbs do not
    share a hull. Protected voxels keep the original surface and intentional air.
    This operation can close concavities within a part, so it is explicitly a
    geometry change requiring visual acceptance, not a generic hole repair.
    """
    if bridge_mm < 0 or context_mm < 0 or bridge_mm > 2 or context_mm > 4:
        raise ValueError('Unbounded section grouping is forbidden')
    radius = int(math.ceil(bridge_mm / pitch_mm))
    half_window = int(math.ceil(context_mm / pitch_mm))
    structure = disk(radius)
    result = occupied.copy()
    measurements = []
    for z in range(occupied.shape[2]):
        section = occupied[:, :, z]
        if not section.any():
            continue
        context = occupied[:, :, max(0, z - half_window):min(occupied.shape[2], z + half_window + 1)].any(axis=2)
        connected = ndimage.binary_dilation(context, structure=structure) if radius else context
        labels, count = ndimage.label(connected)
        candidate = section.copy()
        parts = 0
        for label, roi in enumerate(ndimage.find_objects(labels), start=1):
            if roi is None:
                continue
            local = section[roi] & (labels[roi] == label)
            if local.sum() < minimum_points:
                continue
            coordinates = np.argwhere(local)
            if np.any(np.ptp(coordinates, axis=0) < 1):
                continue
            # Hull of ORIGINAL section points, not the dilated connectivity mask.
            # Thus grouping dilation itself never becomes a swollen outer surface.
            candidate[roi] |= convex_hull_image(local, include_borders=True)
            parts += 1
        if protected is not None:
            candidate[protected[:, :, z]] = section[protected[:, :, z]]
        result[:, :, z] = candidate
        measurements.append({'layer': z, 'parts': parts,
                             'sourceAreaMm2': float(section.sum() * pitch_mm ** 2),
                             'filledAreaMm2': float(np.count_nonzero(candidate & ~section) * pitch_mm ** 2)})
    if not np.all(result[occupied]):
        raise AssertionError('Source surface samples were lost')
    return result, measurements


def enclosed_section_voids(solid, pitch_mm, protected=None):
    """Actual enclosed planar holes, not empty space between disconnected limbs."""
    areas = []
    mask = np.zeros_like(solid)
    for z in range(solid.shape[2]):
        void = ndimage.binary_fill_holes(solid[:, :, z]) & ~solid[:, :, z]
        if protected is not None:
            void &= ~protected[:, :, z]
        mask[:, :, z] = void
        if void.any():
            areas.append({'layer': z, 'voidAreaMm2': float(void.sum() * pitch_mm ** 2)})
    return mask, areas


def fill_short_vertical_core_gaps(solid, pitch_mm, protected, max_gap_mm=3.5):
    """Join short internal material interruptions; preserve long limb corridors.

    A pure vertical closing only adds material between occupied samples already
    above and below a point, within the declared distance. Protected hand air is
    untouched. This addresses open horizontal torso bands, which per-plane
    nested-hole detection cannot see.
    """
    if not 0 <= max_gap_mm <= 4:
        raise ValueError('Unbounded vertical gap filling is forbidden')
    steps=int(math.floor(max_gap_mm/pitch_mm))+1
    closed=ndimage.binary_closing(solid,structure=np.ones((1,1,steps),dtype=bool))
    added=closed & ~solid & ~protected
    count=int(added.sum())
    return solid | added, count


def sphere_mask(radius_mm, pitch_mm):
    extent = int(math.ceil(radius_mm / pitch_mm))
    axis = np.arange(-extent, extent + 1) * pitch_mm
    return (axis[:, None, None] ** 2 + axis[None, :, None] ** 2 + axis[None, None, :] ** 2) <= radius_mm ** 2 + 1e-12


def add_base(solid, pitch_mm, origin_mm, *, width_mm=70, depth_mm=60, z_min_mm=-3, z_max_mm=0.7):
    xs = origin_mm[0] + np.arange(solid.shape[0]) * pitch_mm
    ys = origin_mm[1] + np.arange(solid.shape[1]) * pitch_mm
    zs = origin_mm[2] + np.arange(solid.shape[2]) * pitch_mm
    ellipse = (xs[:, None] / (width_mm / 2)) ** 2 + (ys[None, :] / (depth_mm / 2)) ** 2 <= 1
    height = (zs >= z_min_mm) & (zs <= z_max_mm)
    if not height.any() or zs[0] >= z_min_mm:
        raise ValueError('Insufficient padding below base')
    solid |= ellipse[:, :, None] & height[None, None, :]
    return solid


def connect_near_fragments(solid, pitch_mm, origin_mm, *, max_gap_mm=1.05, radius_mm=0.9):
    """Join retained close fragments with explicitly reported local capsules."""
    labels, count = ndimage.label(solid)
    sizes = np.bincount(labels.ravel()); sizes[0] = 0
    if count > 64:
        raise ValueError('Too many disconnected parts for bounded local repair')
    if count <= 1:
        return solid, []
    main = int(sizes.argmax())
    main_mask = labels == main
    boundary = main_mask & ~ndimage.binary_erosion(main_mask)
    main_points = np.argwhere(boundary)
    tree = cKDTree(main_points)
    repairs = []
    for label in range(1, count + 1):
        if label == main:
            continue
        points = np.argwhere(labels == label)
        distances, indices = tree.query(points)
        nearest = int(distances.argmin())
        gap = float(distances[nearest] * pitch_mm)
        start = points[nearest] * pitch_mm + origin_mm
        end = main_points[indices[nearest]] * pitch_mm + origin_mm
        record = {'componentVoxels': len(points), 'gapMm': gap, 'radiusMm': radius_mm,
                  'startMm': start.tolist(), 'endMm': end.tolist(), 'connected': gap <= max_gap_mm}
        repairs.append(record)
        if gap > max_gap_mm:
            continue
        lo = np.maximum(0, np.floor((np.minimum(start,end)-radius_mm-origin_mm)/pitch_mm).astype(int))
        hi = np.minimum(solid.shape, np.ceil((np.maximum(start,end)+radius_mm-origin_mm)/pitch_mm).astype(int)+1)
        coordinates = np.stack(np.meshgrid(*[np.arange(a,b)*pitch_mm+origin_mm[i] for i,(a,b) in enumerate(zip(lo,hi))],indexing='ij'),axis=-1)
        vector = end-start
        parameter = np.clip(np.sum((coordinates-start)*vector,axis=-1)/np.dot(vector,vector),0,1)
        distance = np.linalg.norm(coordinates-(start+parameter[...,None]*vector),axis=-1)
        solid[tuple(slice(a,b) for a,b in zip(lo,hi))] |= distance <= radius_mm
    return solid, repairs


def build_grid(source, destination, source_voxels=None, pitch_mm=0.35, backing_mm=0.35, hand_backing_mm=0.7, scale_factor=1.0):
    if sha256(source) != SOURCE_SHA256:
        raise ValueError('This reviewed humanoid profile is bound to the original GAME hash')
    destination.mkdir(parents=True, exist_ok=False)
    if source_voxels:
        # Existing voxel caches are geometric input, not authority. A companion
        # QA receipt plus source hash must establish their provenance.
        with np.load(source_voxels, allow_pickle=False) as data:
            occupied = data['occupied']; origin = data['origin']; samples = data['samples']
        if occupied.shape != (275, 161, 588) or int(occupied.sum()) != 526926 or pitch_mm != 0.35:
            raise ValueError('Reviewed source voxel cache identity mismatch')
        cache_sha = sha256(source_voxels)
        if cache_sha != SOURCE_VOXELS_SHA256:
            raise ValueError('Original voxel cache SHA256 mismatch')
    else:
        scene = trimesh.load_scene(source, file_type='glb', allow_remote=False,
                                   resolver={}, process=False, skip_materials=True)
        mesh = scene.to_mesh(); del scene
        xyz = mesh.vertices * 1000
        mesh.vertices = np.column_stack((xyz[:, 0], -xyz[:, 2], xyz[:, 1])); del xyz
        mesh.vertices[:, 2] -= mesh.bounds[0, 2]
        mesh.merge_vertices(merge_tex=True, merge_norm=True)
        mesh.update_faces(mesh.unique_faces())
        mesh.update_faces(mesh.nondegenerate_faces(height=1e-8))
        mesh.remove_unreferenced_vertices()
        if len(mesh.faces) > 1_100_000:
            raise ValueError('Source face limit')
        if np.prod(np.ceil(mesh.extents / pitch_mm) + 50) > MAX_VOXELS:
            raise ValueError('Source grid limit')
        samples = np.vstack((mesh.vertices[::max(1, len(mesh.vertices) // 25000)],
                             mesh.triangles_center[::max(1, len(mesh.faces) // 25000)]))
        voxel = mesh.voxelized(pitch=pitch_mm, method='subdivide', max_iter=10)
        occupied = np.pad(voxel.matrix, 8)
        origin = voxel.transform[:3, 3] - 8 * pitch_mm
        del voxel, mesh
        cache_sha = None
    occupied = np.pad(occupied, 12)
    origin = origin - 12 * pitch_mm
    validate_grid(occupied, pitch_mm, origin)
    # Original curled fingers/thumb spaces are intentional, unlike chest/limb
    # wall cavities. This explicit, source-bound anatomical region is audited.
    boxes = [[[-55, -35, 77], [-29, 35, 107]], [[29, -35, 77], [55, 35, 107]]]
    protected = protected_mask(occupied.shape, pitch_mm, origin, boxes)
    core, layers = section_envelopes(occupied, pitch_mm, bridge_mm=0.7,
                                    context_mm=1.4, protected=protected)
    # Small one-voxel backing, not the previous 1.65 mm whole-model expansion.
    if not pitch_mm <= backing_mm <= 0.7 or not backing_mm <= hand_backing_mm <= 1.0 or not 1 <= scale_factor <= 1.3:
        raise ValueError('Unreviewed surface backing or manufacturing scale')
    skin = ndimage.binary_dilation(occupied, structure=sphere_mask(backing_mm, pitch_mm))
    hand_skin = ndimage.binary_dilation(occupied & protected, structure=sphere_mask(hand_backing_mm, pitch_mm))
    solid = core | skin | hand_skin
    solid, vertical_gap_voxels = fill_short_vertical_core_gaps(solid, pitch_mm, protected)
    voids, before_voids = enclosed_section_voids(solid, pitch_mm, protected)
    solid |= voids
    solid = ndimage.binary_fill_holes(solid)
    source_count = int(occupied.sum())
    retained = int(solid[occupied].sum())
    assert retained == source_count
    add_base(solid, pitch_mm, origin)
    solid, connections = connect_near_fragments(solid, pitch_mm, origin)
    labels, components = ndimage.label(solid)
    sizes = np.bincount(labels.ravel())[1:]; del labels
    residual, after_voids = enclosed_section_voids(solid, pitch_mm, protected)
    del residual
    np.savez_compressed(destination / 'core-grid.npz', solid=solid, occupied=occupied,
                        protected=protected, origin=origin, pitch_mm=pitch_mm, samples=samples,scale_factor=scale_factor)
    (destination / 'section-fill.json').write_text(json.dumps(layers, indent=2) + '\n')
    write_report(destination, 'CORE_GRID_SAVED', sourceSha256=SOURCE_SHA256,
                 sourceUnchanged=sha256(source) == SOURCE_SHA256, sourceVoxelCacheSha256=cache_sha,
                 method='PER_PART_HORIZONTAL_SECTION_ENVELOPES_WITH_PROTECTED_AIR',
                 pitchMm=pitch_mm, surfaceBackingMm=backing_mm, handBackingMm=hand_backing_mm, scaleFactor=scale_factor, localConnections=connections, contextMm=1.4,
                 sectionConnectivityRadiusMm=0.7, sourceSurfaceVoxels=source_count,
                 sourceSurfaceVoxelsRetained=retained, occupiedVoxels=int(solid.sum()),
                 volumeGridMm3=float(solid.sum() * pitch_mm ** 3), gridComponents=int(components),
                 componentVolumesMm3=sorted((sizes * pitch_mm ** 3).tolist(), reverse=True),
                 sourceBoundProtectedAirBoxesMm=boxes, verticalCoreGapLimitMm=3.5, filledVerticalGapVolumeMm3=vertical_gap_voxels*pitch_mm**3,
                 filledEnclosedSectionVoidVolumeMm3=sum(x['voidAreaMm2'] for x in before_voids)*pitch_mm,
                 residualEnclosedSectionVoidLayers=after_voids,
                 printReady=False, physicalPrintVerified=False, inferredInteriorRequiresVisualReview=True)


def surface(destination):
    with np.load(destination / 'core-grid.npz', allow_pickle=False) as data:
        solid=data['solid']; occupied=data['occupied']; origin=data['origin']; pitch=float(data['pitch_mm']); samples=data['samples']; scale=float(data['scale_factor'])
    # Modest anti-aliasing below 0.2 mm; retain every measured source voxel.
    field = ndimage.gaussian_filter(solid.astype(np.float32), sigma=0.5)
    field[occupied] = np.maximum(field[occupied], 0.55)
    del solid, occupied
    vertices, faces, _, _ = marching_cubes(field, level=0.5, spacing=(pitch,)*3, allow_degenerate=False)
    del field
    vertices += origin
    mesh = trimesh.Trimesh(vertices=vertices, faces=faces, process=True, validate=True)
    del vertices, faces
    mesh.fix_normals(multibody=True)
    components = trimesh.graph.connected_components(mesh.face_adjacency, nodes=np.arange(len(mesh.faces)), min_len=1)
    volumes=[]
    for ids in components:
        part=mesh.submesh([ids],append=True)
        volumes.append(float(part.volume)); del part
    if len(mesh.faces) > 3_000_000:
        raise ValueError('Surface face resource limit')
    # Report detached geometry rather than silently selecting the largest body.
    topology = bool(mesh.is_watertight and mesh.is_winding_consistent and all(v>0 for v in volumes))
    distance = cKDTree(mesh.vertices).query(samples)[0]
    floor = float(mesh.bounds[0, 2]); mesh.vertices[:, 2] -= floor
    mesh.vertices *= scale
    write_report(destination, 'CORE_SURFACE_EXPORTED', triangles=len(mesh.faces), vertices=len(mesh.vertices),
                 watertight=bool(mesh.is_watertight), consistentWinding=bool(mesh.is_winding_consistent),
                 topologyPassed=topology, connectedBodyCount=len(components), componentCount=len(components),
                 positiveSignedVolume=all(v>0 for v in volumes),
                 componentVolumesMm3=sorted([v*scale**3 for v in volumes],reverse=True), volumeMm3=float(mesh.volume),
                 eulerNumber=int(mesh.euler_number), dimensionsMm=mesh.extents.tolist(),
                 floorTranslationMm=-floor, exportedScaleFactor=scale, physicalSourceZTransform='(sourceZ + floorTranslationMm) * exportedScaleFactor', sourceToNewSampledVertexDistanceP95Mm=float(np.quantile(distance,.95))*scale,
                 sourceToNewSampledVertexDistanceMaxMm=float(distance.max())*scale,
                 distanceIsExhaustive=False, smoothingSigmaMm=0.5*pitch*scale,
                 intendedGeometryChange='Inner body cores, small local surface backing, separate stable base.')
    if not topology:
        raise ValueError('Reconstructed surface failed closure/orientation; no acceptable print export')
    mesh.export(destination / 'make.stl')
    mm_vertices=mesh.vertices.copy(); mm_faces=mesh.faces.copy()
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runpod_worker'))
    from print_artifacts import write_3mf
    write_3mf(destination/'make.3mf', mm_vertices, mm_faces)
    xyz=mesh.vertices/1000; mesh.vertices=np.column_stack((xyz[:,0],xyz[:,2],-xyz[:,1])); del xyz
    mesh.export(destination / 'make.glb')
    files=[{'name':p.name,'bytes':p.stat().st_size,'sha256':sha256(p)} for p in (destination/'make.stl', destination/'make.3mf',destination/'make.glb')]
    write_report(destination, 'PRIMARY_FILES_SAVED', files=files)


def refine(parent, destination, radius_mm=0.9):
    """Bounded, additive support only at actually measured short chords."""
    report=json.loads((parent/'core-qa.json').read_text())
    if report.get('sourceSha256')!=SOURCE_SHA256 or report.get('sourceUnchanged') is not True:
        raise ValueError('Parent source evidence mismatch')
    refinement=int(report.get('refinementPass',0))+1
    if refinement>2 or not .8<=radius_mm<=1.1:
        raise ValueError('Bounded refinement limit')
    wall=report.get('wallThickness',{})
    if wall.get('status')!='FAIL_SAMPLED' or wall.get('thresholdMm')!=1.35:
        raise ValueError('No measured thin-wall failure to repair')
    points=np.asarray(json.loads((parent/'thin-samples.json').read_text())['chordMidpointsMmAfterGrounding'],dtype=float)
    if points.ndim!=2 or points.shape[1]!=3 or not 1<=len(points)<=100000 or not np.isfinite(points).all():
        raise ValueError('Invalid or unbounded local reinforcement samples')
    destination.mkdir(parents=True,exist_ok=False)
    with np.load(parent/'core-grid.npz',allow_pickle=False) as data:
        values={key:data[key] for key in data.files}
    solid=values['solid'];pitch=float(values['pitch_mm']);origin=values['origin'];scale=float(values['scale_factor'])
    source_points=points/scale-np.array([0,0,report['floorTranslationMm']])
    indices=np.rint((source_points-origin)/pitch).astype(int)
    if np.any(indices<0) or np.any(indices>=solid.shape):
        raise ValueError('Measured reinforcement outside reviewed grid')
    seeds=np.zeros_like(solid);seeds[tuple(indices.T)]=True
    distance=ndimage.distance_transform_edt(~seeds,sampling=pitch)
    added=distance<=radius_mm/scale
    before=int(solid.sum());solid|=added;del distance,added,seeds
    solid, vertical_gap_voxels=fill_short_vertical_core_gaps(solid,pitch,values['protected'])
    voids,_=enclosed_section_voids(solid,pitch,values['protected']);solid|=voids;del voids
    solid=ndimage.binary_fill_holes(solid);values['solid']=solid
    if not np.all(solid[values['occupied']]):raise AssertionError('Lost original surface')
    np.savez_compressed(destination/'core-grid.npz',**values)
    (destination/'local-reinforcement.json').write_text(json.dumps({
        'radiusMmInExport':radius_mm,'measuredChordCount':len(points),'sourceCentersMm':source_points.tolist(),
        'parentGlbSha256':sha256(parent/'make.glb'),'parentThicknessReportSha256':sha256(parent/'core-qa.json')},indent=2)+'\n')
    carry={k:report[k] for k in ['sourceSha256','sourceUnchanged','sourceVoxelCacheSha256','method','pitchMm',
          'surfaceBackingMm','handBackingMm','scaleFactor','contextMm','sectionConnectivityRadiusMm',
          'sourceSurfaceVoxels','sourceSurfaceVoxelsRetained','sourceBoundProtectedAirBoxesMm']}
    write_report(destination,'MEASURED_LOCAL_REINFORCEMENT_SAVED',**carry,
          refinementPass=refinement,parentGlbSha256=sha256(parent/'make.glb'),
          reinforcementRadiusMm=radius_mm,measuredChordCount=len(points),verticalCoreGapLimitMm=3.5,filledVerticalGapVolumeMm3=vertical_gap_voxels*pitch**3*scale**3,
          addedVolumeMm3=(int(solid.sum())-before)*pitch**3*scale**3,
          printReady=False,physicalPrintVerified=False,inferredInteriorRequiresVisualReview=True)


def thickness(destination, threshold_mm=1.35):
    """Face-normal interior chord screen, not a continuous wall certificate.

    1.35 mm is three 0.45 mm extrusion widths for the provisional 0.4 mm nozzle
    profile. Load-bearing joints and per-layer slicer continuity need separate
    assessment. Sharp corners can produce short normal chords; report them.
    """
    from trimesh.ray.ray_pyembree import RayMeshIntersector
    scene=trimesh.load_scene(destination/'make.glb',process=False,skip_materials=True)
    mesh=scene.to_mesh();del scene
    xyz=mesh.vertices*1000;mesh.vertices=np.column_stack((xyz[:,0],-xyz[:,2],xyz[:,1]));del xyz
    ray=RayMeshIntersector(mesh)
    centers=mesh.triangles_center;normals=mesh.face_normals
    starts=centers-normals*.002
    lengths=[];bad=[];missing=0;thin_area=0.0
    for start in range(0,len(mesh.faces),8192):
        origins=starts[start:start+8192]
        hits,indices,_=ray.intersects_location(origins,-normals[start:start+8192],multiple_hits=False)
        values=np.linalg.norm(hits-origins[indices],axis=1)+.002
        lengths.extend(values)
        low=values<threshold_mm
        bad.extend(((centers[start:start+8192][indices[low]]+hits[low])/2).tolist())
        thin_area+=float(mesh.area_faces[start:start+8192][indices[low]].sum())
        missing+=len(origins)-len(indices)
    values=np.asarray(lengths)
    wall={'method':'DETERMINISTIC_FACE_NORMAL_INTERIOR_CHORDS_EMBREE',
          'samplesRequested':len(mesh.faces),'validHits':len(values),'missingHits':missing,
          'thresholdMm':threshold_mm,'thresholdRationale':'Three 0.45 mm extrusion widths; load-bearing joints assessed separately.',
          'minimumSampledMm':float(values.min()) if len(values) else None,
          'firstPercentileMm':float(np.quantile(values,.01)) if len(values) else None,
          'samplesBelowThreshold':int(np.count_nonzero(values<threshold_mm)),
          'belowThresholdSurfaceAreaMm2':thin_area,'totalSurfaceAreaMm2':float(mesh.area),
          'allFaceCentroidsChecked':True,'exhaustive':False,
          'status':'FAIL_SAMPLED' if np.any(values<threshold_mm) else 'NO_LOW_SAMPLES_NOT_CERTIFICATION'}
    (destination/'thin-samples.json').write_text(json.dumps({'chordMidpointsMmAfterGrounding':bad},indent=2)+'\n')
    write_report(destination,'THICKNESS_SCREEN_COMPLETED',wallThickness=wall)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path); parser.add_argument('destination',type=Path)
    parser.add_argument('--source-voxels',type=Path); parser.add_argument('--pitch-mm',type=float,default=.35)
    parser.add_argument('--backing-mm',type=float,default=.35); parser.add_argument('--hand-backing-mm',type=float,default=.7)
    parser.add_argument('--scale-factor',type=float,default=1.0)
    parser.add_argument('--phase',choices=['all','grid','surface','thickness','refine'],default='all')
    parser.add_argument('--parent-candidate',type=Path);parser.add_argument('--reinforcement-radius-mm',type=float,default=.9)
    args=parser.parse_args()
    if sha256(args.source)!=SOURCE_SHA256: raise ValueError('Source identity mismatch')
    if args.phase=='grid': build_grid(args.source,args.destination,args.source_voxels,args.pitch_mm,args.backing_mm,args.hand_backing_mm,args.scale_factor)
    elif args.phase=='surface': surface(args.destination)
    elif args.phase=='thickness': thickness(args.destination)
    elif args.phase=='refine':
        if not args.parent_candidate: raise ValueError('--parent-candidate is required')
        refine(args.parent_candidate,args.destination,args.reinforcement_radius_mm)
    else:
        for phase in ['grid','surface','thickness']:
            command=[sys.executable,__file__,str(args.source),str(args.destination),'--phase',phase,'--pitch-mm',str(args.pitch_mm),'--backing-mm',str(args.backing_mm),'--hand-backing-mm',str(args.hand_backing_mm),'--scale-factor',str(args.scale_factor)]
            if args.source_voxels: command.extend(['--source-voxels',str(args.source_voxels)])
            subprocess.run(command,check=True,timeout=1200)
        if sha256(args.source)!=SOURCE_SHA256: raise ValueError('Source was changed')


if __name__=='__main__': main()
