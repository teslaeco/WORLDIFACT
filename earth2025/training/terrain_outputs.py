"""Export real held-out Z-row predictions as a small georeferenced, satellite-textured mesh."""
import csv
import hashlib
import io
import json
import math
import struct

from training_paths import ROOT
SITE="andes"

def terrain_indices(uv):
    """Connect one measured position per DSM block, keeping both faces upward."""
    cells = {}
    for index, (u, v) in enumerate(uv):
        if not (0 <= u <= 1 and 0 <= v <= 1):
            raise ValueError("Sample outside the terrain footprint")
        cell = (min(int(v * 4), 3), min(int(u * 4), 3))
        if cell in cells:
            raise ValueError("Two samples in one DSM block")
        cells[cell] = index
    if len(cells) != 16:
        raise ValueError("Expected one sample per DSM block")

    def area(triangle):
        (au, av), (bu, bv), (cu, cv) = (uv[i] for i in triangle)
        return (bv-av)*(cu-au) - (bu-au)*(cv-av)

    indices = []
    for row in range(3):
        for col in range(3):
            a, b = cells[row, col], cells[row, col+1]
            c, d = cells[row+1, col], cells[row+1, col+1]
            diagonals = [((a, c, b), (b, c, d)), ((a, d, b), (a, c, d))]
            margin, faces = max(((min(map(area, pair)), pair) for pair in diagonals),
                                key=lambda candidate: candidate[0])
            if margin <= 1e-7:
                raise ValueError("Terrain samples cannot form two nondegenerate upward faces")
            for face in faces:
                indices.extend(face)
    return indices


def write_glb(path, rows, height_field, image, meta):
    import numpy as np

    w,s,e,n=meta["bbox"];lon0=(w+e)/2;lat0=(s+n)/2
    zero=sum(float(r["coarse_height_m"]) for r in rows)/len(rows)
    source={r["scene"] for r in rows}
    if len(rows)!=16 or source!={meta["scene"]}:
        raise ValueError("Need all 16 held-out positions from the same scene")
    pos=[];uv=[]
    for r in rows:
        lon=float(r["longitude"]);lat=float(r["latitude"]);h=float(r[height_field])
        pos.append([(lon-lon0)*111320*math.cos(math.radians(lat0)),h-zero,-(lat-lat0)*110574])
        uv.append([(lon-w)/(e-w),(n-lat)/(n-s)])
    xyz=np.array(pos,dtype="<f4");tx=np.array(uv,dtype="<f4")
    indices=np.array(terrain_indices(uv),dtype="<u2")
    blocks=[];views=[]
    def add(data,target=None):
        offset=sum(map(len,blocks))
        v={"buffer":0,"byteOffset":offset,"byteLength":len(data)}
        if target:v["target"]=target
        views.append(v);blocks.append(data+b"\x00"*((-len(data))%4));return len(views)-1
    ip=add(xyz.tobytes(),34962);it=add(tx.tobytes(),34962);ii=add(indices.tobytes(),34963);im=add(image)
    binary=b"".join(blocks)
    j={"asset":{"version":"2.0","generator":"WORLDIFACT Earth terrain-detail experiment","copyright":"Contains modified Copernicus Sentinel data 2025. Produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved."},
       "scene":0,"scenes":[{"nodes":[0]}],"nodes":[{"mesh":0,"name":path.stem}],
       "meshes":[{"primitives":[{"attributes":{"POSITION":0,"TEXCOORD_0":1},"indices":2,"material":0}]}],
       "materials":[{"name":"Copernicus Sentinel-2 L2A TCI","doubleSided":True,"pbrMetallicRoughness":{"baseColorTexture":{"index":0},"metallicFactor":0,"roughnessFactor":1}}],
       "buffers":[{"byteLength":len(binary)}],"bufferViews":views,
       "textures":[{"source":0}],"images":[{"bufferView":im,"mimeType":"image/png"}],
       "accessors":[{"bufferView":ip,"componentType":5126,"count":16,"type":"VEC3","min":xyz.min(0).tolist(),"max":xyz.max(0).tolist()},
                    {"bufferView":it,"componentType":5126,"count":16,"type":"VEC2"},
                    {"bufferView":ii,"componentType":5123,"count":54,"type":"SCALAR"}],
       "extras":{"quantity":height_field,"horizontal_units":"local metres, equirectangular small-area approximation",
                "origin_lon_lat_orthometric_height_m":[lon0,lat0,zero],"height_datum":"EGM2008",
                "satellite_scene":meta["scene"],"acquisition_utc":meta["s2_acquisition_utc"],"up":"Y","south":"Z",
                "support":"16 held-out model evaluation positions, 18 linearly interpolated triangles; no subpixel reconstruction"}}
    text=json.dumps(j,separators=(",",":")).encode();text+=b" "*((-len(text))%4)
    total=12+8+len(text)+8+len(binary)
    path.write_bytes(struct.pack("<4sII",b"glTF",2,total)+struct.pack("<I4s",len(text),b"JSON")+text+struct.pack("<I4s",len(binary),b"BIN\0")+binary)
    raw=path.read_bytes();assert struct.unpack_from("<I",raw,8)[0]==len(raw)
    parsed=json.loads(raw[20:20+struct.unpack_from("<I",raw,12)[0]])
    assert parsed["accessors"][0]["count"]==16 and parsed["accessors"][2]["count"]==54
    return {"file":path.name,"sha256":hashlib.sha256(raw).hexdigest(),"height_field":height_field}
def main():
    import numpy as np
    from PIL import Image

    folder=ROOT/"meshes";folder.mkdir(exist_ok=True)
    meta=json.loads((ROOT/"observations"/f"{SITE}.json").read_text())
    with np.load(ROOT/"observations"/f"{SITE}.npz") as src: image=Image.fromarray(src["rgb"].transpose(1,2,0))
    png=io.BytesIO();image.save(png,format="PNG")
    outputs=[]
    for size in (16,32):
        pred=ROOT/f"run{size}"/"point-predictions.csv"
        with pred.open() as f: rows=[r for r in csv.DictReader(f) if r["site"]==SITE]
        outputs.append(write_glb(folder/f"{SITE}-adapted-{size}B.glb",rows,"adapted_height_m",png.getvalue(),meta))
        if size==16:outputs.append(write_glb(folder/f"{SITE}-copernicus-dsm.glb",rows,"dsm_height_m",png.getvalue(),meta))
    (folder/"manifest.json").write_text(json.dumps(outputs,indent=2))
if __name__=="__main__":main()
