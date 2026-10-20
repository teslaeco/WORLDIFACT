"""Verify a private owner-selected V6 geometry + texture delivery using stdlib only.

No network access, secrets, GPU use or asset upload. Never infer visual acceptance
from mesh/texture counts or image headers.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import re
import struct
import zipfile

ROLES=frozenset(("stone","hoodie","denim","cap","cream_leather","green_suede",
                 "gold","eyes","sclera","black_plastic"))
KINDS=frozenset(("baseColor","normal","metallicRoughness"))
MAX_BYTES=512*1024*1024


class InvalidDelivery(ValueError):
    pass


def require(ok,reason):
    if not ok:raise InvalidDelivery(reason)


def file_hash(path:Path):
    h=hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()


def jpeg_dimensions(data:bytes):
    """Read actual JPEG SOF dimensions; extension and declared dimensions are not proof."""
    require(data[:2]==b"\xff\xd8","TEXTURE_NOT_JPEG")
    at=2
    while at<len(data)-3:
        if data[at]!=0xff:
            at+=1;continue
        while at<len(data) and data[at]==0xff:at+=1
        marker=data[at];at+=1
        if marker in (0xd8,0xd9,0x01) or 0xd0<=marker<=0xd7:continue
        require(at+2<=len(data),"BAD_JPEG_MARKER")
        width=int.from_bytes(data[at:at+2],"big")
        require(width>=2 and at+width<=len(data),"BAD_JPEG_LENGTH")
        if marker in (0xc0,0xc1,0xc2,0xc3,0xc5,0xc6,0xc7,0xc9,0xca,0xcb,0xcd,0xce,0xcf):
            require(width>=7,"BAD_JPEG_SOF")
            h,w=struct.unpack_from(">HH",data,at+3)
            require(32<=h<=16384 and 32<=w<=16384,"BAD_JPEG_IMAGE_SIZE")
            return (w,h)
        at+=width
    raise InvalidDelivery("JPEG_SOF_MISSING")


def glb_counts(path:Path):
    require(path.is_file() and 40<path.stat().st_size<MAX_BYTES,"GEOMETRY_MISSING")
    with path.open("rb") as f:
        magic,version,size=struct.unpack("<4sII",f.read(12))
        require(magic==b"glTF" and version==2 and size==path.stat().st_size,
                "GEOMETRY_GLB_INVALID_HEADER")
        n,kind=struct.unpack("<I4s",f.read(8))
        require(kind==b"JSON" and n<100*1024*1024,"GEOMETRY_GLB_INVALID_JSON")
        spec=json.loads(f.read(n))
    require(spec.get("asset",{}).get("version")=="2.0","GEOMETRY_GLTF_VERSION")
    triangles=0
    uvCount=0
    a=spec.get("accessors",[])
    for mesh in spec.get("meshes",[]):
        for prim in mesh.get("primitives",[]):
            idx=prim.get("indices")
            require(type(idx) is int and 0<=idx<len(a),"TRIANGLE_INDICES_REQUIRED")
            triangles+=a[idx].get("count",0)//3
            attrs=prim.get("attributes",{})
            if "TEXCOORD_0" in attrs and "NORMAL" in attrs:uvCount+=1
    return {"meshes":len(spec.get("meshes",[])),
            "triangles":triangles,"uvWithNormals":uvCount}


def validate(root:Path,manifest:dict):
    require(manifest.get("status")=="EXPERIMENTAL_REVIEW_REQUIRED","WRONG_RELEASE_STATUS")
    require(manifest.get("generatedOnRunpod") is False,"UNSUPPORTED_GPU_PROVENANCE")
    geo=manifest.get("geometry",{})
    require(re.fullmatch(r"WORLDIFACT_Rapper_V6_[A-Za-z0-9_]+\.glb",geo.get("file","")) is not None,
            "GEOMETRY_UNEXPECTED_NAME")
    path=root/geo["file"]
    require(path.is_file() and path.stat().st_size==geo["bytes"] and
            file_hash(path)==geo["sha256"],"GEOMETRY_BYTES_SHA_MISMATCH")
    facts=glb_counts(path)
    require(facts["meshes"]==manifest["meshCount"] and
            facts["triangles"]==manifest["triangles"] and
            facts["uvWithNormals"]>=manifest["meshCount"],"GLB_MESH_UV_FACTS_MISMATCH")
    packs=manifest.get("texturePacks",{})
    require(set(packs)==ROLES,"ALL_TEN_MATERIAL_ROLES_REQUIRED")
    for role,pack in packs.items():
        expected_name="WORLDIFACT_Rapper_V6_Textures_"+role+".zip"
        require(pack.get("zip")==expected_name,"ZIP_NAME_WRONG")
        p=root/expected_name
        require(p.is_file() and p.stat().st_size==pack["zipBytes"] and
                file_hash(p)==pack["zipSha256"],"ZIP_SHA_MISMATCH:"+role)
        with zipfile.ZipFile(p) as z:
            require(z.testzip() is None,"ZIP_CRC_MISMATCH:"+role)
            require(len(z.infolist())==3 and set(z.namelist())==
                {f"textures/{role}/{kind}.jpg" for kind in KINDS},"ZIP_ROLE_CONTENT_MISMATCH")
            require(all(x.compress_type==zipfile.ZIP_STORED and x.file_size<=MAX_BYTES
                       for x in z.infolist()),"ZIP_MUST_BE_STORED")
            require(len(pack["maps"])==3,"MAPS_MISSING")
            for item in pack["maps"]:
                match=re.fullmatch(rf"textures/{role}/(baseColor|normal|metallicRoughness)\.jpg",
                                   item.get("file",""))
                require(match is not None,"IMAGE_NAME_INVALID")
                name=item["file"]
                data=z.read(name)
                require(file_hash(root/name)==item["sha256"] and
                        hashlib.sha256(data).hexdigest()==item["sha256"] and
                        len(data)==item["bytes"],"IMAGE_SHA_MISMATCH")
                require(list(jpeg_dimensions(data))==item["resolution"],
                        "IMAGE_RESOLUTION_MISMATCH")
    return {"status":"VERIFIED_OFFLINE_ASSETS_ONLY","meshes":facts["meshes"],
            "triangles":facts["triangles"],"materialGroups":len(packs),
            "textureImages":sum(len(x["maps"]) for x in packs.values()),
            "runpodGpuVerified":False,"worldifactHostingVerified":False,
            "humanFidelityAccepted":False}


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("asset_directory")
    args=parser.parse_args()
    root=Path(args.asset_directory)
    manifest=json.loads((root/"WORLDIFACT_Rapper_V6_VERIFIED_QA.json").read_text())
    print(json.dumps(validate(root,manifest),indent=2))
