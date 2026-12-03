"""Export geographically located height-detail predictions from a verified optimizer checkpoint."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import tempfile


def verify_observations(size, rows, features, weights, report):
    identity = features["identity"]
    if identity != weights["identity"] or identity != report["source"] or identity["model"] != size:
        raise ValueError("The features, trained row and metrics belong to different runs")
    if [row["sha256"] for row in rows] != identity["data"]:
        raise ValueError("The ordered observation hashes differ from the feature cache")
    if rows != report["data_records"]:
        raise ValueError("Observation metadata differ from the training report")


def export(size):
    import numpy as np
    import torch
    from init16 import ROOT, sha
    from train_detail import dataset

    out = ROOT / f"run{size}"
    report = json.loads((out / "metrics.json").read_text())
    fp, cp = out / "features.pt", out / "elevation-row.pt"
    if sha(fp) != report["features_sha256"] or sha(cp) != report["checkpoint_sha256"]:
        raise ValueError("Feature or checkpoint checksum mismatch")
    f = torch.load(fp, weights_only=True, mmap=True)
    w = torch.load(cp, weights_only=True, mmap=True)
    rows, _, _, z, valid = dataset()
    verify_observations(size, rows, f, w, report)

    new = (f["h"] @ w["row"] + w["bias"]) * w["scale_m"]
    prior = (f["h"] @ f["base_w"] + f["base_b"]) * w["scale_m"]
    if new.shape != z.shape or prior.shape != z.shape or valid.shape != z.shape:
        raise ValueError("Feature sample dimensions differ from the observations")

    fields = ["site", "scene", "split", "longitude", "latitude", "coarse_height_m", "dsm_height_m",
              "native_before_height_m", "adapted_height_m"]
    temporary = tempfile.NamedTemporaryFile(mode="w", newline="", dir=out, delete=False)
    pending = Path(temporary.name)
    try:
        with temporary as stream:
            writer = csv.writer(stream)
            writer.writerow(fields)
            for j, row in enumerate(rows):
                west, south, east, north = row["bbox"]
                path = ROOT / "observations" / (row["name"] + ".npz")
                source = path.read_bytes()
                if hashlib.sha256(source).hexdigest() != row["sha256"]:
                    raise ValueError(f"Observation changed during export: {row['name']}")
                with np.load(io.BytesIO(source), allow_pickle=False) as sample:
                    dem = sample["dsm"]
                for i in range(16):
                    if not valid[j, i]:
                        continue
                    a, b = divmod(i, 4)
                    y, x = 8*a + (3*i+1) % 8, 8*b + (5*i+2) % 8
                    longitude = west + (x+.5)*(east-west)/32
                    latitude = north - (y+.5)*(north-south)/32
                    height = float(dem[y, x])
                    coarse = height - float(z[j, i])
                    writer.writerow([row["name"], row["scene"], row["split"], longitude, latitude,
                                     coarse, height, coarse + float(prior[j, i]), coarse + float(new[j, i])])
        pending.replace(out / "point-predictions.csv")
    finally:
        pending.unlink(missing_ok=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("size", type=int, choices=[16, 32])
    export(p.parse_args().size)
