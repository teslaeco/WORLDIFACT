import importlib.util
from pathlib import Path
import unittest
import tempfile
import zipfile
import numpy as np
from scipy import ndimage

spec=importlib.util.spec_from_file_location('recess_core',Path(__file__).parents[1]/'recess_core.py')
core=importlib.util.module_from_spec(spec);spec.loader.exec_module(core)

class RecessCoreTests(unittest.TestCase):
    def test_inset_retains_solid_core_and_recess_between_existing_panels(self):
        envelope=np.zeros((41,41,41),bool);envelope[5:36,5:36,5:36]=True
        source=np.zeros_like(envelope)
        source[5:36,5,5:36]=True
        source[17:24,5,5:36]=False  # genuine gap between frontal panel surfaces
        source[5,5:36,5:36]=True;source[35,5:36,5:36]=True
        source[5:36,35,5:36]=True
        result,report=core.inset_and_attach(envelope,source,np.zeros_like(source),.5,1.5)
        result|=source
        self.assertTrue(result[20,20,20],'Core centre remains material')
        self.assertTrue(result[10,5:10,20].all(),'Existing panel attaches inward to core')
        self.assertFalse(result[20,5,20],'Missing panel remains visibly recessed')
        self.assertTrue(result[20,9,20],'Recess terminates in actual solid material')
        self.assertTrue(result[source].all())
        self.assertGreater(report['surfaceVoxelsAttachedInward'],0)

    def test_protected_hand_air_never_receives_inferred_core_or_ribs(self):
        envelope=np.zeros((31,31,31),bool);envelope[3:28,3:28,3:28]=True
        protected=np.zeros_like(envelope);protected[12:19,3:28,3:28]=True
        source=np.zeros_like(envelope);source[12:19,3,3:28]=True
        result,_=core.inset_and_attach(envelope,source,protected,.5,.9)
        self.assertFalse(result[protected].any())

    def test_distant_surface_is_reported_without_unbounded_bridge(self):
        envelope=np.zeros((51,31,31),bool);envelope[3:28,3:28,3:28]=True
        source=np.zeros_like(envelope);source[40,12:20,12:20]=True
        result,report=core.inset_and_attach(envelope,source,np.zeros_like(source),.5,.9)
        self.assertEqual(report['surfaceVoxelsAttachedInward'],0)
        self.assertEqual(report['surfaceVoxelsBeyondInwardRibLimit'],64)
        self.assertFalse(result[30:].any())

    def test_truncated_or_source_losing_checkpoint_is_refused(self):
        occupied=np.zeros((9,9,9),bool);occupied[4,4,4]=True
        solid=occupied.copy();solid[3,4,4]=True
        values=dict(solid=solid,occupied=occupied,protected=np.zeros_like(solid),
                    origin=np.zeros(3),pitch_mm=.35,samples=np.zeros((1,3)),scale_factor=1.)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'grid.npz'
            core.save_grid_checked(path,**values)
            self.assertTrue(core.verify_grid_checkpoint(path)['checkpointReadbackVerified'])
            full=path.read_bytes();path.write_bytes(full[:-30])
            with self.assertRaises((ValueError,zipfile.BadZipFile,EOFError)):
                core.verify_grid_checkpoint(path)
            values['solid']=solid.copy();values['solid'][4,4,4]=False
            np.savez_compressed(path,**values)
            with self.assertRaisesRegex(ValueError,'lost original source'):
                core.verify_grid_checkpoint(path)

    def test_wrist_load_paths_fill_four_mm_cores_without_entering_thumb_height(self):
        origin=np.array([-44.,-5.,106.8]);pitch=.35
        solid=np.zeros((253,25,30),bool)
        # Existing disconnected surface points are retained as the cores are added.
        solid[12,12,5]=True;solid[240,12,5]=True
        result,report=core.wrist_load_paths(solid,pitch,origin)
        x=origin[0]+np.arange(solid.shape[0])*pitch
        y=origin[1]+np.arange(solid.shape[1])*pitch
        z=origin[2]+np.arange(solid.shape[2])*pitch
        for centre in [-40.,40.]:
            inner=(x[:,None]-centre)**2+(y[None,:]+1)**2<=2**2
            core_points=inner[:,:,None]&((z>=108)&(z<=115))[None,None,:]
            self.assertTrue(result[core_points].all(),'Full declared load core must contain material')
        self.assertTrue(result[solid].all(),'Original wrist surfaces must be retained')
        self.assertFalse(result[:,:,z<=107].any(),'Thumb air height must remain unchanged')
        self.assertFalse(result[(x>-35)&(x<35)].any(),'Joint cores cannot bridge arm-to-body air')
        self.assertGreater(report['addedVolumeMm3'],0)
        with self.assertRaises(ValueError):core.wrist_load_paths(solid,.5,origin)

if __name__=='__main__':unittest.main()
