"""Geometric counterexamples, independent of a particular robot output."""
import importlib.util
from pathlib import Path
import unittest

import numpy as np
from scipy import ndimage

spec=importlib.util.spec_from_file_location('section_core',Path(__file__).parents[1]/'section_core.py')
core=importlib.util.module_from_spec(spec);spec.loader.exec_module(core)


def open_box(shape=(61,61,45)):
    grid=np.zeros(shape,dtype=bool)
    grid[15:46,15,8:38]=True;grid[15:46,45,8:38]=True
    grid[15,15:46,8:38]=True;grid[45,15:46,8:38]=True
    # Large front slit: ordinary 3D flood filling cannot recover this interior.
    grid[26:35,15,12:34]=False
    return grid


class SectionCoreTests(unittest.TestCase):
    def test_open_shell_gets_actual_interior_not_just_closed_wall(self):
        source=open_box()
        self.assertFalse(ndimage.binary_fill_holes(source)[30,30,20])
        result,_=core.section_envelopes(source,.5,bridge_mm=.5,context_mm=1)
        self.assertTrue(result[30,30,20])
        self.assertTrue(result[20:41,20:41,14:32].all())
        self.assertTrue(result[source].all())

    def test_distinct_legs_keep_air_gap(self):
        source=np.zeros((85,45,40),bool)
        for x in [8,48]:
            source[x:x+25,8,5:35]=True;source[x:x+25,32,5:35]=True
            source[x,8:33,5:35]=True;source[x+24,8:33,5:35]=True
        result,_=core.section_envelopes(source,.5,bridge_mm=.5,context_mm=1)
        self.assertTrue(result[20,20,20]);self.assertTrue(result[60,20,20])
        self.assertFalse(result[36:45,:,10:30].any(),'No global convex hull between legs')

    def test_protected_thumb_loop_keeps_its_air(self):
        source=open_box();protected=np.zeros_like(source);protected[23:38,23:38,:]=True
        result,_=core.section_envelopes(source,.5,bridge_mm=.5,context_mm=1,protected=protected)
        self.assertFalse(result[30,30,20]);self.assertTrue(result[19,19,20])
        self.assertTrue(np.array_equal(result[protected],source[protected]))

    def test_thin_feature_and_disconnected_fragment_are_retained(self):
        source=open_box();source[53,10:20,10:25]=True
        result,_=core.section_envelopes(source,.5,bridge_mm=.5,context_mm=1)
        self.assertTrue(result[source].all())
        _, count=ndimage.label(result)
        self.assertEqual(count,2,'Never silently discard or fuse a distant component')

    def test_void_metric_does_not_confuse_between_parts_with_cavity(self):
        solid=np.zeros((50,50,10),bool)
        solid[4:20,4:20,2:8]=True;solid[30:45,4:20,2:8]=True
        _, areas=core.enclosed_section_voids(solid,.5)
        self.assertEqual(areas,[])
        solid[8:15,8:15,2:8]=False
        _, areas=core.enclosed_section_voids(solid,.5)
        self.assertEqual(len(areas),6);self.assertAlmostEqual(areas[0]['voidAreaMm2'],49*.25)

    def test_only_near_fragment_gets_a_structural_bridge(self):
        source=np.zeros((50,35,35),bool)
        source[5:20,10:25,10:25]=True
        source[21:24,15:20,15:20]=True
        source[40:43,15:20,15:20]=True
        result,repairs=core.connect_near_fragments(source.copy(),.5,np.zeros(3),max_gap_mm=1.05,radius_mm=.9)
        self.assertEqual(sum(r['connected'] for r in repairs),1)
        self.assertEqual(ndimage.label(result)[1],2)
        self.assertTrue(result[source].all())
        self.assertFalse(result[28:35].any())

    def test_short_internal_torso_band_fills_but_long_channel_stays_empty(self):
        solid=np.zeros((30,30,60),bool);solid[3:27,3:27,3:57]=True
        solid[10:20,10:20,25:30]=False  # 2.5 mm band
        solid[5:8,5:8,10:50]=False  # 20 mm genuine corridor
        protected=np.zeros_like(solid);protected[18:22,18:22,25:30]=True
        solid[18:22,18:22,25:30]=False
        result,filled=core.fill_short_vertical_core_gaps(solid,.5,protected)
        self.assertGreater(filled,0);self.assertTrue(result[15,15,27])
        self.assertFalse(result[6,6,25]);self.assertFalse(result[20,20,27])
        self.assertTrue(result[solid].all())

    def test_units_and_origin_are_physical_not_voxel_indices(self):
        mask=core.protected_mask((31,31,31),.5,np.array([-5.,-5.,-5.]),[[[0,0,0],[2,3,4]]])
        self.assertTrue(mask[10,10,10]);self.assertTrue(mask[14,16,18]);self.assertFalse(mask[15,16,18])
        self.assertEqual(int(mask.sum()),5*7*9)

    def test_bounded_resources_and_border_preconditions(self):
        source=open_box();core.validate_grid(source,.5,np.zeros(3))
        with self.assertRaises(ValueError):core.validate_grid(source,.01,np.zeros(3))
        source[0,0,0]=True
        with self.assertRaises(ValueError):core.validate_grid(source,.5,np.zeros(3))
        with self.assertRaises(ValueError):core.section_envelopes(source,.5,bridge_mm=10)


if __name__=='__main__':unittest.main()
