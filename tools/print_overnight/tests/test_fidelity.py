import importlib.util
from pathlib import Path
import unittest
import numpy as np

spec=importlib.util.spec_from_file_location('fidelity',Path(__file__).parents[1]/'fidelity.py')
fidelity=importlib.util.module_from_spec(spec);spec.loader.exec_module(fidelity)


class FidelityTests(unittest.TestCase):
    def test_forward_registration_scales_translation_in_correct_order(self):
        source=np.array([[0.,0.,5.],[10.,20.,205.]])
        actual,floor=fidelity.register_source(source,3,1.2)
        np.testing.assert_allclose(actual,[[0,0,3.6],[12,24,243.6]])
        self.assertEqual(floor,5)
        np.testing.assert_array_equal(source,[[0,0,5],[10,20,205]])

    def test_added_projection_gap_is_not_reported_as_matched_displacement(self):
        old=np.ones((5,5));old[2,2]=np.nan
        new=np.ones((5,5))*.5
        source={'depth':old,'position':-np.ones((5,5)),'normalDotRay':-np.ones((5,5))}
        candidate={'depth':new,'position':-np.ones((5,5)),'normalDotRay':-np.ones((5,5))}
        result,masks=fidelity.projection_metrics(source,candidate,.25,0,'front')
        self.assertEqual(result['candidateOnlyPixels'],1)
        self.assertEqual(result['referenceEnclosedProjectionGapsNowHitPixels'],1)
        self.assertEqual(result['newHitsBeyondReferenceProjectionEnvelopePixels'],0)
        self.assertEqual(result['qualifiedOutwardSurfaceDepthChange']['count'],24)
        self.assertAlmostEqual(result['qualifiedOutwardSurfaceDepthChange']['medianAbsoluteMm'],.5)
        self.assertTrue(masks['added'][2,2])

    def test_internal_backside_hit_is_excluded_from_exterior_metric(self):
        source={'depth':np.array([[1.,10.]]),'position':np.array([[-1.,5.]]),'normalDotRay':np.array([[-1.,-1.]])}
        candidate={'depth':np.array([[.5,.5]])}
        result,_=fidelity.projection_metrics(source,candidate,1,0,'front')
        self.assertEqual(result['allMatchedFirstHitDepthChange']['count'],2)
        self.assertEqual(result['qualifiedOutwardSurfaceDepthChange']['count'],1)
        self.assertEqual(result['qualifiedOutwardSurfaceDepthChange']['maximumAbsoluteMm'],.5)

    def test_opposite_views_reverse_horizontal_axis_and_ray(self):
        bounds=np.array([[-10,-5,4],[10,5,204]])
        front,fd,fm=fidelity.ray_grid(bounds,'front',32,64)
        back,bd,bm=fidelity.ray_grid(bounds,'back',32,64)
        np.testing.assert_allclose(front[:,0],-back[:,0])
        np.testing.assert_allclose(fd,-bd)
        self.assertAlmostEqual(fm['pixelAreaMm2'],(20/32)*(200/64))
        self.assertEqual(bm['horizontalSign'],-1)


if __name__=='__main__':unittest.main()
