"""Export geographically located height-detail predictions from a verified optimizer checkpoint."""
import argparse
import csv
import json
from pathlib import Path
import numpy as np
import torch
from init16 import ROOT, sha
from train_detail import dataset

def export(size):
    out=ROOT / f"run{size}"
    report=json.loads((out/"metrics.json").read_text())
    fp=out/"features.pt"; cp=out/"elevation-row.pt"
    assert sha(fp)==report["features_sha256"] and sha(cp)==report["checkpoint_sha256"]
    f=torch.load(fp,weights_only=True,mmap=True); w=torch.load(cp,weights_only=True,mmap=True)
    rows,_,_,z,valid=dataset()
    new=(f["h"]@w["row"]+w["bias"])*w["scale_m"]
    prior=(f["h"]@f["base_w"]+f["base_b"])*w["scale_m"]
    fields=["site","scene","split","longitude","latitude","coarse_height_m","dsm_height_m","native_before_height_m","adapted_height_m"]
    with (out/"point-predictions.csv").open("w",newline="") as stream:
        writer=csv.writer(stream); writer.writerow(fields)
        for j,r in enumerate(rows):
            west,south,east,north=r["bbox"]
            with np.load(ROOT/"observations"/(r["name"]+".npz")) as sample: dem=sample["dsm"]
            for i in range(16):
                if not valid[j,i]: continue
                a,b=divmod(i,4)
                y,x=8*a+(3*i+1)%8,8*b+(5*i+2)%8
                longitude=west+(x+.5)*(east-west)/32
                latitude=north-(y+.5)*(north-south)/32
                height=float(dem[y,x]);coarse=height-float(z[j,i])
                writer.writerow([r["name"],r["scene"],r["split"],longitude,latitude,coarse,height,
                                 coarse+float(prior[j,i]),coarse+float(new[j,i])])
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("size",type=int,choices=[16,32]);export(p.parse_args().size)
