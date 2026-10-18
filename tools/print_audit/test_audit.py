"""Geometric counterexamples to closure-only print acceptance; no provider calls."""
import unittest
import tempfile
from pathlib import Path

import numpy as np
import trimesh

from tools.print_audit.audit import (audit, load_mesh, probe_regions, region_points, sha256,
                                    section_summary, thickness, topology)


def curved_shell(opening=False):
    """Closed wall around a through bore, optionally an exterior-open C section."""
    # Duplicate angular seam is exact-welded below. End caps close the C wall,
    # not its open center. Thus both fixtures really are watertight volumes.
    angles = np.linspace(np.pi/3, 5*np.pi/3, 49) if opening else np.linspace(0, 2*np.pi, 73)
    rings = [(r, z) for z in (-10, 10) for r in (7, 10)]
    vertices = [[r*np.cos(t), r*np.sin(t), z] for r, z in rings for t in angles]
    n = len(angles)
    faces = []
    def quad(a, b, c, d):
        faces.extend([[a, b, c], [a, c, d]])
    for i in range(n-1):
        quad(i, i+1, 2*n+i+1, 2*n+i)             # inner wall
        quad(n+i+1, n+i, 3*n+i, 3*n+i+1)         # outer wall
        quad(i+1, i, n+i, n+i+1)                 # bottom
        quad(2*n+i, 2*n+i+1, 3*n+i+1, 3*n+i)     # top
    if opening:
        quad(0, 2*n, 3*n, n)
        quad(n-1, 2*n-1, 4*n-1, 3*n-1)
    mesh = trimesh.Trimesh(vertices=vertices, faces=faces, process=True)
    mesh.fix_normals()
    return mesh


def joined_boxes_from_grid(bridge=False):
    from skimage.measure import marching_cubes
    grid = np.zeros((30, 20, 30), dtype=np.float32)
    grid[3:12, 5:15, 3:26] = 1
    grid[18:27, 5:15, 3:26] = 1
    grid[3:27, 5:15, 3:7] = 1  # common base below the assessed leg gap
    if bridge:
        grid[10:20, 7:13, 12:16] = 1
    v, f, _, _ = marching_cubes(grid, .5)
    mesh = trimesh.Trimesh(vertices=v, faces=f, process=True)
    mesh.fix_normals()
    return mesh


