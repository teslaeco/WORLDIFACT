"""Offline checks for geolocation and observation order in the public point export."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'training'))
from predictions import verify_observations


class PredictionIdentityTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            dict(name="a", scene="first", split="train", bbox=[0, 0, 1, 1], sha256="a" * 64),
            dict(name="b", scene="second", split="test", bbox=[1, 0, 2, 1], sha256="b" * 64),
        ]
        identity = {"model": 32, "data": [r["sha256"] for r in self.rows]}
        self.features = {"identity": copy.deepcopy(identity)}
        self.weights = {"identity": copy.deepcopy(identity)}
        self.report = {"source": copy.deepcopy(identity), "data_records": copy.deepcopy(self.rows)}

    def verify(self):
        verify_observations(32, self.rows, self.features, self.weights, self.report)

    def test_exact_identity_is_accepted(self):
        self.verify()

    def test_swapped_regions_with_equal_record_count_are_rejected(self):
        self.rows.reverse()
        with self.assertRaisesRegex(ValueError, "ordered observation hashes"):
            self.verify()

    def test_relabelled_scene_or_footprint_is_rejected_even_for_identical_pixels(self):
        for key, changed in (("scene", "replacement"), ("split", "validation"), ("bbox", [-1, 0, 1, 1])):
            with self.subTest(key=key):
                self.rows = copy.deepcopy(self.report["data_records"])
                self.rows[0][key] = changed
                with self.assertRaisesRegex(ValueError, "metadata"):
                    self.verify()

    def test_swapped_checkpoint_is_rejected(self):
        self.weights["identity"]["model"] = 16
        with self.assertRaisesRegex(ValueError, "different runs"):
            self.verify()
