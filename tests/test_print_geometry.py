"""Real offline NumPy mesh regressions; no provider, Blender or paid requests."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/runpod_worker"))
from print_geometry import (AnalysisLimits, GeometryRejected, assess_mesh,
                            cap_selected_holes, validate_hole_loop, validate_voxel_request,
                            _validated_component_mapping, _available_memory_bytes)


PROFILE = {"units": "mm", "process": "FDM", "material": "PLA", "heightMm": 200,
           "nozzleMm": 0.4, "lineWidthMm": 0.45, "layerHeightMm": 0.2,
           "minWallMm": 1.8, "minFeatureMm": 1.2, "clearanceMm": 0.3,
           "supportPolicy": "REVIEW_REQUIRED", "supplierAccepted": False}


def cube(offset=(0, 0, 0), size=1.0):
    vertices = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0],
                         [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]], dtype=float)
    faces = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7],
                      [0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5],
                      [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7]], dtype=np.int32)
    return vertices * size + np.asarray(offset), faces


def combine(*meshes):
    vertices, faces, offset = [], [], 0
    for v, f in meshes:
        vertices.append(v)
        faces.append(f + offset)
        offset += len(v)
    return np.concatenate(vertices), np.concatenate(faces)


def torus(nu=16, nv=8):
    points = []
    for u in np.arange(nu) * 2 * np.pi / nu:
        for v in np.arange(nv) * 2 * np.pi / nv:
            points.append(((3 + np.cos(v)) * np.cos(u), (3 + np.cos(v)) * np.sin(u), np.sin(v)))
    faces = []
    for u in range(nu):
        for v in range(nv):
            a = u * nv + v
            b = ((u + 1) % nu) * nv + v
            c = ((u + 1) % nu) * nv + (v + 1) % nv
            d = u * nv + (v + 1) % nv
            faces.extend(((a, b, c), (a, c, d)))
    return np.asarray(points), np.asarray(faces, dtype=np.int32)


class AvailableMemoryEstimate(unittest.TestCase):
    def fixture_estimate(self, *, host_kib=8_000_000, current=7_000_000_000,
                         maximum=8_000_000_000, stat=None, v1=False,
                         fallback_pages=100, fallback_page_size=4096):
        with tempfile.TemporaryDirectory(prefix="worldifact-memory-estimate-") as temporary:
            root = Path(temporary)
            proc, cgroup = root / "proc", root / "cgroup"
            proc.mkdir(); cgroup.mkdir()
            if host_kib is not None:
                (proc / "meminfo").write_text(f"MemFree: 1 kB\nMemAvailable: {host_kib} kB\n")
            directory = cgroup / "memory" if v1 else cgroup
            directory.mkdir(exist_ok=True)
            (directory / ("memory.limit_in_bytes" if v1 else "memory.max")).write_text(str(maximum))
            (directory / ("memory.usage_in_bytes" if v1 else "memory.current")).write_text(str(current))
            if stat is not None:
                (directory / "memory.stat").write_text("".join(f"{key} {value}\n" for key, value in stat.items()))

            def read_sysconf(name):
                if host_kib is not None:
                    raise AssertionError("Free pages must not override Linux MemAvailable")
                return {"SC_AVPHYS_PAGES": fallback_pages, "SC_PAGE_SIZE": fallback_page_size}[name]

            return _available_memory_bytes(proc_root=proc, cgroup_root=cgroup, sysconf=read_sysconf)

    def test_clean_inactive_cache_is_available_but_dirty_writeback_and_active_are_not(self):
        estimate = self.fixture_estimate(stat={"inactive_file": 3_000_000_000,
            "file_dirty": 400_000_000, "file_writeback": 100_000_000,
            "active_file": 20_000_000_000})
        self.assertEqual(estimate, 3_500_000_000)

    def test_available_estimate_respects_both_host_and_cgroup_caps(self):
        clean = {"inactive_file": 20_000_000_000, "file_dirty": 0, "file_writeback": 0}
        self.assertEqual(self.fixture_estimate(stat=clean), 8_000_000_000)
        self.assertEqual(self.fixture_estimate(host_kib=1_000_000, stat=clean), 1_024_000_000)

    def test_missing_dirty_evidence_and_dirty_dominated_cache_receive_no_credit(self):
        self.assertEqual(self.fixture_estimate(stat={"inactive_file": 5_000_000_000}), 1_000_000_000)
        self.assertEqual(self.fixture_estimate(stat={"inactive_file": 50,
            "file_dirty": 100, "file_writeback": 100}), 1_000_000_000)

    def test_memavailable_is_preferred_and_free_pages_are_fallback_only(self):
        self.assertEqual(self.fixture_estimate(maximum="max"), 8_192_000_000)
        self.assertEqual(self.fixture_estimate(host_kib=None, maximum="max"), 409_600)

    def test_v1_uses_hierarchical_inactive_and_dirty_totals(self):
        estimate = self.fixture_estimate(v1=True, stat={"total_inactive_file": 3_000_000_000,
            "total_dirty": 400_000_000, "total_writeback": 100_000_000,
            "inactive_file": 4_000_000_000, "dirty": 0, "writeback": 0})
        self.assertEqual(estimate, 3_500_000_000)


class GeometryScreening(unittest.TestCase):
    def test_closed_cube_is_topology_candidate_with_unknown_manufacturing_checks(self):
        report = assess_mesh(*cube(), mm_per_unit=1, profile=PROFILE)
        self.assertTrue(report["topologyPassed"])
        self.assertEqual(report["status"], "EXPERIMENTAL_CANDIDATE")
        self.assertEqual(report["componentCount"], 1)
        self.assertEqual(report["dimensionsMm"], [1.0, 1.0, 1.0])
        self.assertAlmostEqual(report["components"][0]["signedVolumeMm3"], 1)
        self.assertFalse(report["printReady"])
        self.assertFalse(report["supplierAccepted"])
        for name in ("selfIntersections", "wallThickness", "featureThickness", "slicer",
                     "referenceFidelity", "physicalPrint", "supplierApproval"):
            self.assertEqual(report["checks"][name]["status"], "UNKNOWN", name)
        json.dumps(report, allow_nan=False)

    def test_missing_face_exposes_boundary_even_with_positive_surface_integral(self):
        vertices, faces = cube()
        report = assess_mesh(vertices, faces[1:], mm_per_unit=1)
        self.assertFalse(report["topologyPassed"])
        self.assertEqual(report["checks"]["boundaryEdges"]["count"], 3)
        self.assertIn("OPEN_BOUNDARIES", report["errors"])
        self.assertEqual(report["checks"]["signedVolume"]["status"], "FAIL")

    def test_two_closed_floating_components_are_retained_and_rejected_as_one_part(self):
        meshes = combine(cube(), cube((3, 0, 0), size=0.1))
        report = assess_mesh(*meshes, mm_per_unit=1)
        self.assertEqual(report["componentCount"], 2)
        self.assertEqual(sum(c["triangles"] for c in report["components"]), 24)
        self.assertEqual(report["checks"]["boundaryEdges"]["count"], 0)
        self.assertIn("UNEXPECTED_COMPONENT_COUNT", report["errors"])
        self.assertFalse(report["topologyPassed"])
        assembly = assess_mesh(*meshes, mm_per_unit=1, expected_components=2)
        self.assertTrue(assembly["topologyPassed"])
        self.assertFalse(assembly["printReady"])

    def test_point_touch_is_not_a_surface_connection(self):
        report = assess_mesh(*combine(cube(), cube((1, 1, 1))), mm_per_unit=1)
        self.assertEqual(report["componentCount"], 2)
        self.assertEqual(report["checks"]["pointTouchVertices"]["count"], 1)
        self.assertEqual(report["checks"]["nonManifoldVertices"]["count"], 1)
        self.assertEqual(report["checks"]["boundaryEdges"]["count"], 0)
        self.assertFalse(report["topologyPassed"])

    def test_edge_touch_is_rejected_despite_single_surface_graph_component(self):
        report = assess_mesh(*combine(cube(), cube((1, 1, 0))))
        self.assertEqual(report["componentCount"], 1)
        self.assertGreater(report["checks"]["nonManifoldEdges"]["count"], 0)
        self.assertFalse(report["topologyPassed"])

    def test_pinched_vertex_fans_detected_when_surfaces_reconnect_elsewhere(self):
        vertices, faces = torus()
        vertices[8 * 8 + 4] = vertices[0]
        report = assess_mesh(vertices, faces)
        self.assertEqual(report["componentCount"], 1)
        self.assertEqual(report["checks"]["boundaryEdges"]["count"], 0)
        self.assertEqual(report["checks"]["nonManifoldEdges"]["count"], 0)
        self.assertGreater(report["checks"]["nonManifoldVertices"]["count"], 0)
        self.assertFalse(report["topologyPassed"])

    def test_uv_seams_are_welded_on_analysis_copy_without_changing_source(self):
        vertices, faces = cube()
        unwrapped = vertices[faces].reshape((-1, 3))
        split_faces = np.arange(len(unwrapped), dtype=np.int32).reshape((-1, 3))
        before = (unwrapped.tobytes(), split_faces.tobytes())
        report = assess_mesh(unwrapped, split_faces)
        self.assertTrue(report["topologyPassed"])
        self.assertEqual(report["analysisVertices"], 8)
        self.assertEqual(report["welding"]["mergedVertexCount"], 28)
        self.assertEqual(before, (unwrapped.tobytes(), split_faces.tobytes()))
        self.assertFalse(report["physicalScaleConfirmed"])
        self.assertIsNone(report["dimensionsMm"])

    def test_nonzero_weld_is_scaled_bounded_and_cannot_change_input(self):
        vertices, faces = cube()
        unwrapped = vertices[faces].reshape((-1, 3))
        unwrapped[2] += 1e-6
        split_faces = np.arange(len(unwrapped), dtype=np.int32).reshape((-1, 3))
        before = unwrapped.tobytes()
        with self.assertRaisesRegex(GeometryRejected, "WELD_REQUIRES_PHYSICAL_SCALE"):
            assess_mesh(unwrapped, split_faces, weld_tolerance_mm=0.01)
        with self.assertRaisesRegex(GeometryRejected, "INVALID_WELD_TOLERANCE"):
            assess_mesh(unwrapped, split_faces, mm_per_unit=1, weld_tolerance_mm=0.1)
        report = assess_mesh(unwrapped, split_faces, mm_per_unit=1, weld_tolerance_mm=0.01)
        self.assertTrue(report["topologyPassed"])
        self.assertEqual(unwrapped.tobytes(), before)
        self.assertTrue(report["welding"]["analysisOnly"])

    def test_inverted_body_and_single_reversed_face_are_separate_failures(self):
        vertices, faces = cube()
        inverted = assess_mesh(vertices, faces[:, ::-1])
        self.assertEqual(inverted["checks"]["inconsistentWindingEdges"]["count"], 0)
        self.assertEqual(inverted["checks"]["signedVolume"]["negativeVolumeComponents"], 1)
        faces[0] = faces[0, ::-1]
        inconsistent = assess_mesh(vertices, faces)
        self.assertEqual(inconsistent["checks"]["inconsistentWindingEdges"]["count"], 3)
        self.assertFalse(inconsistent["topologyPassed"])

    def test_zero_area_and_duplicate_faces_cannot_pass(self):
        vertices, faces = cube()
        degenerate = assess_mesh(vertices, np.concatenate((faces, [[0, 0, 1]])))
        self.assertEqual(degenerate["checks"]["degenerateFaces"]["count"], 1)
        self.assertFalse(degenerate["topologyPassed"])
        duplicate = assess_mesh(vertices, np.concatenate((faces, faces[:1])))
        self.assertEqual(duplicate["checks"]["duplicateFaces"]["count"], 1)
        self.assertFalse(duplicate["topologyPassed"])
        flat = assess_mesh(np.array([[0., 0, 0], [1, 0, 0], [0, 1, 0]]),
                           np.array([[0, 1, 2], [2, 1, 0]]))
        self.assertEqual(flat["checks"]["signedVolume"]["zeroVolumeComponents"], 1)
        self.assertFalse(flat["topologyPassed"])

    def test_intentional_torus_opening_preserved_and_no_fill_is_performed(self):
        vertices, faces = torus()
        before = (vertices.tobytes(), faces.tobytes())
        report = assess_mesh(vertices, faces, mm_per_unit=10)
        self.assertTrue(report["topologyPassed"])
        self.assertEqual(report["componentCount"], 1)
        self.assertEqual(before, (vertices.tobytes(), faces.tobytes()))
        self.assertEqual(report["input"]["triangles"], len(faces))

    def test_units_and_translation_do_not_change_measured_volume(self):
        millimeters = assess_mesh(*cube(size=10), mm_per_unit=1)
        meters = assess_mesh(*cube(size=0.01), mm_per_unit=1000)
        translated = assess_mesh(*cube(offset=(1e9, -1e9, 1e9), size=10), mm_per_unit=1)
        for result in (meters, translated):
            self.assertTrue(result["topologyPassed"])
            self.assertEqual(result["dimensionsMm"], millimeters["dimensionsMm"])
            self.assertAlmostEqual(result["components"][0]["signedVolumeMm3"], 1000)

    def test_profile_threshold_does_not_pretend_wall_thickness_was_measured(self):
        vertices, faces = cube()
        vertices[:, 0] *= 0.1
        report = assess_mesh(vertices, faces, mm_per_unit=1, profile=PROFILE)
        self.assertTrue(report["topologyPassed"])
        self.assertEqual(report["checks"]["wallThickness"]["status"], "UNKNOWN")
        self.assertFalse(report["printReady"])

    def test_all_degenerate_faces_fail_with_json_safe_report(self):
        report = assess_mesh(np.array([[0., 0, 0], [1, 0, 0], [2, 0, 0]]), np.array([[0, 1, 2]]))
        self.assertFalse(report["topologyPassed"])
        self.assertEqual(report["componentCount"], 0)
        self.assertEqual(report["checks"]["degenerateFaces"]["count"], 1)
        json.dumps(report, allow_nan=False)

    def test_invalid_geometry_and_resource_limits_refuse_before_analysis(self):
        vertices, faces = cube()
        for replacement in (np.array([[float("nan"), 0, 0]] * 8),
                            np.array([[float("inf"), 0, 0]] * 8)):
            with self.assertRaisesRegex(GeometryRejected, "NONFINITE_VERTICES"):
                assess_mesh(replacement, faces)
        for invalid in (faces.astype(float), faces.astype(bool), np.array([[0, 1]])):
            with self.assertRaisesRegex(GeometryRejected, "TRIANGLE_INDICES_REQUIRED"):
                assess_mesh(vertices, invalid)
        for invalid in (np.array([[-1, 1, 2]]), np.array([[0, 1, 8]])):
            with self.assertRaisesRegex(GeometryRejected, "FACE_INDEX_OUT_OF_RANGE"):
                assess_mesh(vertices, invalid)
        with self.assertRaisesRegex(GeometryRejected, "GEOMETRY_RESOURCE_LIMIT"):
            assess_mesh(vertices, faces, limits=AnalysisLimits(max_faces=10))
        with self.assertRaisesRegex(GeometryRejected, "GEOMETRY_RESOURCE_LIMIT"):
            assess_mesh(vertices, faces, limits=AnalysisLimits(max_workspace_bytes=1024))
        for scale in (0, -1, True, float("nan"), float("inf")):
            with self.assertRaisesRegex(GeometryRejected, "INVALID_PHYSICAL_SCALE"):
                assess_mesh(vertices, faces, mm_per_unit=scale)


class BoundedRepairPreflight(unittest.TestCase):
    def plan(self, report=None, profile=None, **overrides):
        if report is None:
            report = assess_mesh(*cube(), mm_per_unit=1, profile=PROFILE)
        settings = {"voxel_size_mm": 0.1, "max_surface_deviation_mm": 0.3,
                    "max_relative_volume_change": 0.1,
                    "available_memory_bytes": 8 * 1024**3}
        settings.update(overrides)
        return validate_voxel_request(report, PROFILE if profile is None else profile, **settings)

    def test_explicit_voxel_profile_has_resource_and_provenance_evidence(self):
        plan = self.plan()
        self.assertEqual(plan["gridAxesUpperBound"], [16, 16, 16])
        self.assertEqual(plan["gridCellsUpperBound"], 4096)
        self.assertEqual(plan["memoryGuardStatus"], "PASS")
        self.assertFalse(plan["removeDisconnected"])
        self.assertFalse(plan["preserveTextureMaps"])
        self.assertFalse(plan["memoryEstimateIsGuaranteedBound"])

    def test_profile_process_material_scale_and_source_volume_are_required(self):
        for key in ("process", "material", "units", "nozzleMm", "minWallMm"):
            profile = copy.deepcopy(PROFILE)
            del profile[key]
            with self.subTest(key=key), self.assertRaisesRegex(GeometryRejected, "EXPLICIT_FDM_PROFILE"):
                self.plan(profile=profile)
        unknown_scale = assess_mesh(*cube())
        with self.assertRaisesRegex(GeometryRejected, "PHYSICAL_SCALE"):
            self.plan(report=unknown_scale)
        vertices, faces = cube()
        open_mesh = assess_mesh(vertices, faces[1:], mm_per_unit=1)
        with self.assertRaisesRegex(GeometryRejected, "SOURCE_VOLUME_NOT_VERIFIABLE"):
            self.plan(report=open_mesh)
        plan = self.plan(report=open_mesh, allow_open_surface=True)
        self.assertFalse(plan["sourceVolumeKnown"])
        self.assertEqual(plan["volumeChangeStatus"], "UNKNOWN_OPEN_SOURCE")

    def test_open_box_targeted_cap_is_a_real_closed_copy_with_identical_source_vertices(self):
        vertices, faces = cube()
        open_faces = np.delete(faces, [2, 3], axis=0)
        unchanged = vertices.tobytes(), open_faces.tobytes()
        repaired_vertices, repaired_faces, audit = cap_selected_holes(vertices, open_faces,
            mm_per_unit=1, hole_vertex_loops=[[4, 5, 6, 7]], max_diameter_mm=1.5, profile=PROFILE)
        self.assertEqual(unchanged, (vertices.tobytes(), open_faces.tobytes()))
        self.assertEqual(repaired_vertices.tobytes(), vertices.tobytes())
        self.assertEqual(audit["before"]["checks"]["boundaryEdges"]["count"], 4)
        self.assertTrue(audit["after"]["topologyPassed"])
        self.assertAlmostEqual(audit["after"]["components"][0]["signedVolumeMm3"], 1)
        self.assertEqual(len(repaired_faces), len(faces))
        self.assertFalse(audit["printReady"])
        self.assertFalse(audit["after"]["printReady"])
        self.assertNotEqual(audit["sourceGeometrySha256"], audit["derivativeGeometrySha256"])

    def test_cap_refuses_interior_edges_and_duplicate_fill_attempt(self):
        vertices, faces = cube()
        with self.assertRaisesRegex(GeometryRejected, "SELECTED_LOOP_IS_NOT_A_BOUNDARY"):
            cap_selected_holes(vertices, faces, mm_per_unit=1,
                hole_vertex_loops=[[4, 5, 6, 7]], max_diameter_mm=1.5)
        open_faces = np.delete(faces, [2, 3], axis=0)
        with self.assertRaisesRegex(GeometryRejected, "SELECTED_LOOP_IS_NOT_A_BOUNDARY"):
            cap_selected_holes(vertices, open_faces, mm_per_unit=1,
                hole_vertex_loops=[[4, 5, 6, 7], [4, 5, 6, 7]], max_diameter_mm=1.5)

    def test_fusion_is_explicit_and_cannot_account_for_a_missing_source_by_omission(self):
        before = assess_mesh(*combine(cube(size=10), cube((10.1, 0, 0), size=10)), mm_per_unit=1)
        self.assertEqual(before["componentCount"], 2)
        plan = self.plan(report=before, allow_component_fusion=True)
        self.assertTrue(plan["allowComponentFusion"])
        forward, reverse = {0: {0}, 1: {0}}, {0: {0, 1}}
        with self.assertRaisesRegex(GeometryRejected, "FUSION_NOT_AUTHORIZED"):
            _validated_component_mapping(forward, reverse, 2, 1)
        self.assertEqual(_validated_component_mapping(forward, reverse, 2, 1, allow_fusion=True),
                         [(0, 0), (1, 0)])
        with self.assertRaisesRegex(GeometryRejected, "MAPPING_INCOMPLETE"):
            _validated_component_mapping({0: {0}}, {0: {0}}, 2, 1, allow_fusion=True)
        with self.assertRaisesRegex(GeometryRejected, "SPLIT_OR_AMBIGUOUS"):
            _validated_component_mapping({0: {0, 1}, 1: {1}}, {0: {0}, 1: {0, 1}}, 2, 2,
                                          allow_fusion=True)

    def test_tiny_parts_cannot_disappear_inside_fusion_displacement_allowance(self):
        report = assess_mesh(*combine(cube(size=10), cube((20, 0, 0), size=.1)), mm_per_unit=1)
        with self.assertRaisesRegex(GeometryRejected, "COMPONENT_TOO_SMALL_TO_TRACK"):
            self.plan(report=report, allow_component_fusion=True)

    def test_multiple_closed_components_are_tracked_without_automatic_deletion(self):
        report = assess_mesh(*combine(cube(), cube((3, 0, 0), size=0.2)), mm_per_unit=1)
        plan = self.plan(report=report)
        self.assertEqual(plan["trackedSourceComponents"], 2)
        self.assertFalse(plan["removeDisconnected"])
        self.assertFalse(report["topologyPassed"])

    def test_200mm_pilot_uses_explicit_opt_in_limits_and_actual_memory_guard(self):
        vertices, faces = cube()
        vertices *= [70, 100, 200]
        report = assess_mesh(vertices, faces, mm_per_unit=1)
        with self.assertRaisesRegex(GeometryRejected, "VOXEL_RESOURCE_LIMIT"):
            self.plan(report=report, voxel_size_mm=0.3, max_surface_deviation_mm=0.6)
        limits = AnalysisLimits(max_voxel_axis=1024, max_voxel_cells=128_000_000,
                                max_workspace_bytes=2 * 1024**3)
        plan = self.plan(report=report, voxel_size_mm=0.3, max_surface_deviation_mm=0.6,
                         limits=limits, available_memory_bytes=16 * 1024**3)
        self.assertEqual(plan["gridAxesUpperBound"][2], 673)
        self.assertLess(plan["gridCellsUpperBound"], 128_000_000)
        with self.assertRaisesRegex(GeometryRejected, "INSUFFICIENT_CPU_MEMORY"):
            self.plan(report=report, voxel_size_mm=0.3, max_surface_deviation_mm=0.6,
                      limits=limits, available_memory_bytes=1024**3)

    def test_resolution_and_allowed_change_cannot_expand_without_bounds(self):
        for kwargs in ({"voxel_size_mm": 0.5}, {"max_relative_volume_change": 0.5},
                       {"max_surface_deviation_mm": 0.05}, {"voxel_size_mm": True}):
            with self.subTest(kwargs=kwargs), self.assertRaises(GeometryRejected):
                self.plan(**kwargs)
        with self.assertRaisesRegex(GeometryRejected, "INVALID_ANALYSIS_LIMITS"):
            AnalysisLimits(max_voxel_cells=128_000_001)

    def test_targeted_convex_cap_keeps_explicit_selected_vertices_only(self):
        vertices = np.array([[0., 0, 0], [.3, 0, 0], [.3, .3, 0], [0, .3, 0], [9, 9, 9]])
        before = vertices.tobytes()
        self.assertEqual(validate_hole_loop(vertices, [0, 1, 2, 3], max_diameter_mm=.5), (0, 1, 2, 3))
        self.assertEqual(vertices.tobytes(), before)

    def test_untargeted_large_concave_nonplanar_or_self_crossing_caps_refuse(self):
        square = np.array([[0., 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]])
        with self.assertRaisesRegex(GeometryRejected, "HOLE_DIAMETER_LIMIT"):
            validate_hole_loop(square, [0, 1, 2, 3], max_diameter_mm=.2)
        nonplanar = square.copy()
        nonplanar[2, 2] = .1
        with self.assertRaisesRegex(GeometryRejected, "NONPLANAR"):
            validate_hole_loop(nonplanar, [0, 1, 2, 3], max_diameter_mm=2)
        concave = np.array([[0., 0, 0], [1, 0, 0], [.2, .2, 0], [0, 1, 0]])
        with self.assertRaisesRegex(GeometryRejected, "NONCONVEX"):
            validate_hole_loop(concave, [0, 1, 2, 3], max_diameter_mm=2)
        pentagon = np.array([(np.cos(a), np.sin(a), 0) for a in np.arange(5) * 2 * np.pi / 5])
        with self.assertRaises(GeometryRejected):
            validate_hole_loop(pentagon, [0, 2, 4, 1, 3], max_diameter_mm=2)
        with self.assertRaisesRegex(GeometryRejected, "INVALID_HOLE_LOOP"):
            validate_hole_loop(square, [0, 1, 1], max_diameter_mm=2)


@unittest.skipUnless(os.environ.get("WORLDIFACT_TEST_BLENDER_BIN"), "Explicit offline Blender binary not supplied")
class ActualBlenderRepairs(unittest.TestCase):
    """Optional actual CPU checks; reports are kept distinct from NumPy checks."""
    @classmethod
    def setUpClass(cls):
        script = '''import json,sys
from pathlib import Path
import bpy
import numpy as np
sys.path.insert(0, MODULE_DIR)
from print_geometry import repair_blender_copy, blender_mesh_arrays, GeometryRejected

VERTICES = np.array([[0.,0,0],[1,0,0],[1,1,0],[0,1,0],[0,0,1],[1,0,1],[1,1,1],[0,1,1]])
FACES = np.array([[0,2,1],[0,3,2],[4,5,6],[4,6,7],[0,1,5],[0,5,4],
                 [1,2,6],[1,6,5],[2,3,7],[2,7,6],[3,0,4],[3,4,7]])

def object_for(name, vertices, faces):
    mesh=bpy.data.meshes.new(name);mesh.from_pydata(vertices.tolist(), [], faces.tolist());mesh.update()
    obj=bpy.data.objects.new(name,mesh);bpy.context.scene.collection.objects.link(obj)
    return obj

results = {}
open_box=object_for('Open Box',VERTICES,np.delete(FACES,[2,3],axis=0))
original=tuple(a.tobytes() for a in blender_mesh_arrays(open_box))
cap, cap_audit=repair_blender_copy(open_box,mm_per_unit=1,profile=PROFILE,
    hole_vertex_loops=[[4,5,6,7]],hole_max_diameter_mm=1.5)
results['cap']=cap_audit
assert original == tuple(a.tobytes() for a in blender_mesh_arrays(open_box))

try:
    repaired, audit=repair_blender_copy(open_box,mm_per_unit=1,profile=PROFILE,
        voxel={'voxelSizeMm':0.1,'maxSurfaceDeviationMm':0.6,'maxRelativeVolumeChange':0.15,
               'allowOpenSurface':True})
    results['openVoxel']=audit
except GeometryRejected as exc:
    results['openVoxel']={'refused':str(exc)}

two=object_for('Two close pieces',np.concatenate((VERTICES*10,VERTICES*10+[10.1,0,0])),
               np.concatenate((FACES,FACES+8)))
original_two=tuple(a.tobytes() for a in blender_mesh_arrays(two))
try:
    fused,audit=repair_blender_copy(two,mm_per_unit=1,profile=PROFILE,
        voxel={'voxelSizeMm':0.3,'maxSurfaceDeviationMm':0.6,'maxRelativeVolumeChange':0.15,
               'allowComponentFusion':True})
    results['fusion']=audit
except GeometryRejected as exc:
    results['fusion']={'refused':str(exc)}
assert original_two == tuple(a.tobytes() for a in blender_mesh_arrays(two))

tiny=object_for('Retain tiny piece',np.concatenate((VERTICES*10,VERTICES*.1+[20,0,0])),
               np.concatenate((FACES,FACES+8)))
try:
    repaired,audit=repair_blender_copy(tiny,mm_per_unit=1,profile=PROFILE,
        voxel={'voxelSizeMm':0.3,'maxSurfaceDeviationMm':0.6,'maxRelativeVolumeChange':0.15})
    results['tiny']=audit
except GeometryRejected as exc:
    results['tiny']={'refused':str(exc)}

Path(OUTPUT).write_text(json.dumps(results,allow_nan=False))
'''
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            source, output = directory / "repair_check.py", directory / "result.json"
            source.write_text("MODULE_DIR=" + repr(str(ROOT / "tools/runpod_worker")) + "\nPROFILE="
                + repr(PROFILE) + "\nOUTPUT=" + repr(str(output)) + "\n" + script)
            result = subprocess.run([os.environ["WORLDIFACT_TEST_BLENDER_BIN"], "--background", "--factory-startup",
                "--disable-autoexec", "--python-exit-code", "3", "--python", str(source)],
                check=False, capture_output=True, text=True, timeout=180)
            if result.returncode != 0:
                raise AssertionError("Offline Blender repair check failed: " + result.stdout[-4000:] + result.stderr[-2000:])
            cls.results = json.loads(output.read_text())

    def test_actual_targeted_cap_closes_box_on_a_preserved_source_copy(self):
        result = self.results["cap"]
        self.assertTrue(result["sourceGeometryPreserved"])
        self.assertTrue(result["after"]["topologyPassed"])
        self.assertAlmostEqual(result["after"]["components"][0]["signedVolumeMm3"], 1)
        self.assertFalse(result["printReady"])

    def test_actual_opted_open_voxel_candidate_keeps_unknown_original_volume(self):
        result = self.results["openVoxel"]
        self.assertNotIn("refused", result, result)
        self.assertTrue(result["after"]["topologyPassed"])
        self.assertEqual(result["shapeChange"]["volumeChangeStatus"], "UNKNOWN_OPEN_SOURCE")
        self.assertTrue(result["shapeChange"]["surfacePreservationUncertified"])
        self.assertFalse(result["printReady"])

    def test_actual_purposeful_fusion_accounts_for_both_original_components(self):
        result = self.results["fusion"]
        self.assertNotIn("refused", result, result)
        self.assertEqual(result["before"]["componentCount"], 2)
        self.assertEqual(result["after"]["componentCount"], 1)
        self.assertEqual(result["shapeChange"]["componentMapping"], [[0, 0], [1, 0]])
        self.assertFalse(result["printReady"])

    def test_actual_remesh_refuses_when_a_tiny_component_disappears(self):
        self.assertEqual(self.results["tiny"].get("refused"), "REPAIR_CHANGED_COMPONENT_COUNT")


if __name__ == "__main__":
    unittest.main(verbosity=2)
