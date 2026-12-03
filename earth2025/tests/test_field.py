"""Offline tests for outlet lookup, source coverage and scientific units."""
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'river'))
from query_river import discharge, day_url, nearest, RECORD, tile_keys


class FieldTests(unittest.TestCase):
    def test_143m_outlet_crosses_antimeridian_into_neighbour_tile(self):
        # End coordinates follow the upstream-to-outlet fallback for a terminal reach.
        raw = RECORD.pack(77,-1,-17999990,0,-17999900,10000,833.,4,2)
        tile = gzip.compress(raw,mtime=0)
        with tempfile.TemporaryDirectory() as folder:
            d=Path(folder)
            (d/'network').write_bytes(tile)
            (d/'river-tiles.json').write_text(json.dumps({'packed':'network','tiles':{
                '0/9':{'offset':0,'size':len(tile),'count':1}}}))
            result=nearest(d,0,179.999,1,100.)
            self.assertEqual(result['reach_id'],77)
            self.assertLess(result['distance_to_outlet_km'],.145)
            self.assertEqual(result['downstream_vector_lon_lat'][1],[-179.9999,0.])
            self.assertIsNone(nearest(d,0,179.999,1,900.))
            self.assertIsNone(nearest(d,0,10,1))

    def test_empty_time_series_is_unknown_and_never_an_invented_zero(self):
        with tempfile.TemporaryDirectory() as folder:
            utc=datetime(2025,12,31,23,tzinfo=timezone.utc)
            self.assertIsNone(discharge(Path(folder),77,utc,False))
            self.assertIn('end_date=20260101',day_url(77,utc.date()))
            with self.assertRaises(ValueError):
                discharge(Path(folder),77,utc.replace(minute=1),False)

    def test_polar_cap_probes_all_longitudes(self):
        keys=list(tile_keys(89.999,70,12))
        self.assertEqual(len(set(keys)),36)

    def test_archived_network_and_water_units(self):
        qa=json.loads((ROOT/'river/data/river-QA.json').read_text())
        self.assertEqual(qa['unique_ids'],sum(qa['counts_unresolved_direct_incoming']))
        self.assertEqual(qa['finite_nonnegative_values_checked'],38*365*24)
        gauge=json.loads((ROOT/'river/data/wisla-validation.json').read_text())
        self.assertAlmostEqual(gauge['mean_model_m3s']-gauge['mean_IMGw_m3s'],
                               gauge['bias_model_minus_gauge_m3s'],places=8)
        self.assertEqual(gauge['daily_pairs'],304)
        self.assertLess(gauge['Nash_Sutcliffe_efficiency'],0)

    def test_wave_celerity_requires_two_separate_granules_and_three_bands(self):
        experiment=json.loads((ROOT/'river/optics/result.json').read_text())
        self.assertEqual(experiment['elapsed_s_from_B02'],{'B03':.527,'B04':1.005})
        sources=json.loads((ROOT/'river/optics/stac.json').read_text())
        self.assertEqual({x['id'] for x in sources['features']},{s['item'] for s in experiment['scenes']})
        for s in experiment['scenes']:
            self.assertGreater(s['land_control_windows'],0)
            self.assertLessEqual(s['accepted_water_windows'],s['water_windows'])
            self.assertLess(s['cross_band_abs_disagreement_m_s']['median'],1)
            self.assertGreater(s['apparent_crest_speed_m_s']['median'],10)
