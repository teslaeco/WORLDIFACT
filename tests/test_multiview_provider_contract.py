"""Offline Meshy 7.1 admission tests: zero network and zero credits."""
import io
import pathlib
import sys
import unittest
from PIL import Image

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"tools"/"general3d"))
from multiview_provider_contract import (
    PrivateImage, MultiViewAdmissionError, prepare_meshy, build_meshy_payload,
)


def png(seed: int) -> bytes:
    stream=io.BytesIO()
    Image.new("RGB",(256,256),(seed,seed//2,255-seed)).save(stream,"PNG")
    return stream.getvalue()


class MultiViewContractTests(unittest.TestCase):
    def setUp(self):
        self.images=[
            PrivateImage(png(10),"image/png","front"),
            PrivateImage(png(20),"image/png","three_quarter"),
            PrivateImage(png(30),"image/png","right"),
            PrivateImage(png(40),"image/png","back"),
        ]

    def test_8k_pbr_four_distinct_views(self):
        p=prepare_meshy(self.images)
        self.assertEqual(p.image_count,4)
        self.assertEqual(p.status,"DRY_RUN_UNBILLED")
        self.assertEqual(p.credits_estimate,40)
        x=build_meshy_payload(p,self.images)
        self.assertEqual(x["texture_resolution"],"8k")
        self.assertEqual(x["geometry_resolution"],"2k")
        self.assertEqual(x["target_formats"],["glb","obj","fbx","3mf"])
        self.assertTrue(x["enable_pbr"])
        self.assertEqual(x["texture_image_urls"],x["image_urls"])
        self.assertFalse(x["should_remesh"])
        self.assertFalse(x["image_enhancement"])
        self.assertTrue(all(url.startswith("data:image/png;base64,") for url in x["image_urls"]))
        self.assertNotIn("https://",str(x))

    def test_no_source_substitution_after_admission(self):
        p=prepare_meshy(self.images)
        changed=list(self.images)
        changed[3]=PrivateImage(png(50),"image/png","back")
        with self.assertRaises(MultiViewAdmissionError):build_meshy_payload(p,changed)

    def test_wrong_or_duplicate_views_rejected(self):
        for bad in (self.images[::-1], self.images[:1],
                    self.images+[self.images[-1]],
                    [self.images[0],PrivateImage(self.images[1].content,"image/png","front")]):
            with self.assertRaises(MultiViewAdmissionError):prepare_meshy(bad)

    def test_duplicate_bytes_rejected(self):
        with self.assertRaises(MultiViewAdmissionError):
            prepare_meshy([self.images[0],PrivateImage(self.images[0].content,"image/png","back")])

    def test_fake_data_uri_and_webp_rejected(self):
        with self.assertRaises(MultiViewAdmissionError):
            prepare_meshy([PrivateImage(b"data:image/png;base64,AAAA","image/png","front"),self.images[-1]])
        with self.assertRaises(MultiViewAdmissionError):
            prepare_meshy([PrivateImage(png(1),"image/webp","front"),self.images[-1]])

    def test_4k_geometry_and_other_models_rejected(self):
        with self.assertRaises(MultiViewAdmissionError):
            prepare_meshy(self.images,geometry_resolution="4k")
        with self.assertRaises(MultiViewAdmissionError):
            prepare_meshy(self.images,model="latest")


if __name__=="__main__":unittest.main()
