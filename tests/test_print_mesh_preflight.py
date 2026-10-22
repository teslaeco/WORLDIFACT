"""Fixture-only unit tests for the offline STL preflight; no GPU or downloads."""
import importlib.util, struct, tempfile, unittest
from pathlib import Path
source=Path(__file__).resolve().parents[1]/'tools/print_mesh_preflight.py'
spec=importlib.util.spec_from_file_location('printqa',source)
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
a=(0,0,0);b=(10,0,0);c=(0,10,0);d=(0,0,10)
tetra=[(a,c,b),(a,b,d),(a,d,c),(b,c,d)]
def write(path,faces):
    with path.open('wb') as f:
        f.write(b'\0'*80+struct.pack('<I',len(faces)))
        for p,q,r in faces:f.write(struct.pack('<12fH',0,0,0,*p,*q,*r,0))
class PrintPreflight(unittest.TestCase):
    def test_watertight_only_passes_geometry_never_print_certification(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'tetra.stl';write(p,tetra);v=mod.analyze_stl(p)
            self.assertTrue(v['geometryPassed']);self.assertFalse(v['printReady'])
            self.assertEqual(v['volumeMm3'],166.667)
            self.assertEqual(v['nonmanifoldEdges'],0)
            self.assertIn('minimum_wall_thickness',v['notChecked'])
    def test_missing_face_or_inverted_face_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'test.stl';write(p,tetra[:3]);v=mod.analyze_stl(p)
            self.assertFalse(v['geometryPassed']);self.assertGreater(v['nonmanifoldEdges'],0)
            last=tetra[3];write(p,[*tetra[:3],(last[0],last[2],last[1])])
            v=mod.analyze_stl(p);self.assertFalse(v['geometryPassed'])
            self.assertGreater(v['windingDefects'],0)
    def test_unknown_units_truncated_and_nonfinite_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'bad.stl';write(p,tetra)
            with self.assertRaises(ValueError):mod.analyze_stl(p,'cm')
            p.write_bytes(p.read_bytes()[:-1])
            with self.assertRaises(ValueError):mod.analyze_stl(p)
            write(p,tetra);raw=bytearray(p.read_bytes())
            struct.pack_into('<f',raw,96,float('nan'));p.write_bytes(raw)
            with self.assertRaises(ValueError):mod.analyze_stl(p)
if __name__=='__main__':unittest.main()
