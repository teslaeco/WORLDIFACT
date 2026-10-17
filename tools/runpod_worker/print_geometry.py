"""Bounded geometry screening and copy-only experimental MAKE repairs.

The NumPy assessment never edits its inputs and never certifies a print. It
checks triangle topology, including separate surface components and vertex
fans. Self-intersection, wall thickness, support/slicer and supplier checks
remain UNKNOWN until separately measured. Exact-position seam welding is an
analysis operation; a nonzero welding tolerance requires an explicit mm scale.

References for the separate checks:
https://trimesh.org/trimesh.html
https://help.prusa3d.com/article/modeling-with-3d-printing-in-mind_164135
https://help.prusa3d.com/article/layers-and-perimeters_1748
https://github.com/blender/blender-addons/blob/main/object_print3d_utils/operators.py

Blender-only functions import bpy lazily. The caller must run Blender in its
existing timed/reaped subprocess: a Python deadline cannot interrupt a native
remesh safely. No file, scene source object, material or user asset is replaced.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math
import os
from pathlib import Path
from typing import Mapping

import numpy as np


SCHEMA_VERSION = "worldifact.print-geometry.v1"
MAX_WELD_TOLERANCE_MM = 0.01
_CHUNK = 32768
_AREA_EPSILON = 1e-14  # Double area after division by the longest bounds span.
_VOLUME_EPSILON = 1e-15


class GeometryRejected(ValueError):
    """A fixed refusal code; never a claim that a partially checked mesh passed."""


@dataclass(frozen=True)
class AnalysisLimits:
    max_vertices: int = 2_000_000
    max_faces: int = 2_000_000
    max_workspace_bytes: int = 768 * 1024 * 1024
    max_graph_rounds: int = 64
    max_voxel_cells: int = 8_000_000
    max_voxel_axis: int = 512

    def __post_init__(self):
        caps = {"max_vertices": 2_000_000, "max_faces": 2_000_000,
                "max_workspace_bytes": 2 * 1024 * 1024 * 1024,
                "max_graph_rounds": 128, "max_voxel_cells": 128_000_000,
                "max_voxel_axis": 1024}
        for name, cap in caps.items():
            value = getattr(self, name)
            if type(value) is not int or not 1 <= value <= cap:
                raise GeometryRejected("INVALID_ANALYSIS_LIMITS")


def _number(value, code, *, minimum=0.0, maximum=math.inf, allow_zero=False):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.number)):
        raise GeometryRejected(code)
    value = float(value)
    if not math.isfinite(value) or value > maximum or value < minimum or (not allow_zero and value == 0):
        raise GeometryRejected(code)
    return value


def _scale(mm_per_unit):
    if mm_per_unit is None:
        return None
    return _number(mm_per_unit, "INVALID_PHYSICAL_SCALE", minimum=1e-12, maximum=1e12)


def _profile(profile):
    """Retain only measured screening inputs; never invent a process/material."""
    if profile is None:
        return None
    if not isinstance(profile, Mapping):
        raise GeometryRejected("INVALID_PRINT_PROFILE")
    result = {}
    numerical = ("heightMm", "nozzleMm", "lineWidthMm", "layerHeightMm",
                 "minWallMm", "minFeatureMm", "clearanceMm")
    for key in numerical:
        if key in profile:
            result[key] = _number(profile[key], "INVALID_PRINT_PROFILE", maximum=1e6,
                                  allow_zero=(key == "clearanceMm"))
    if "units" in profile:
        if profile["units"] != "mm":
            raise GeometryRejected("PRINT_PROFILE_UNITS_MUST_BE_MM")
        result["units"] = "mm"
    for key in ("process", "material", "profileId", "supportPolicy"):
        if key in profile:
            value = profile[key]
            if not isinstance(value, str) or not value.strip() or len(value) > 128:
                raise GeometryRejected("INVALID_PRINT_PROFILE")
            result[key] = value
    # This module is not an approval-evidence validator.
    result["supplierAccepted"] = False
    if ("nozzleMm" in result and "layerHeightMm" in result
            and result["layerHeightMm"] >= result["nozzleMm"]):
        raise GeometryRejected("INVALID_PRINT_PROFILE_LAYER_HEIGHT")
    return result


def _input_mesh(vertices, faces, limits):
    vertices = np.asarray(vertices)
    faces = np.asarray(faces)
    if vertices.ndim != 2 or vertices.shape[1:] != (3,) or vertices.dtype.kind not in "fiu":
        raise GeometryRejected("INVALID_VERTICES")
    if faces.ndim != 2 or faces.shape[1:] != (3,) or faces.dtype.kind not in "iu":
        raise GeometryRejected("TRIANGLE_INDICES_REQUIRED")
    nv, nf = len(vertices), len(faces)
    if nv < 3 or nf < 1:
        raise GeometryRejected("EMPTY_MESH")
    # Estimate before float conversion, welding, sorting or adjacency arrays.
    workspace = nv * 96 + nf * 560 + 16 * 1024 * 1024
    if nv > limits.max_vertices or nf > limits.max_faces or workspace > limits.max_workspace_bytes:
        raise GeometryRejected("GEOMETRY_RESOURCE_LIMIT")
    if not np.isfinite(vertices).all():
        raise GeometryRejected("NONFINITE_VERTICES")
    if int(faces.min()) < 0 or int(faces.max()) >= nv:
        raise GeometryRejected("FACE_INDEX_OUT_OF_RANGE")
    return np.asarray(vertices, dtype=np.float64), np.asarray(faces, dtype=np.int32), workspace


def _analysis_weld(vertices, faces, mm_per_unit, tolerance_mm):
    tolerance_mm = _number(tolerance_mm, "INVALID_WELD_TOLERANCE", maximum=MAX_WELD_TOLERANCE_MM,
                           allow_zero=True)
    if tolerance_mm and mm_per_unit is None:
        raise GeometryRejected("WELD_REQUIRES_PHYSICAL_SCALE")
    if tolerance_mm:
        # Cells have a diagonal of tolerance_mm. This can miss near neighbors
        # in adjacent cells, but cannot transitively weld a long chain of gaps.
        cells = (vertices - vertices.min(axis=0)) * (mm_per_unit * math.sqrt(3) / tolerance_mm)
        if not np.isfinite(cells).all() or float(cells.max()) > 2**52:
            raise GeometryRejected("WELD_GRID_PRECISION_LIMIT")
        keys = np.floor(cells).astype(np.int64)
        method = "CONSERVATIVE_GRID_MAX_CELL_DIAGONAL"
    else:
        keys = vertices
        method = "EXACT_POSITION_ONLY"
    _, first, inverse = np.unique(keys, axis=0, return_index=True, return_inverse=True)
    welded = vertices[first]
    remapped = inverse[faces].astype(np.int32, copy=False)
    return welded, remapped, {"analysisOnly": True, "method": method,
        "toleranceMm": tolerance_mm, "mergedVertexCount": int(len(vertices) - len(welded)),
        "sourceCoordinatesModified": False}


def _connected_labels(count, left, right, max_rounds):
    """Deterministic union by decreasing roots; O(V+E) bounded work arrays."""
    parents = np.arange(count, dtype=np.int32)
    if len(left):
        for _ in range(max_rounds):
            a, b = parents[left], parents[right]
            lo, hi = np.minimum(a, b), np.maximum(a, b)
            changed = lo != hi
            if not bool(changed.any()):
                break
            np.minimum.at(parents, hi[changed], lo[changed])
            # Root IDs strictly decrease. Pointer doubling completes in log V.
            for _ in range(count.bit_length() + 1):
                jumped = parents[parents]
                if np.array_equal(jumped, parents):
                    break
                parents = jumped
            else:
                raise GeometryRejected("CONNECTIVITY_ITERATION_LIMIT")
        else:
            raise GeometryRejected("CONNECTIVITY_ITERATION_LIMIT")
    _, labels = np.unique(parents, return_inverse=True)
    return labels.astype(np.int32, copy=False)


def _face_measurements(vertices, faces):
    lo, hi = vertices.min(axis=0), vertices.max(axis=0)
    with np.errstate(over="ignore", invalid="ignore"):
        extent = hi - lo
    span = float(extent.max())
    if not math.isfinite(span) or span <= 0:
        raise GeometryRejected("EMPTY_OR_NONFINITE_EXTENT")
    normalized = (vertices - lo) / span - 0.5
    area = np.empty(len(faces), dtype=np.float64)
    volume = np.empty(len(faces), dtype=np.float64)
    for start in range(0, len(faces), _CHUNK):
        end = min(start + _CHUNK, len(faces))
        triangle = normalized[faces[start:end]]
        cross = np.cross(triangle[:, 1] - triangle[:, 0], triangle[:, 2] - triangle[:, 0])
        area[start:end] = np.linalg.norm(cross, axis=1)
        volume[start:end] = np.einsum("ij,ij->i", triangle[:, 0],
                                     np.cross(triangle[:, 1], triangle[:, 2])) / 6
    usable = area > _AREA_EPSILON
    return lo, hi, span, usable, volume


def _topology(vertices, faces, face_volumes, limits):
    nf, nv = len(faces), len(vertices)
    # Counts fit in 21 bits under the hard vertex limit, allowing exact face
    # deduplication with one uint64 per triangle instead of an object hash set.
    sorted_faces = np.sort(faces, axis=1).astype(np.uint64)
    face_keys = (sorted_faces[:, 0] << 42) | (sorted_faces[:, 1] << 21) | sorted_faces[:, 2]
    duplicates = nf - len(np.unique(face_keys))
    del sorted_faces, face_keys
    start = np.concatenate((faces[:, 0], faces[:, 1], faces[:, 2]))
    end = np.concatenate((faces[:, 1], faces[:, 2], faces[:, 0]))
    forward = start < end
    keys = (np.minimum(start, end).astype(np.uint64) << 32) | np.maximum(start, end).astype(np.uint64)
    del start, end
    order = np.argsort(keys, kind="stable")
    sorted_keys = keys[order]
    del keys
    same = sorted_keys[1:] == sorted_keys[:-1]
    group_starts = np.r_[0, np.flatnonzero(~same) + 1]
    counts = np.diff(np.r_[group_starts, len(order)])
    del sorted_keys
    owners = (order % nf).astype(np.int32)
    left, right = owners[:-1][same], owners[1:][same]
    labels = _connected_labels(nf, left, right, limits.max_graph_rounds)
    component_count = int(labels.max()) + 1
    incident_min = np.full(nv, nf, dtype=np.int32)
    incident_max = np.full(nv, -1, dtype=np.int32)
    for corner in range(3):
        np.minimum.at(incident_min, faces[:, corner], labels)
        np.maximum.at(incident_max, faces[:, corner], labels)
    point_touch = int(np.count_nonzero((incident_min < incident_max) & (incident_max >= 0)))
    del incident_min, incident_max, left, right
    # A vertex can have disjoint fans even when both fans reconnect elsewhere.
    # Corner nodes are joined only across shared mesh edges at equal endpoints.
    slots = (order // nf).astype(np.int32)
    directions = forward[order]
    low_corner = owners * 3 + np.where(directions, slots, (slots + 1) % 3)
    high_corner = owners * 3 + np.where(directions, (slots + 1) % 3, slots)
    corner_left = np.concatenate((low_corner[:-1][same], high_corner[:-1][same])).astype(np.int32)
    corner_right = np.concatenate((low_corner[1:][same], high_corner[1:][same])).astype(np.int32)
    del low_corner, high_corner, slots
    fan_labels = _connected_labels(nf * 3, corner_left, corner_right, limits.max_graph_rounds)
    del corner_left, corner_right
    minimum_fan = np.full(nv, nf * 3, dtype=np.int32)
    maximum_fan = np.full(nv, -1, dtype=np.int32)
    np.minimum.at(minimum_fan, faces.reshape(-1), fan_labels)
    np.maximum.at(maximum_fan, faces.reshape(-1), fan_labels)
    bad_vertices = int(np.count_nonzero((minimum_fan < maximum_fan) & (maximum_fan >= 0)))
    del minimum_fan, maximum_fan, fan_labels
    pairs = group_starts[counts == 2]
    winding = directions[pairs] == directions[pairs + 1]
    boundaries = counts == 1
    branched = counts > 2
    edge_component = labels[owners[group_starts]]
    boundary_per_component = np.bincount(edge_component[boundaries], minlength=component_count)
    branched_per_component = np.bincount(edge_component[branched], minlength=component_count)
    winding_per_component = np.bincount(labels[owners[pairs[winding]]], minlength=component_count)
    return {"componentLabels": labels, "componentCount": component_count,
            "facesPerComponent": np.bincount(labels, minlength=component_count),
            "signedVolumes": np.bincount(labels, weights=face_volumes, minlength=component_count),
            "boundaryPerComponent": boundary_per_component,
            "branchedPerComponent": branched_per_component,
            "windingPerComponent": winding_per_component,
            "boundaryEdges": int(np.count_nonzero(boundaries)),
            "nonManifoldEdges": int(np.count_nonzero(branched)),
            "inconsistentWindingEdges": int(np.count_nonzero(winding)),
            "nonManifoldVertices": bad_vertices,
            "pointTouchVertices": point_touch, "duplicateFaces": int(duplicates)}


def _check(status, **values):
    return {"status": status, **values}


def assess_mesh(vertices, faces, *, mm_per_unit=None, weld_tolerance_mm=0.0,
                profile=None, expected_components=1, limits=None):
    """Return JSON-safe measured evidence; never resize, repair or certify.

    ``vertices`` must already include object/world transforms. Faces are integer
    triangles. ``mm_per_unit`` is an explicit physical-scale assertion by the
    caller; GLB's nominal unit alone does not confirm intended print size.
    ``expected_components`` declares an assembly; each surface must still pass.
    Bad inputs/resource bounds raise GeometryRejected with a fixed error code.
    """
    limits = limits or AnalysisLimits()
    if not isinstance(limits, AnalysisLimits):
        raise GeometryRejected("INVALID_ANALYSIS_LIMITS")
    if type(expected_components) is not int or not 1 <= expected_components <= 10000:
        raise GeometryRejected("INVALID_EXPECTED_COMPONENTS")
    scale, screening_profile = _scale(mm_per_unit), _profile(profile)
    vertices, faces, workspace = _input_mesh(vertices, faces, limits)
    input_counts = {"vertices": len(vertices), "triangles": len(faces)}
    original_lo, original_hi = vertices.min(axis=0), vertices.max(axis=0)
    vertices, faces, welding = _analysis_weld(vertices, faces, scale, weld_tolerance_mm)
    lo, hi, span, usable, face_volumes = _face_measurements(vertices, faces)
    physical_span = span * scale if scale is not None else None
    if physical_span is not None and (not math.isfinite(physical_span) or physical_span > 1e9):
        raise GeometryRejected("PHYSICAL_EXTENT_OUT_OF_RANGE")
    degenerate = int(np.count_nonzero(~usable))
    if not bool(usable.any()):
        topology = {"componentCount": 0, "boundaryEdges": 0, "nonManifoldEdges": 0,
                    "inconsistentWindingEdges": 0, "nonManifoldVertices": 0,
                    "pointTouchVertices": 0, "duplicateFaces": 0,
                    "signedVolumes": np.array([], dtype=float), "facesPerComponent": [],
                    "boundaryPerComponent": [], "branchedPerComponent": [], "windingPerComponent": []}
    else:
        topology = _topology(vertices, faces[usable], face_volumes[usable], limits)
    volumes = topology["signedVolumes"]
    negative = int(np.count_nonzero(volumes < -_VOLUME_EPSILON))
    zero = int(np.count_nonzero(np.abs(volumes) <= _VOLUME_EPSILON))
    components = topology["componentCount"]
    errors = []
    checks = {}
    criteria = (("boundaryEdges", "OPEN_BOUNDARIES"), ("nonManifoldEdges", "NONMANIFOLD_EDGES"),
                ("inconsistentWindingEdges", "INCONSISTENT_WINDING"),
                ("nonManifoldVertices", "NONMANIFOLD_VERTEX_FANS"),
                ("pointTouchVertices", "POINT_TOUCH_COMPONENTS"), ("duplicateFaces", "DUPLICATE_FACES"))
    for field, code in criteria:
        value = topology[field]
        checks[field] = _check("FAIL" if value else "PASS", count=value)
        if value:
            errors.append(code)
    checks["degenerateFaces"] = _check("FAIL" if degenerate else "PASS", count=degenerate,
        relativeDoubleAreaEpsilon=_AREA_EPSILON)
    if degenerate:
        errors.append("DEGENERATE_FACES")
    checks["connectivity"] = _check("PASS" if components == expected_components else "FAIL",
        componentCount=components, expectedComponents=expected_components,
        definition="Face-connected surfaces sharing complete edges; no components removed.")
    if components != expected_components:
        errors.append("UNEXPECTED_COMPONENT_COUNT")
    volumes_meaningful = (components > 0 and topology["boundaryEdges"] == 0
        and topology["nonManifoldEdges"] == 0 and topology["inconsistentWindingEdges"] == 0
        and topology["nonManifoldVertices"] == 0 and not degenerate and not topology["duplicateFaces"])
    checks["signedVolume"] = _check("PASS" if volumes_meaningful and not zero and not negative else "FAIL",
        zeroVolumeComponents=zero, negativeVolumeComponents=negative,
        positiveVolumeIsNotSelfIntersectionProof=True)
    if zero:
        errors.append("ZERO_VOLUME_COMPONENTS")
    if negative:
        errors.append("NEGATIVE_VOLUME_COMPONENTS")
    checks["physicalScale"] = _check("PASS" if scale is not None else "UNKNOWN", mmPerUnit=scale)
    for name, reason in {
        "selfIntersections": "No triangle-triangle intersection test was run.",
        "wallThickness": "A profile threshold is a requirement, not a measured minimum wall thickness.",
        "featureThickness": "No exhaustive rod/neck/minimum-feature thickness test was run.",
        "slicer": "No slicer, layer island, bridge or removable-support check was run.",
        "referenceFidelity": "The reference images were not evaluated by this geometry function.",
        "physicalPrint": "No physical print was inspected.",
        "supplierApproval": "No supplier acceptance evidence was evaluated.",
    }.items():
        checks[name] = _check("UNKNOWN", reason=reason)
    scale_cubed = physical_span**3 if physical_span is not None else None
    component_details = []
    for index in range(min(components, 64)):
        closed = (int(topology["boundaryPerComponent"][index]) == 0
                  and int(topology["branchedPerComponent"][index]) == 0)
        selected_vertices = vertices[np.unique(faces[usable][topology["componentLabels"] == index])]
        component_dimensions = selected_vertices.max(axis=0) - selected_vertices.min(axis=0)
        component_details.append({"id": index, "triangles": int(topology["facesPerComponent"][index]),
            "closedSurface": closed,
            "dimensionsMm": (component_dimensions * scale).tolist() if scale is not None else None,
            "signedVolumeMm3": float(volumes[index] * scale_cubed) if scale_cubed is not None else None,
            "normalizedSignedVolume": float(volumes[index]),
            "boundaryEdges": int(topology["boundaryPerComponent"][index]),
            "nonManifoldEdges": int(topology["branchedPerComponent"][index]),
            "inconsistentWindingEdges": int(topology["windingPerComponent"][index])})
    passed = not errors and volumes_meaningful
    return {"schemaVersion": SCHEMA_VERSION, "status": "EXPERIMENTAL_CANDIDATE" if passed else "GEOMETRY_REJECTED",
        "topologyPassed": bool(passed), "printReady": False, "supplierAccepted": False,
        "physicalScaleConfirmed": scale is not None, "screeningProfile": screening_profile,
        "input": input_counts, "analysisVertices": len(vertices), "analysisTriangles": int(np.count_nonzero(usable)),
        "excludedDegenerateFacesFromTopology": degenerate, "welding": welding,
        "boundsNativeUnits": [original_lo.tolist(), original_hi.tolist()],
        "boundsMm": [(original_lo * scale).tolist(), (original_hi * scale).tolist()] if scale is not None else None,
        "dimensionsMm": ((original_hi - original_lo) * scale).tolist() if scale is not None else None,
        "checks": checks, "errors": errors, "componentCount": components,
        "components": component_details, "componentsTruncated": components > len(component_details),
        "estimatedWorkspaceBytes": workspace,
        "limitations": ["Topology passing does not establish printability or structural strength.",
            "A closed internal cavity can be an intentional surface component; review the assembly declaration.",
            "Volume is signed surface integration and does not prove absence of self-intersection.",
            "No reference-image geometry, inferred hidden surfaces or B2B compliance is certified."]}


def validate_voxel_request(report, profile, *, voxel_size_mm, max_surface_deviation_mm,
                           max_relative_volume_change, limits=None, available_memory_bytes=None,
                           allow_open_surface=False, allow_component_fusion=False):
    """Fail closed before allocating a voxel grid or importing Blender."""
    limits = limits or AnalysisLimits()
    profile = _profile(profile)
    if type(allow_open_surface) is not bool or type(allow_component_fusion) is not bool:
        raise GeometryRejected("INVALID_STRUCTURAL_REPAIR_OPT_IN")
    required = ("nozzleMm", "lineWidthMm", "layerHeightMm", "minWallMm", "minFeatureMm")
    if (not profile or profile.get("process") not in ("FDM", "FFF") or not profile.get("material")
            or profile.get("units") != "mm" or any(key not in profile for key in required)):
        raise GeometryRejected("VOXEL_REQUIRES_EXPLICIT_FDM_PROFILE")
    if not report.get("physicalScaleConfirmed") or report.get("dimensionsMm") is None:
        raise GeometryRejected("VOXEL_REQUIRES_PHYSICAL_SCALE")
    count = report.get("componentCount")
    if type(count) is not int or not 1 <= count <= 64:
        raise GeometryRejected("VOXEL_COMPONENT_TRACKING_LIMIT")
    volume_known = report.get("checks", {}).get("signedVolume", {}).get("status") == "PASS"
    if not volume_known:
        if not allow_open_surface:
            raise GeometryRejected("VOXEL_SOURCE_VOLUME_NOT_VERIFIABLE")
        if report.get("checks", {}).get("boundaryEdges", {}).get("count", 0) == 0:
            raise GeometryRejected("VOXEL_SOURCE_IS_NOT_AN_OPEN_SURFACE")
        for key in ("inconsistentWindingEdges", "nonManifoldEdges", "degenerateFaces", "duplicateFaces"):
            if report.get("checks", {}).get(key, {}).get("count", 0):
                raise GeometryRejected("VOXEL_OPEN_SURFACE_REQUIRES_ORIENTED_CLEAN_FACES")
    size = _number(voxel_size_mm, "INVALID_VOXEL_SIZE_MM", minimum=1e-5, maximum=10)
    deviation = _number(max_surface_deviation_mm, "INVALID_ALLOWED_SHAPE_CHANGE", maximum=10)
    volume_change = _number(max_relative_volume_change, "INVALID_ALLOWED_VOLUME_CHANGE", maximum=0.25)
    if size > min(profile["minWallMm"], profile["minFeatureMm"]) / 3 or size > deviation:
        raise GeometryRejected("VOXEL_SIZE_EXCEEDS_DETAIL_ALLOWANCE")
    if allow_component_fusion:
        # A component wholly smaller than the allowed displacement could
        # disappear within that allowance. Require separate explicit modeling
        # of such details instead of using fusion to hide their disappearance.
        for component in report.get("components", []):
            component_dims = component.get("dimensionsMm")
            if not component_dims or max(component_dims) <= 2 * deviation:
                raise GeometryRejected("VOXEL_FUSION_COMPONENT_TOO_SMALL_TO_TRACK")
    dims = [_number(value, "INVALID_VOXEL_BOUNDS", allow_zero=True, maximum=1e9)
            for value in report["dimensionsMm"]]
    if len(dims) != 3 or max(dims) <= 0:
        raise GeometryRejected("INVALID_VOXEL_BOUNDS")
    axes = [math.ceil(value / size) + 6 for value in dims]
    cells = math.prod(axes)
    if max(axes) > limits.max_voxel_axis or cells > limits.max_voxel_cells:
        raise GeometryRejected("VOXEL_RESOURCE_LIMIT")
    # OpenVDB uses sparse storage. This deliberately pessimistic reservation
    # includes dense-cell bookkeeping, mesh copies, BVH and report work arrays;
    # it is an estimate, not a promise about Blender's allocator.
    workspace = cells * 32 + report.get("estimatedWorkspaceBytes", 0) * 2 + 512 * 1024 * 1024
    if available_memory_bytes is not None:
        available = _number(available_memory_bytes, "INVALID_MEMORY_ALLOWANCE")
        if workspace > available * 0.60:
            raise GeometryRejected("VOXEL_INSUFFICIENT_CPU_MEMORY")
    return {"voxelSizeMm": size, "maxSurfaceDeviationMm": deviation,
            "maxRelativeVolumeChange": volume_change, "gridAxesUpperBound": axes,
            "gridCellsUpperBound": cells, "removeDisconnected": False,
            "estimatedAdditionalWorkspaceBytes": workspace,
            "memoryEstimateIsGuaranteedBound": False,
            "availableMemoryBytes": int(available_memory_bytes) if available_memory_bytes is not None else None,
            "availableMemoryIsEstimate": True, "memoryGuardWorkspaceFraction": 0.60,
            "memoryGuardStatus": "PASS" if available_memory_bytes is not None else "UNKNOWN",
            "trackedSourceComponents": count,
            "allowOpenSurface": allow_open_surface, "allowComponentFusion": allow_component_fusion,
            "sourceVolumeKnown": volume_known,
            "volumeChangeStatus": "TO_BE_MEASURED" if volume_known else "UNKNOWN_OPEN_SOURCE",
            "preserveTextureMaps": False, "status": "EXPERIMENTAL_REPAIR_REQUEST"}


def validate_hole_loop(vertices_mm, loop, *, max_diameter_mm, max_edges=12):
    """Validate one explicitly chosen planar convex cap, never discover/fill all."""
    diameter = _number(max_diameter_mm, "INVALID_HOLE_DIAMETER", maximum=2.0)
    if type(max_edges) is not int or not 3 <= max_edges <= 16:
        raise GeometryRejected("INVALID_HOLE_EDGE_LIMIT")
    if not isinstance(loop, (list, tuple)) or not 3 <= len(loop) <= max_edges:
        raise GeometryRejected("HOLE_LOOP_EDGE_LIMIT")
    if any(type(i) is not int or i < 0 or i >= len(vertices_mm) for i in loop) or len(set(loop)) != len(loop):
        raise GeometryRejected("INVALID_HOLE_LOOP")
    points = np.asarray(vertices_mm, dtype=float)[loop]
    if not np.isfinite(points).all():
        raise GeometryRejected("INVALID_HOLE_LOOP")
    if float(np.linalg.norm(points[:, None] - points[None, :], axis=2).max()) > diameter:
        raise GeometryRejected("HOLE_DIAMETER_LIMIT")
    centered = points - points.mean(axis=0)
    _, singular, axes = np.linalg.svd(centered, full_matrices=False)
    if singular[1] <= diameter * 1e-10:
        raise GeometryRejected("DEGENERATE_HOLE_LOOP")
    if float(np.abs(centered @ axes[2]).max()) > max(1e-8, diameter * 1e-6):
        raise GeometryRejected("NONPLANAR_HOLE_LOOP")
    projected = centered @ axes[:2].T
    edge = np.roll(projected, -1, axis=0) - projected
    following = np.roll(edge, -1, axis=0)
    turn = edge[:, 0] * following[:, 1] - edge[:, 1] * following[:, 0]
    if not (np.all(turn > diameter**2 * 1e-12) or np.all(turn < -diameter**2 * 1e-12)):
        raise GeometryRejected("NONCONVEX_HOLE_LOOP")
    # Same-sign local turns do not exclude a self-crossing star polygon.
    for a in range(len(loop)):
        for b in range(a + 1, len(loop)):
            if b in (a, (a + 1) % len(loop)) or a == (b + 1) % len(loop):
                continue
            p, q = projected[a], projected[(a + 1) % len(loop)]
            r, s = projected[b], projected[(b + 1) % len(loop)]
            def orient(x, y, z):
                u, v = y - x, z - x
                return u[0] * v[1] - u[1] * v[0]
            if orient(p, q, r) * orient(p, q, s) <= 0 and orient(r, s, p) * orient(r, s, q) <= 0:
                raise GeometryRejected("SELF_CROSSING_HOLE_LOOP")
    return tuple(loop)


def cap_selected_holes(vertices, faces, *, mm_per_unit, hole_vertex_loops,
                       max_diameter_mm, profile=None, limits=None):
    """Real NumPy copy-only repair of explicitly selected small boundary caps.

    No hole discovery, triangulation of concave/nonplanar holes, vertex welding
    or infill is implicit. Returned coordinates preserve every source vertex.
    The before/after report still has printReady false and unknown process QA.
    """
    limits = limits or AnalysisLimits()
    scale = _scale(mm_per_unit)
    if scale is None:
        raise GeometryRejected("REPAIR_REQUIRES_PHYSICAL_SCALE")
    v, f, _ = _input_mesh(vertices, faces, limits)
    if not isinstance(hole_vertex_loops, (list, tuple)) or not 1 <= len(hole_vertex_loops) <= 32:
        raise GeometryRejected("HOLE_COUNT_LIMIT")
    before = assess_mesh(v, f, mm_per_unit=scale, profile=profile, limits=limits)
    result_faces = f.copy()
    operations = []
    for requested in hole_vertex_loops:
        loop = validate_hole_loop(v * scale, requested, max_diameter_mm=max_diameter_mm)
        directions = []
        for a, b in zip(loop, loop[1:] + loop[:1]):
            positive = negative = 0
            for corner in range(3):
                start, end = result_faces[:, corner], result_faces[:, (corner + 1) % 3]
                positive += int(np.count_nonzero((start == a) & (end == b)))
                negative += int(np.count_nonzero((start == b) & (end == a)))
            if positive + negative != 1:
                raise GeometryRejected("SELECTED_LOOP_IS_NOT_A_BOUNDARY")
            directions.append(positive - negative)
        if not all(direction == directions[0] for direction in directions):
            raise GeometryRejected("HOLE_BOUNDARY_WINDING_INCONSISTENT")
        if directions[0] == 1:
            loop = loop[::-1]
        cap = np.asarray([(loop[0], loop[i], loop[i + 1]) for i in range(1, len(loop) - 1)], dtype=np.int32)
        result_faces = np.concatenate((result_faces, cap))
        operations.append({"operation": "TARGETED_PLANAR_CONVEX_CAP", "vertexLoop": list(loop),
                           "addedTriangles": len(cap), "maxDiameterMm": max_diameter_mm})
    after = assess_mesh(v, result_faces, mm_per_unit=scale, profile=profile, limits=limits)
    if after["componentCount"] != before["componentCount"]:
        raise GeometryRejected("REPAIR_CHANGED_COMPONENT_COUNT")
    return v.copy(), result_faces, {"schemaVersion": SCHEMA_VERSION,
        "status": "EXPERIMENTAL_DERIVATIVE", "before": before, "after": after,
        "sourceGeometryPreserved": True, "sourceGeometrySha256": _mesh_digest(v, f),
        "derivativeGeometrySha256": _mesh_digest(v, result_faces), "operations": operations,
        "printReady": False, "supplierAccepted": False, "texturePreservation": "CAP_REQUIRES_UV_REVIEW"}


def blender_mesh_arrays(obj, *, limits=None):
    """Read a Blender mesh in world coordinates without applying any modifier."""
    if getattr(obj, "type", None) != "MESH":
        raise GeometryRejected("BLENDER_MESH_REQUIRED")
    mesh = obj.data
    limits = limits or AnalysisLimits()
    nv = len(mesh.vertices)
    nf = sum(max(0, len(p.vertices) - 2) for p in mesh.polygons)
    if (nv > limits.max_vertices or nf > limits.max_faces
            or nv * 96 + nf * 560 + 16 * 1024 * 1024 > limits.max_workspace_bytes):
        raise GeometryRejected("GEOMETRY_RESOURCE_LIMIT")
    mesh.calc_loop_triangles()
    vertices = np.empty(len(mesh.vertices) * 3, dtype=np.float64)
    mesh.vertices.foreach_get("co", vertices)
    vertices = vertices.reshape((-1, 3))
    matrix = np.asarray(obj.matrix_world, dtype=np.float64)
    vertices = vertices @ matrix[:3, :3].T + matrix[:3, 3]
    faces = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices", faces)
    return vertices, faces.reshape((-1, 3))


def _mesh_digest(vertices, faces):
    checksum = hashlib.sha256()
    for array in (vertices, faces):
        checksum.update(str(array.shape).encode("ascii"))
        for start in range(0, len(array), _CHUNK):
            checksum.update(np.ascontiguousarray(array[start:start + _CHUNK]).tobytes())
    return checksum.hexdigest()


def repair_blender_copy(source_object, *, mm_per_unit, profile=None,
                        seam_weld_tolerance_mm=0.0, hole_vertex_loops=(),
                        hole_max_diameter_mm=None, recalculate_normals=False,
                        voxel=None, limits=None):
    """Create a new MAKE object and before/after audit, preserving the source.

    Hole vertex IDs refer to the input object's mesh. Hole caps require an
    explicit loop list, are limited to 32 small planar convex loops, and cannot
    be combined with vertex welding in one call. A subsequent call can use the
    preceding derivative. Voxel remeshing is a separately explicit experimental
    request; sampled shape checks are explicitly unproven between samples.
    Component fusion and open-shell closing need their separate boolean opt-in
    flags. Every source component is tracked; no largest-component selection or
    deliberate component deletion is performed.
    """
    scale = _scale(mm_per_unit)
    if scale is None:
        raise GeometryRejected("REPAIR_REQUIRES_PHYSICAL_SCALE")
    limits = limits or AnalysisLimits()
    screening_profile = _profile(profile)
    weld = _number(seam_weld_tolerance_mm, "INVALID_WELD_TOLERANCE",
                   maximum=MAX_WELD_TOLERANCE_MM, allow_zero=True)
    if type(recalculate_normals) is not bool:
        raise GeometryRejected("INVALID_NORMAL_REPAIR_FLAG")
    if not isinstance(hole_vertex_loops, (tuple, list)) or len(hole_vertex_loops) > 32:
        raise GeometryRejected("HOLE_COUNT_LIMIT")
    if hole_vertex_loops and weld:
        raise GeometryRejected("SEPARATE_WELD_AND_TARGETED_HOLE_STEPS")
    if hole_vertex_loops and hole_max_diameter_mm is None:
        raise GeometryRejected("HOLE_REQUIRES_EXPLICIT_DIAMETER")
    if voxel is not None and not isinstance(voxel, Mapping):
        raise GeometryRejected("INVALID_VOXEL_REQUEST")
    if not (weld or hole_vertex_loops or recalculate_normals or voxel is not None):
        raise GeometryRejected("NO_REPAIR_REQUESTED")
    # Neither application/evaluation of modifiers nor shape keys is implicit.
    if any(mod.show_viewport for mod in getattr(source_object, "modifiers", ())):
        raise GeometryRejected("REPAIR_REQUIRES_EXPLICIT_EVALUATED_SOURCE")
    if getattr(getattr(source_object, "data", None), "shape_keys", None) is not None:
        raise GeometryRejected("REPAIR_REQUIRES_STATIC_DERIVATIVE")
    vertices, faces = blender_mesh_arrays(source_object, limits=limits)
    source_hash = _mesh_digest(vertices, faces)
    before = assess_mesh(vertices, faces, mm_per_unit=scale, profile=screening_profile, limits=limits)
    loops = [validate_hole_loop(vertices * scale, loop, max_diameter_mm=hole_max_diameter_mm)
             for loop in hole_vertex_loops]
    voxel_plan = None
    if voxel is not None:
        required_voxel = {"voxelSizeMm", "maxSurfaceDeviationMm", "maxRelativeVolumeChange"}
        if not required_voxel.issubset(voxel) or set(voxel) - required_voxel - {"allowOpenSurface", "allowComponentFusion"}:
            raise GeometryRejected("INVALID_VOXEL_REQUEST")
        if weld or loops or recalculate_normals:
            raise GeometryRejected("SEPARATE_VOXEL_REPAIR_STEP")
        available_memory = _available_memory_bytes()
        if available_memory is None:
            raise GeometryRejected("VOXEL_CPU_MEMORY_NOT_VERIFIED")
        voxel_plan = validate_voxel_request(before, screening_profile,
            voxel_size_mm=voxel["voxelSizeMm"], max_surface_deviation_mm=voxel["maxSurfaceDeviationMm"],
            max_relative_volume_change=voxel["maxRelativeVolumeChange"], limits=limits,
            available_memory_bytes=available_memory,
            allow_open_surface=voxel.get("allowOpenSurface", False),
            allow_component_fusion=voxel.get("allowComponentFusion", False))
        voxel_plan["availableMemoryMethod"] = "HOST_AVAILABLE_CAPPED_BY_CGROUP_HEADROOM_PLUS_CLEAN_INACTIVE_FILE"
    try:
        import bpy
        import bmesh
        from mathutils import Matrix
    except ImportError as exc:
        raise GeometryRejected("BLENDER_RUNTIME_REQUIRED") from exc
    duplicate = None
    duplicate_mesh = None
    try:
        duplicate_mesh = source_object.data.copy()
        duplicate = bpy.data.objects.new(source_object.name + "_MAKE_EXPERIMENT", duplicate_mesh)
        bpy.context.scene.collection.objects.link(duplicate)
        duplicate_mesh.transform(source_object.matrix_world)
        duplicate.matrix_world = Matrix.Identity(4)
        operations = []
        if voxel_plan is None:
            bm = bmesh.new()
            try:
                bm.from_mesh(duplicate_mesh)
                bm.verts.ensure_lookup_table()
                if weld:
                    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=weld / scale)
                    operations.append({"operation": "SEAM_WELD", "toleranceMm": weld})
                for loop in loops:
                    edges = []
                    for index, following in zip(loop, loop[1:] + loop[:1]):
                        edge = bm.edges.get((bm.verts[index], bm.verts[following]))
                        if edge is None or not edge.is_boundary:
                            raise GeometryRejected("SELECTED_LOOP_IS_NOT_A_BOUNDARY")
                        edges.append(edge)
                    filled = bmesh.ops.holes_fill(bm, edges=edges, sides=len(loop)).get("faces", [])
                    if not filled:
                        raise GeometryRejected("TARGETED_HOLE_FILL_FAILED")
                    operations.append({"operation": "TARGETED_PLANAR_CONVEX_CAP", "vertexLoop": list(loop),
                                       "maxDiameterMm": hole_max_diameter_mm})
                if recalculate_normals:
                    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
                    operations.append({"operation": "RECALCULATE_NORMALS"})
                bm.to_mesh(duplicate_mesh)
            finally:
                bm.free()
            duplicate_mesh.update()
        else:
            modifier = duplicate.modifiers.new("Bounded MAKE voxel experiment", "REMESH")
            modifier.mode = "VOXEL"
            modifier.voxel_size = voxel_plan["voxelSizeMm"] / scale
            modifier.adaptivity = 0.0
            modifier.use_remove_disconnected = False
            depsgraph = bpy.context.evaluated_depsgraph_get()
            replacement = bpy.data.meshes.new_from_object(duplicate.evaluated_get(depsgraph),
                preserve_all_data_layers=True, depsgraph=depsgraph)
            duplicate.modifiers.clear()
            duplicate.data = replacement
            bpy.data.meshes.remove(duplicate_mesh)
            duplicate_mesh = replacement
            operations.append({"operation": "BOUNDED_VOXEL_REMESH", **voxel_plan})
        after_vertices, after_faces = blender_mesh_arrays(duplicate, limits=limits)
        after = assess_mesh(after_vertices, after_faces, mm_per_unit=scale,
                            profile=screening_profile, limits=limits)
        fusion_allowed = voxel_plan is not None and voxel_plan["allowComponentFusion"]
        if (not fusion_allowed and after["componentCount"] != before["componentCount"]
                or fusion_allowed and not 1 <= after["componentCount"] <= before["componentCount"]):
            raise GeometryRejected("REPAIR_CHANGED_COMPONENT_COUNT")
        shape_evidence = None
        if voxel_plan is not None:
            # Retained separate pieces still require an assembly decision; do
            # not silently relabel that unresolved connectivity as passing.
            if any(code != "UNEXPECTED_COMPONENT_COUNT" for code in after["errors"]):
                raise GeometryRejected("VOXEL_TOPOLOGY_NOT_ACCEPTED")
            shape_evidence = _blender_shape_samples(vertices, faces, after_vertices, after_faces,
                scale, voxel_plan["maxSurfaceDeviationMm"], limits,
                allow_fusion=fusion_allowed, source_closed=voxel_plan["sourceVolumeKnown"])
            volume_changes = []
            if voxel_plan["sourceVolumeKnown"]:
                for target in range(after["componentCount"]):
                    sources = [source for source, destination in shape_evidence["componentMapping"] if destination == target]
                    before_volume = sum(before["components"][source]["signedVolumeMm3"] for source in sources)
                    after_volume = after["components"][target]["signedVolumeMm3"]
                    relative_change = abs(after_volume - before_volume) / before_volume
                    if relative_change > voxel_plan["maxRelativeVolumeChange"]:
                        raise GeometryRejected("VOXEL_VOLUME_CHANGE_LIMIT")
                    volume_changes.append({"sourceComponents": sources,
                        "derivativeComponent": target, "relativeVolumeChange": relative_change})
            shape_evidence["componentVolumeChanges"] = volume_changes
            shape_evidence["volumeChangeStatus"] = "MEASURED" if voxel_plan["sourceVolumeKnown"] else "UNKNOWN_OPEN_SOURCE"
            shape_evidence["measuredFinalVolumesMm3"] = [c["signedVolumeMm3"] for c in after["components"]]
        if _mesh_digest(*blender_mesh_arrays(source_object, limits=limits)) != source_hash:
            raise GeometryRejected("SOURCE_GEOMETRY_CHANGED")
        return duplicate, {"schemaVersion": SCHEMA_VERSION, "status": "EXPERIMENTAL_DERIVATIVE",
            "sourceGeometrySha256": source_hash, "sourceGeometryPreserved": True,
            "derivativeGeometrySha256": _mesh_digest(after_vertices, after_faces),
            "before": before, "after": after, "operations": operations,
            "shapeChange": shape_evidence, "printReady": False, "supplierAccepted": False,
            "texturePreservation": "REQUIRES_REBAKE_AND_VISUAL_REVIEW" if voxel_plan or loops else "SOURCE_MAPS_REUSED_REVIEW_REQUIRED"}
    except Exception:
        if duplicate is not None:
            bpy.data.objects.remove(duplicate, do_unlink=True)
        if duplicate_mesh is not None and duplicate_mesh.users == 0:
            bpy.data.meshes.remove(duplicate_mesh)
        raise


def _available_memory_bytes(*, proc_root="/proc", cgroup_root="/sys/fs/cgroup", sysconf=None):
    """Estimate available CPU RAM, including only clean inactive cgroup cache.

    Linux MemAvailable includes reclaimable cache; SC_AVPHYS_PAGES reports
    currently free pages and is only a fallback. A cgroup's memory.current
    includes its file cache, so unallocated headroom alone falsely refuses
    work after large reads. Credit inactive file pages, subtracting *all*
    dirty/writeback pages conservatively; never credit active cache. This
    remains an estimate (concurrent allocators/reclaim may race), bounded by
    host availability and the cgroup limit. The separate 60% guard is unchanged.
    Optional filesystem roots/sysconf allow isolated fixture tests.
    """
    candidates = []
    host_available = None
    try:
        for line in (Path(proc_root) / "meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                host_available = int(line.split()[1]) * 1024
                if host_available < 0:
                    host_available = None
                break
    except (OSError, ValueError, IndexError):
        pass
    if host_available is None:
        try:
            read_sysconf = sysconf if sysconf is not None else os.sysconf
            host_available = int(read_sysconf("SC_AVPHYS_PAGES")) * int(read_sysconf("SC_PAGE_SIZE"))
            if host_available < 0:
                host_available = None
        except (ValueError, OSError, AttributeError):
            pass
    if host_available is not None:
        candidates.append(host_available)
    root = Path(cgroup_root)
    for directory, maximum, current, stat_keys in (
        (root, "memory.max", "memory.current", ("inactive_file", "file_dirty", "file_writeback")),
        (root / "memory", "memory.limit_in_bytes", "memory.usage_in_bytes",
         ("total_inactive_file", "total_dirty", "total_writeback")),
    ):
        try:
            limit_text = (directory / maximum).read_text().strip()
            if limit_text == "max":
                continue
            limit, used = int(limit_text), int((directory / current).read_text().strip())
            if limit < 0 or used < 0:
                continue
        except (OSError, ValueError):
            continue
        clean_inactive = 0
        try:
            stats = dict(line.split() for line in (directory / "memory.stat").read_text().splitlines())
            # Missing dirty/writeback evidence means no cache credit. Keep
            # hierarchical v1 totals together; do not mix local dirty pages
            # with descendant-inclusive inactive pages.
            inactive, dirty, writeback = (max(0, int(stats[key])) for key in stat_keys)
            clean_inactive = max(0, inactive - dirty - writeback)
        except (OSError, ValueError, KeyError):
            pass
        candidates.append(max(0, min(limit, limit - used + clean_inactive)))
    return min(candidates) if candidates else None


def _surface_labels(vertices, faces, limits):
    """Return surface IDs in the input face order, retaining every component."""
    _, f, _ = _analysis_weld(vertices, faces, None, 0)
    n = len(f)
    a = np.concatenate((f[:, 0], f[:, 1], f[:, 2]))
    b = np.concatenate((f[:, 1], f[:, 2], f[:, 0]))
    keys = (np.minimum(a, b).astype(np.uint64) << 32) | np.maximum(a, b).astype(np.uint64)
    order = np.argsort(keys, kind="stable")
    same = keys[order][1:] == keys[order][:-1]
    owner = (order % n).astype(np.int32)
    return _connected_labels(n, owner[:-1][same], owner[1:][same], limits.max_graph_rounds)


def _component_sample_faces(labels, budget=8192):
    count = int(labels.max()) + 1
    per_component = max(1, budget // count)
    result = []
    for component in range(count):
        members = np.flatnonzero(labels == component)
        selected = np.linspace(0, len(members) - 1, min(len(members), per_component), dtype=int)
        result.append(members[selected])
    return np.concatenate(result)


def _validated_component_mapping(forward, reverse, source_count, target_count, *, allow_fusion=False):
    """Account for every input and output component, including explicit fusion."""
    if set(forward) != set(range(source_count)) or set(reverse) != set(range(target_count)):
        raise GeometryRejected("VOXEL_COMPONENT_MAPPING_INCOMPLETE")
    if any(len(targets) != 1 for targets in forward.values()):
        raise GeometryRejected("VOXEL_SOURCE_COMPONENT_SPLIT_OR_AMBIGUOUS")
    mapping = {source: next(iter(targets)) for source, targets in forward.items()}
    if set(mapping.values()) != set(range(target_count)):
        raise GeometryRejected("VOXEL_OUTPUT_COMPONENT_UNACCOUNTED")
    if not allow_fusion and (source_count != target_count or len(set(mapping.values())) != source_count):
        raise GeometryRejected("VOXEL_COMPONENT_FUSION_NOT_AUTHORIZED")
    for target, sources in reverse.items():
        expected = {source for source, destination in mapping.items() if destination == target}
        # Surface samples need not land near every source once their interfaces
        # are fused inside the solid; forward witnesses still track each one.
        if not sources or not sources.issubset(expected):
            raise GeometryRejected("VOXEL_COMPONENT_MAPPING_NOT_RECIPROCAL")
    return sorted(mapping.items())


def _blender_shape_samples(before_vertices, before_faces, after_vertices, after_faces, scale, allowed_mm, limits,
                           *, allow_fusion=False, source_closed=True):
    """Bidirectional, component-stratified estimates plus complete bounds checks.

    Estimates cannot certify a global surface-distance limit. The report
    explicitly retains that unknown; a detected violation still rejects the
    derivative. Every component has explicit correspondence witnesses. With
    fusion enabled, material-interior witnesses may replace old interfaces;
    the report explicitly does not certify preservation between samples.
    """
    from mathutils.bvhtree import BVHTree
    before_labels = _surface_labels(before_vertices, before_faces, limits)
    after_labels = _surface_labels(after_vertices, after_faces, limits)
    component_count, target_count = int(before_labels.max()) + 1, int(after_labels.max()) + 1
    if (not allow_fusion and target_count != component_count
            or allow_fusion and not 1 <= target_count <= component_count):
        raise GeometryRejected("REPAIR_CHANGED_COMPONENT_COUNT")
    maxima, mappings, sample_counts, interior_counts = [], [], [], []
    for vertices, faces, labels, target_vertices, target_faces, target_labels, target_closed in (
        (before_vertices, before_faces, before_labels, after_vertices, after_faces, after_labels, True),
        (after_vertices, after_faces, after_labels, before_vertices, before_faces, before_labels, source_closed)):
        tree = BVHTree.FromPolygons(target_vertices.tolist(), target_faces.tolist(), all_triangles=True)
        ids = _component_sample_faces(labels)
        centers = vertices[faces[ids]].mean(axis=1)
        maximum = 0.0
        mapping = {}
        interior_count = 0
        for face, center in zip(ids, centers):
            nearest = tree.find_nearest(tuple(center))
            if nearest is None or nearest[0] is None or nearest[2] is None:
                raise GeometryRejected("VOXEL_SURFACE_ESTIMATE_FAILED")
            distance = float(nearest[3]) * scale
            if allow_fusion and target_closed:
                signed_side = float(np.dot(center - np.asarray(nearest[0]), np.asarray(nearest[1])))
                if signed_side <= 0:
                    distance = 0.0
                    interior_count += 1
            if distance > allowed_mm:
                raise GeometryRejected("VOXEL_SAMPLED_SHAPE_CHANGE_LIMIT")
            maximum = max(maximum, distance)
            source_id, target_id = int(labels[face]), int(target_labels[nearest[2]])
            mapping.setdefault(source_id, set()).add(target_id)
        maxima.append(maximum)
        mappings.append(mapping)
        sample_counts.append(len(ids))
        interior_counts.append(interior_count)
        del tree
    correspondence = _validated_component_mapping(mappings[0], mappings[1], component_count, target_count,
                                                   allow_fusion=allow_fusion)
    mapping = dict(correspondence)
    max_bounds_change = 0.0
    for target in range(target_count):
        sources = [source for source, destination in correspondence if destination == target]
        source_mask = np.isin(before_labels, sources)
        original = before_vertices[np.unique(before_faces[source_mask])]
        repaired = after_vertices[np.unique(after_faces[after_labels == target])]
        change = max(float(np.abs(original.min(axis=0) - repaired.min(axis=0)).max()),
                     float(np.abs(original.max(axis=0) - repaired.max(axis=0)).max())) * scale
        if change > allowed_mm:
            raise GeometryRejected("VOXEL_COMPONENT_BOUNDS_CHANGE_LIMIT")
        max_bounds_change = max(max_bounds_change, change)
    return {"method": "BIDIRECTIONAL_COMPONENT_STRATIFIED_FACE_CENTROIDS_AND_MATERIAL_WITNESSES" if allow_fusion else
                         "BIDIRECTIONAL_COMPONENT_STRATIFIED_FACE_CENTROIDS",
            "sampledMaximumDeviationMm": max(maxima), "allowedDeviationMm": allowed_mm,
            "sourceSamples": sample_counts[0], "derivativeSamples": sample_counts[1],
            "maximumComponentBoundsChangeMm": max_bounds_change,
            "componentMapping": correspondence, "surfacePreservationUncertified": True,
            "componentRetentionUncertifiedBetweenSamples": True,
            "sourceInteriorWitnesses": interior_counts[0], "derivativeInteriorWitnesses": interior_counts[1],
            "componentFusionExplicitlyAllowed": allow_fusion,
            "globalSurfaceDeviation": "UNKNOWN", "status": "ESTIMATE_WITHIN_REQUESTED_LIMIT"}
