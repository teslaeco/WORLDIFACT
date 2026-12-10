"""One local CPU forward pass over the historical Andes inputs with the original R10 modules."""
import argparse
import csv
import hashlib
import json
import math
import os
import resource
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path, help="Local R9/R10/R7 heritage archive")
    parser.add_argument("--output", required=True, type=Path, help="New directory for this CPU run")
    parser.add_argument("--trained-row", type=Path, help="Optional original pinned elevation-row.pt")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    train = root / "earth2025/training"
    pub = root / "public/experiments/lighthouse/terrain"
    archive = args.archive.resolve()
    evidence = json.loads((pub / "evidence.json").read_text())
    model_source = archive / "reconstruction-r7-20261119/session/surface_flow.py"
    index = archive / "r9-width32-init-20261120/weights-index.json"
    overlay = archive / "r10-multiview-20261120/training/latest.pt"
    points, texture = train / "run32/point-predictions.csv", pub / "texture.png"
    required = [(model_source, "72e4f83a908c1e8001b428403233126e68231fd50cb621b827d59b8f282a16a0"),
                (index, evidence["parent_index_sha256"]), (overlay, evidence["r10_overlay_sha256"]),
                (points, evidence["point_predictions_sha256"]), (texture, evidence["texture_sha256"])]
    if args.trained_row:
        required.append((args.trained_row, evidence["calibrated_output_row_sha256"]))
    for path, digest in required:
        if sha(path) != digest:
            raise ValueError(f"Unexpected input bytes for {path.name}")

    # This is deliberately separate from both the heritage archive and earlier run caches.
    run = args.output.resolve()
    run.mkdir(parents=True, exist_ok=False)
    os.environ["WORLDIFACT_ARCHIVE"] = str(archive)
    os.environ["EARTH_TRAIN_ROOT"] = str(run)
    sys.path.insert(0, str(train))
    from terrain_outputs import write_glb
    from train_detail import extract
    import numpy as np
    import torch
    from PIL import Image

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    with points.open() as stream:
        rows = [r for r in csv.DictReader(stream) if r["site"] == "andes"]
    assert len(rows) == 16 and {r["scene"] for r in rows} == {evidence["scene"]}
    west, south, east, north = evidence["bounds_lon_lat"]
    with Image.open(texture) as image:
        rgb = np.asarray(image).transpose(2, 0, 1).astype("float32") / 255
    xs = np.zeros((1, len(rows), 36), dtype="float32")
    for i, row in enumerate(rows):
        col = round((float(row["longitude"]) - west) / (east - west) * 32 - 0.5)
        line = round((north - float(row["latitude"])) / (north - south) * 32 - 0.5)
        assert 0 <= col < 32 and 0 <= line < 32
        xs[0, i, 0:3] = [col / 15.5 - 1, 1 - line / 15.5, float(row["coarse_height_m"]) / 3500]
        xs[0, i, 6:9] = rgb[:, line, col]
        for j in (0, 1, 6, 7, 8):
            xs[0, i, 12 + j] = xs[0, i, j]
            xs[0, i, 24 + j] = 1

    job_id = "surface-flow-cpu-" + uuid.uuid4().hex
    started_utc = datetime.now(timezone.utc).isoformat()
    start = time.monotonic()
    print("job", job_id, "started", started_utc, flush=True)
    inputs_hash = hashlib.sha256(xs.tobytes() + rgb.tobytes()).hexdigest()
    with torch.inference_mode():
        features = extract(32, [{"sha256": inputs_hash}], torch.from_numpy(xs), torch.from_numpy(rgb[None]))
        residual = (features["h"] @ features["base_w"] + features["base_b"]) * 50
        if not torch.isfinite(residual).all():
            raise ValueError("Nonfinite native heights")
        if args.trained_row:
            row_weights = torch.load(args.trained_row, map_location="cpu", weights_only=True)
            calibrated = (features["h"] @ row_weights["row"] + row_weights["bias"]) * row_weights["scale_m"]
            if not torch.isfinite(calibrated).all():
                raise ValueError("Nonfinite calibrated heights")

    output = run / "points.csv"
    fields = list(rows[0]) + ["fresh_native_height_m"]
    if args.trained_row:
        fields.append("fresh_calibrated_height_m")
    for i, row in enumerate(rows):
        coarse = float(row["coarse_height_m"])
        row["fresh_native_height_m"] = coarse + residual[0, i].item()
        if args.trained_row:
            row["fresh_calibrated_height_m"] = coarse + calibrated[0, i].item()
    with output.open("x") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    scene = next(scene for scene in json.loads((train / "observations-summary.json").read_text())
                 if scene["scene"] == evidence["scene"])
    mesh_meta = {"scene": scene["scene"], "bbox": scene["bbox"], "s2_acquisition_utc": scene["utc"]}
    texture_bytes = texture.read_bytes()
    models = [write_glb(run / "native.glb", rows, "fresh_native_height_m", texture_bytes, mesh_meta)]
    if args.trained_row:
        models.append(write_glb(run / "calibrated.glb", rows, "fresh_calibrated_height_m", texture_bytes, mesh_meta))

    deltas = [r["fresh_native_height_m"] - float(r["native_before_height_m"]) for r in rows]
    error = [r["fresh_native_height_m"] - float(r["dsm_height_m"]) for r in rows]
    receipt = {"job_id": job_id, "backend": "PyTorch CPU", "torch": torch.__version__,
               "scope": "Native Z residual evaluated for a DSM-conditioned Andes patch",
               "inputs": {path.name: digest for path, digest in required}, "meshes": models,
               "features_and_rgb_sha256": inputs_hash, "result_sha256": sha(output),
               "native_modules_verified_and_run": features["verified"], "parameters": features["total"],
               "threads": 1, "started_at_utc": started_utc,
               "completed_at_utc": datetime.now(timezone.utc).isoformat(), "elapsed_s": time.monotonic() - start,
               "peak_process_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
               "native_rmse_vs_dsm_m": math.sqrt(sum(x * x for x in error) / len(error)),
               "max_delta_vs_archived_native_m": max(map(abs, deltas))}
    (run / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")

if __name__ == "__main__":
    main()
