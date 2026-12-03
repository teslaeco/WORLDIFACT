"""Independently recompute reported metrics from published georeferenced predictions and DSM pixels."""
import csv
import hashlib
import json
import math
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def verify(size):
    folder=ROOT/f"run{size}"
    metrics=json.loads((folder/"metrics.json").read_text())
    assert metrics["checkpoint_sha256"]==digest(folder/"elevation-row.pt")
    assert metrics["source"]["feature_code_sha256"]==digest(ROOT/"train_detail.py")
    parent=ROOT/("init16" if size==16 else "reports/r9-width32-init-20261120")/"weights-index.json"
    assert metrics["source"]["base_index_sha256"]==digest(parent)
    index=json.loads(parent.read_text())
    assert set(index["shards"])==set(metrics["feature_layers_verified"])
    assert len(index["shards"])==len(metrics["feature_layers_verified"])
    assert sum(s["parameters"] for s in index["shards"].values())==metrics["total_parameters_in_loaded_modules"]
    with (folder/"point-predictions.csv").open() as f: predictions=list(csv.DictReader(f))
    assert len({(r["longitude"],r["latitude"]) for r in predictions})==len(predictions)
    for rec in metrics["data_records"]:
        path=ROOT/"observations"/(rec["name"]+".npz")
        assert digest(path)==rec["sha256"]
        with np.load(path) as ds:
            elev=ds["dsm"];scl=ds["scl"]
        w,s,e,n=rec["bbox"]
        for q in [r for r in predictions if r["site"]==rec["name"]]:
            lon=float(q["longitude"]);lat=float(q["latitude"])
            y=int(32*(n-lat)/(n-s));x=int(32*(lon-w)/(e-w))
            assert scl[y,x] in [4,5,11]
            assert math.isclose(float(elev[y,x]),float(q["dsm_height_m"]),abs_tol=0.0001)
            assert q["scene"]==rec["scene"] and q["split"]==rec["split"]
    models={"coarse_baseline":"coarse_height_m","native_before":"native_before_height_m","after":"adapted_height_m"}
    for split in ("train","validation","test"):
        group=[r for r in predictions if r["split"]==split]
        for stage,col in models.items():
            err=np.array([float(r[col])-float(r["dsm_height_m"]) for r in group])
            target=metrics[stage][split]
            assert target["n"]==len(err)
            assert math.isclose(target["rmse_m"],float(np.sqrt(np.mean(err**2))),abs_tol=0.0001)
            assert math.isclose(target["mae_m"],float(np.mean(abs(err))),abs_tol=0.0001)
    return {"size":size,"observations":len(predictions),"verified_fields":list(models),"test":metrics["after"]["test"]}
if __name__=="__main__":
    for k in (16,32):
        print(json.dumps(verify(k)))