class PrintAuditTests(unittest.TestCase):
    def test_closed_hollow_torso_is_rejected_as_material(self):
        hollow = curved_shell()
        self.assertTrue(topology(hollow)['structuralPass'])
        sections = section_summary(hollow, .137)
        self.assertGreater(sections['nestedVoidAreaMm2'], 150)
        result = probe_regions(hollow, [{'id': 'torso-core', 'expect': 'material',
            'boundsMm': [[-4, -4, -7], [4, 4, 7]], 'shape': 'ellipticCylinderZ', 'spacingMm': 2}])
        self.assertFalse(result['pass'])
        self.assertEqual(result['regions'][0]['matched'], 0)

    def test_filled_torso_has_material_and_no_nested_void(self):
        filled = trimesh.creation.cylinder(radius=10, height=20, sections=72)
        self.assertTrue(topology(filled)['structuralPass'])
        self.assertAlmostEqual(section_summary(filled, .137)['nestedVoidAreaMm2'], 0)
        result = probe_regions(filled, [{'id': 'torso-core', 'expect': 'material',
            'boundsMm': [[-4, -4, -7], [4, 4, 7]], 'shape': 'ellipticCylinderZ', 'spacingMm': 2}])
        self.assertTrue(result['pass'])

    def test_exterior_open_cavity_evades_nested_loop_but_not_core_probe(self):
        shape = curved_shell(opening=True)
        self.assertTrue(topology(shape)['structuralPass'])
        section = section_summary(shape, .137)
        self.assertAlmostEqual(section['nestedVoidAreaMm2'], 0)
        self.assertGreater(section['contours'][0]['envelopeDeficitAreaMm2'], 100)
        self.assertFalse(probe_regions(shape, [{'id': 'missing-core', 'expect': 'material', 'pointMm': [0, 0, 0]}])['pass'])

    def test_leg_clearance_detects_accidental_material_bridge(self):
        spec = [{'id': 'between-legs', 'expect': 'empty',
            'boundsMm': [[13, 8, 10], [16, 12, 20]], 'spacingMm': 1}]
        separated, bridged = joined_boxes_from_grid(), joined_boxes_from_grid(bridge=True)
        self.assertEqual(topology(separated)['components'], 1)
        self.assertEqual(topology(bridged)['components'], 1)
        self.assertTrue(probe_regions(separated, spec)['pass'])
        self.assertFalse(probe_regions(bridged, spec)['pass'])

    def test_thin_appendage_fails_even_on_closed_input(self):
        # Separate watertight thin detail demonstrates why topology is not a
        # thickness test. Component policy is independently checked in audit().
        detail = trimesh.creation.box(extents=[8, .8, 10])
        self.assertTrue(topology(detail)['structuralPass'])
        result = thickness(detail, 1.2, 100)
        self.assertFalse(result['pass'])
        self.assertGreater(result['belowThreshold'], 0)
        self.assertAlmostEqual(result['minimumMm'], .8, places=3)

    def test_missing_semantic_profile_is_not_a_pass(self):
        result = audit(trimesh.creation.box(extents=[10, 10, 10]),
            {'sectionStepMm': 2, 'thicknessMm': 1.2, 'wallSamples': 100, 'regions': []})
        self.assertFalse(result['configuredChecksPass'])
        self.assertIn('SOLID_CORE_NOT_ASSESSED', result['failureReasons'])
        self.assertIn('CLEARANCES_NOT_ASSESSED', result['failureReasons'])
        self.assertFalse(result['printReady'])

    def test_explicit_coordinate_offset_is_applied(self):
        model = trimesh.creation.box(extents=[10, 10, 10])
        spec = [{'id': 'core', 'expect': 'material', 'pointMm': [0, 0, -10]}]
        self.assertFalse(probe_regions(model, spec)['pass'])
        self.assertTrue(probe_regions(model, spec, [0, 0, 10])['pass'])

    def test_unbounded_or_invalid_regions_are_refused(self):
        with self.assertRaisesRegex(ValueError, 'REGION_POINT_LIMIT'):
            region_points({'boundsMm': [[0, 0, 0], [1000, 1000, 1000]], 'spacingMm': .25})
        with self.assertRaisesRegex(ValueError, 'INVALID_POINT'):
            region_points({'pointMm': [0, 0, float('nan')]})

    def test_glb_node_transform_units_and_source_preservation(self):
        original = trimesh.creation.box(extents=[.01, .02, .03])
        scene = trimesh.Scene()
        transform = np.eye(4)
        transform[:3, 3] = [.1, .2, .3]
        scene.add_geometry(original, transform=transform)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'transformed.glb'
            scene.export(path)
            before = sha256(path)
            loaded, frame = load_mesh(path)
            np.testing.assert_allclose(loaded.extents, [10, 30, 20], atol=.001)
            np.testing.assert_allclose(loaded.bounds.mean(axis=0), [100, -300, 200], atol=.001)
            self.assertEqual(before, sha256(path))
            self.assertEqual(frame, 'GLTF_METERS_Y_UP_TO_MILLIMETERS_Z_UP')

    def test_registration_scale_preserves_fixed_physical_joint_core(self):
        mesh = trimesh.creation.box(extents=[4.1, 4.1, 6.1])
        mesh.apply_translation([12, 0, 0])
        region = {'id': 'joint', 'expect': 'material', 'boundsMm': [[8, -2, -3], [12, 2, 3]],
                  'spacingMm': .25, 'physicalSizeFixed': True}
        self.assertTrue(probe_regions(mesh, [region], region_scale=1.2)['pass'])
        self.assertFalse(probe_regions(mesh, [region], region_scale=1.0)['pass'])
        scaled_extent = dict(region, physicalSizeFixed=False)
        self.assertFalse(probe_regions(mesh, [scaled_extent], region_scale=1.2)['pass'])


if __name__ == '__main__':
    unittest.main()
