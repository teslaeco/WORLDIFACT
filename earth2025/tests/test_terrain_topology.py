"""Check that jittered observation points produce an upward, connected terrain."""
from pathlib import Path
import sys
import unittest

TRAINING = Path(__file__).resolve().parents[1] / "training"
sys.path.insert(0, str(TRAINING))
from terrain_outputs import terrain_indices
sys.path.remove(str(TRAINING))


class TerrainTopologyTest(unittest.TestCase):
    def test_jittered_samples_have_positive_area_and_are_independent_of_csv_order(self):
        # The exact observation-pixel offsets used by the Andes training and export.
        uv = [((8*(i%4)+(5*i+2)%8+.5)/32, (8*(i//4)+(3*i+1)%8+.5)/32) for i in range(16)]
        def triangles(points):
            indices = terrain_indices(points)
            self.assertEqual(len(indices), 54)
            self.assertEqual(set(indices), set(range(16)))
            result = []
            for i in range(0, len(indices), 3):
                a, b, c = (points[k] for k in indices[i:i+3])
                self.assertGreater((b[1]-a[1])*(c[0]-a[0]) - (b[0]-a[0])*(c[1]-a[1]), 1e-7)
                result.append((a,b,c))
            return result
        self.assertEqual(triangles(uv), triangles(uv[::-1]))
        with self.assertRaisesRegex(ValueError, "Two samples"):
            terrain_indices(uv[:-1]+uv[:1])
