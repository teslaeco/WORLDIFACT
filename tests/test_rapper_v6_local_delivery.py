import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"/"rapper_v6"))
from verify_local_delivery import (InvalidDelivery, ROLES, KINDS, validate,
                                   jpeg_dimensions, glb_counts)


def jpg32():
    # Minimal valid header structure for parser tests (not intended for display).
    return b"\xff\xd8\xff\xc0\x00\x11\x08\x00\x20\x00\x20"+b"\x01\x01\x11\x00"+b"\x00"*4+b"\xff\xd9"


def glb():
    spec={"asset":{"version":"2.0"},
          "accessors":[{"count":3}],
          "meshes":[{"primitives":[{"indices":0,"attributes":{"TEXCOORD_0":0,"NORMAL":0}}]}]}
    data=json.dumps(spec).encode()
    data+=b" "*((-len(data))%4)
    binary=b"\x00"*12
    total=12+8+len(data)+8+len(binary)
    return (struct.pack("<4sII",b"glTF",2,total)
            +struct.pack("<I4s",len(data),b"JSON")+data
            +struct.pack("<I4s",len(binary),b"BIN\x00")+binary)


def sha(raw):return hashlib.sha256(raw).hexdigest()


def fixture(root):
    b=glb()
    geo=root/"WORLDIFACT_Rapper_V6_GEOMETRY_ONLY_UV.glb"
    geo.write_bytes(b)
    p={"status":"EXPERIMENTAL_REVIEW_REQUIRED","generatedOnRunpod":False,
       "geometry":{"file":geo.name,"sha256":sha(b),"bytes":len(b)},
       "meshCount":1,"triangles":1,"texturePacks":{}}
    for role in ROLES:
        maps=[]
        dest=root/"textures"/role
        dest.mkdir(parents=True)
        zipname=f"WORLDIFACT_Rapper_V6_Textures_{role}.zip"
        with zipfile.ZipFile(root/zipname,"w",compression=zipfile.ZIP_STORED) as archive:
            for kind in KINDS:
                image=jpg32()
                name=f"textures/{role}/{kind}.jpg"
                path=root/name
                path.write_bytes(image)
                archive.write(path,name,compress_type=zipfile.ZIP_STORED)
                maps.append({"file":name,"sha256":sha(image),"bytes":len(image),"resolution":[32,32]})
        data=(root/zipname).read_bytes()
        p["texturePacks"][role]={"zip":zipname,"zipBytes":len(data),"zipSha256":sha(data),"maps":maps}
    return p


class OfflineV6Tests(unittest.TestCase):
    def test_real_jpeg_header_not_filename(self):
        self.assertEqual(jpeg_dimensions(jpg32()),(32,32))
        with self.assertRaises(InvalidDelivery):jpeg_dimensions(b"8k-image.jpg")

    def test_binary_glb_parses(self):
        with tempfile.TemporaryDirectory() as name:
            p=Path(name)/"test.glb";p.write_bytes(glb())
            self.assertEqual(glb_counts(p)["meshes"],1)

    def test_all_ten_immutable_role_pack_hashes_required(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);p=fixture(root)
            result=validate(root,p)
            self.assertEqual(result["status"],"VERIFIED_OFFLINE_ASSETS_ONLY")
            self.assertEqual(result["textureImages"],30)
            self.assertFalse(result["runpodGpuVerified"])
            self.assertFalse(result["worldifactHostingVerified"])

    def test_wrong_byte_and_missing_material_fail_closed(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);p=fixture(root)
            image=root/"textures"/"stone"/"normal.jpg"
            image.write_bytes(image.read_bytes()+b"x")
            with self.assertRaisesRegex(InvalidDelivery,"IMAGE_SHA_MISMATCH"):validate(root,p)
            p["texturePacks"].pop("hoodie")
            with self.assertRaisesRegex(InvalidDelivery,"ALL_TEN_MATERIAL_ROLES_REQUIRED"):validate(root,p)

    def test_false_gpu_proof_rejected(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);p=fixture(root)
            p["generatedOnRunpod"]=True
            with self.assertRaisesRegex(InvalidDelivery,"UNSUPPORTED_GPU_PROVENANCE"):validate(root,p)


if __name__=="__main__":unittest.main()
