"""Offline provider admission tests: must not spend credits or expose references."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools" / "general3d"))
from multiview_provider_contract import (
    PrivateImage, MultiViewAdmissionError, prepare_meshy, build_meshy_payload,
)


def png(seed: bytes) -> bytes:
    return b"\x89PNG\r\n\x1a\n" + seed


class MultiViewContractTests(unittest.TestCase):
    def setUp(self):
        self.images = [
            PrivateImage(png(b"front"), "image/png", "front"),
            PrivateImage(png(b"side"), "image/png", "right"),
            PrivateImage(png(b"back"), "image/png", "back"),
        ]

    def test_prepares_three_views_without_provider_call(self):
        result = prepare_meshy(self.images)
        self.assertEqual(result.status, "DRY_RUN_UNBILLED")
        self.assertEqual(result.image_count, 3)
        self.assertEqual(result.geometry_resolution, "2k")
        self.assertEqual(len(set(result.source_sha256)), 3)

    def test_payload_only_private_https(self):
        p = prepare_meshy(self.images)
        self.assertEqual(build_meshy_payload(p, ["https://private.invalid/1","https://private.invalid/2","https://private.invalid/3"])["ai_model"], "meshy-7.1")
        with self.assertRaises(MultiViewAdmissionError):
            build_meshy_payload(p, ["http://example.com"] * 3)

    def test_reject_invalid_views(self):
        with self.assertRaises(MultiViewAdmissionError):
            prepare_meshy(self.images[::-1])
        with self.assertRaises(MultiViewAdmissionError):
            prepare_meshy(self.images[:1])
        with self.assertRaises(MultiViewAdmissionError):
            prepare_meshy(self.images + [self.images[1]])

    def test_reject_bad_mime_signature(self):
        with self.assertRaises(MultiViewAdmissionError):
            prepare_meshy([PrivateImage(b"bad", "image/png", "front"), self.images[1]])

    def test_reject_unavailable_4k_geometry(self):
        with self.assertRaises(MultiViewAdmissionError):
            prepare_meshy(self.images, geometry_resolution="4k")


if __name__ == "__main__":
    unittest.main()
