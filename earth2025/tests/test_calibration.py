"""Check held-out terrain scores directly from the geolocated point predictions."""
import csv
import hashlib
import json
import math
from pathlib import Path
import unittest


ROOT=Path(__file__).resolve().parents[1]/'training'


class NativeTerrainTests(unittest.TestCase):
    def test_recompute_before_and_after_scores_on_both_heldout_sites(self):
        evidence=json.loads((ROOT/'calibration-evidence.json').read_text())
        self.assertEqual(set(evidence['runs']),{'16','32'})
        source_sha=hashlib.sha256((ROOT/'train_detail.py').read_bytes()).hexdigest()
        for size,report in evidence['runs'].items():
            self.assertEqual(report['source']['feature_code_sha256'],source_sha)
            self.assertEqual(report['trained_parameter_elements'],report['numerically_changed_elements'])
            self.assertLess(report['trained_parameter_elements'],report['total_parameters_in_loaded_modules'])
            with (ROOT/f'run{size}/point-predictions.csv').open() as f:
                test_rows=[r for r in csv.DictReader(f) if r['split']=='test']
            self.assertEqual({r['site'] for r in test_rows},{'andes','nevada'})
            for which,col in [('after','adapted_height_m'),('native_before','native_before_height_m')]:
                err=[float(r[col])-float(r['dsm_height_m']) for r in test_rows]
                stats=report[which]['test']
                self.assertEqual(stats['n'],len(err))
                self.assertAlmostEqual(math.sqrt(sum(e**2 for e in err)/len(err)),stats['rmse_m'],places=4)
                self.assertAlmostEqual(sum(abs(e) for e in err)/len(err),stats['mae_m'],places=4)
