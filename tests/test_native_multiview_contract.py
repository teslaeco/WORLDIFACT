"""Offline proof: owner byte custody, 4 real views, reviewed masks, no Meshy or paid GPU."""
import hashlib
import io
import json
import pathlib
import sys
import tempfile
import unittest
import zipfile

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]/"tools"/"native_multiview"))
from source_contract import VIEWS, MODEL, Refused,prepare_archive,prepare_mask_bundle,digest
from native_h100_mapanything import convert_predictions,require_checkpoint
from segment_foreground_draft import candidate_masks


def png(role,mask=False):
    io_obj=io.BytesIO()
    if mask:
        img=Image.new("L",(320,320),0)
        ImageDraw.Draw(img).ellipse((50,20,275,300),fill=255)
    else:
        img=Image.new("RGB",(320,320),(178,175,175))
        ImageDraw.Draw(img).ellipse((65,22,260,298), fill=(50+sum(map(ord,role))%155,60+sum(map(ord,role))%90,100+sum(map(ord,role))%135))
    img.save(io_obj,format="PNG")
    return io_obj.getvalue()


def make_archives(reviewed=True):
    b=io.BytesIO()
    sources=[]
    with zipfile.ZipFile(b,"w") as z:
        for role in VIEWS:
            raw=png(role)
            name=role+".png"
            z.writestr(name,raw)
            sources.append({"view":role,"name":name,"sha256":digest(raw),
                            "width":320,"height":320})
        z.writestr("manifest.json",json.dumps({
            "project":"WORLDIFACT","variant":"RAPPER_MULTI_VIEW","views":sources
        }))
    source=b.getvalue()
    mask_buf=io.BytesIO()
    masks=[]
    with zipfile.ZipFile(mask_buf,"w") as z:
        for role in VIEWS:
            raw=png(role,True)
            name=role+"_mask.png"
            z.writestr(name,raw)
            masks.append({"view":role,"name":name,"sha256":digest(raw)})
        z.writestr("manifest.json",json.dumps({
            "project":"WORLDIFACT","sourceSha256":digest(source),
            "reviewedForeground":reviewed,"masks":masks
        }))
    return source,mask_buf.getvalue()


class NativeMultiViewTests(unittest.TestCase):
    def setUp(self):
        self.source,self.masks=make_archives()

    def test_four_owner_views_and_masks(self):
        prepared=prepare_archive(self.source,expected_sha256=digest(self.source))
        masks=prepare_mask_bundle(prepared,self.masks)
        self.assertEqual(prepared.model_id,MODEL)
        self.assertEqual(prepared.model_license,"Apache-2.0")
        self.assertEqual([x.view for x in prepared.views],list(VIEWS))
        self.assertEqual([x.view for x in masks],list(VIEWS))
        self.assertFalse(prepared.print_ready)
        self.assertFalse(prepared.texture_8k_ready)

    def test_auto_segmentation_remains_unreviewed_and_not_gpu_admitted(self):
        prepared=prepare_archive(self.source,expected_sha256=digest(self.source))
        draft=candidate_masks(prepared)
        with zipfile.ZipFile(io.BytesIO(draft)) as z:
            metadata=json.loads(z.read("manifest.json"))
        self.assertEqual(metadata["status"],"AUTOMATED_MASK_DRAFT_REQUIRES_QA")
        self.assertFalse(metadata["reviewedForeground"])
        self.assertEqual(metadata["sourceSha256"],digest(self.source))
        self.assertEqual(len(metadata["masks"]),4)
        with self.assertRaisesRegex(Refused,"MASKS_NOT_BOUND"):
            prepare_mask_bundle(prepared,draft)

    def test_source_hash_mismatch(self):
        with self.assertRaisesRegex(Refused,"SOURCE_HASH_MISMATCH"):
            prepare_archive(self.source,expected_sha256="0"*64)

    def test_never_accept_unreviewed_masks(self):
        raw, bad=make_archives(False)
        prepared=prepare_archive(raw,expected_sha256=digest(raw))
        with self.assertRaisesRegex(Refused,"MASKS_NOT_BOUND"):
            prepare_mask_bundle(prepared,bad)

    def test_real_four_view_points_joined_no_fake_repeated_front(self):
        prepared=prepare_archive(self.source,expected_sha256=digest(self.source))
        masks=prepare_mask_bundle(prepared,self.masks)
        h=w=128
        ys,xs=np.mgrid[0:h,0:w]
        predictions=[]
        for i in range(4):
            xyz=np.stack([xs/100.0,ys/100.0,1.0+np.full((h,w),i*.3)],axis=-1)
            predictions.append({"pts3d":xyz[np.newaxis].astype(np.float32),
                "conf":np.ones((1,h,w),dtype=np.float32),
                "mask":np.ones((1,h,w,1),dtype=np.float32)})
        vertices,colors,report=convert_predictions(prepared,masks,predictions)
        self.assertEqual(len(report),4)
        self.assertEqual(len(set(x["sourceSha256"] for x in report)),4)
        self.assertGreater(len(vertices),1000)
        self.assertTrue(np.isfinite(vertices).all())
        self.assertEqual(colors.shape,vertices.shape)

    def test_missing_view_rejected(self):
        prepared=prepare_archive(self.source,expected_sha256=digest(self.source))
        masks=prepare_mask_bundle(prepared,self.masks)
        with self.assertRaisesRegex(Refused,"TRUE_FOUR_VIEW"):
            convert_predictions(prepared,masks,[{"pts3d":np.zeros((1,128,128,3))}])

    def test_pin_apache_model_bundle_hashes(self):
        with tempfile.TemporaryDirectory() as root:
            directory=pathlib.Path(root)
            (directory/"weights.safetensors").write_bytes(b"sample-fixture-only")
            (directory/".worldifact-checkpoint.json").write_text(json.dumps({
                "model":MODEL,"license":"Apache-2.0",
                "revision":"a"*40,
                "files":{"weights.safetensors":hashlib.sha256(b"sample-fixture-only").hexdigest()}
            }))
            self.assertEqual(require_checkpoint(directory)["model"],MODEL)
            (directory/"weights.safetensors").write_bytes(b"changed")
            with self.assertRaisesRegex(Refused,"MODEL_BUNDLE_UNVERIFIED"):
                require_checkpoint(directory)


if __name__=="__main__":
    unittest.main()
