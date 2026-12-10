"""Re-export the historical Andes predictions with their observed Sentinel-2 texture."""
import argparse
import csv
import hashlib
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
TRAIN = ROOT / "earth2025/training"
sys.path.insert(0, str(TRAIN))
from terrain_outputs import write_glb

OUTPUT = ROOT / "public/experiments/lighthouse/terrain"
SCENE = "S2B_19JDG_20251118_0_L2A"
STAC_URL = "https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/" + SCENE
TCI_URL = "https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/19/J/DG/2025/11/" + SCENE + "/TCI.tif"
FIELD_NAMES = {
    "andes-native-32b.glb": "native_before_height_m",
    "andes-adapted-32b.glb": "adapted_height_m",
    "andes-dsm.glb": "dsm_height_m",
}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def acquire_texture(bounds, output):
    with tempfile.TemporaryDirectory() as temp:
        tiff = Path(temp) / "scene.tif"
        subprocess.run(["gdalwarp", "--config", "GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR",
                        "-q", "-of", "GTiff", "-t_srs", "EPSG:4326", "-te", *map(str, bounds),
                        "-ts", "32", "32", "-r", "bilinear", "-ovr", "NONE",
                        "/vsicurl/" + TCI_URL, str(tiff)], check=True)
        with Image.open(tiff) as image:
            image.convert("RGB").save(output, format="PNG")

def score(rows, name):
    errors = [float(row[name]) - float(row["dsm_height_m"]) for row in rows]
    return {"count": len(errors), "mae_m": sum(map(abs, errors)) / len(errors),
            "rmse_m": math.sqrt(sum(x * x for x in errors) / len(errors))}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh-image", action="store_true", help="Fetch the published scene with GDAL")
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    records = json.loads((TRAIN / "observations-summary.json").read_text())
    scene = next(item for item in records if item["site"] == "andes")
    if scene["scene"] != SCENE:
        raise ValueError("Unexpected Andes acquisition")
    texture = OUTPUT / "texture.png"
    if args.refresh_image:
        acquire_texture(scene["bbox"], texture)
    with Image.open(texture) as image:
        if image.mode != "RGB" or image.size != (32, 32):
            raise ValueError("Expected the RGB reference crop at 32 x 32")
        image.verify()

    predictions = TRAIN / "run32/point-predictions.csv"
    with predictions.open() as stream:
        held_out = [row for row in csv.DictReader(stream) if row["split"] == "test"]
    andes = [row for row in held_out if row["site"] == "andes"]
    meta = {"scene": SCENE, "bbox": scene["bbox"], "s2_acquisition_utc": scene["utc"]}
    outputs = [write_glb(OUTPUT / filename, andes, column, texture.read_bytes(), meta)
               for filename, column in FIELD_NAMES.items()]

    calibration = json.loads((TRAIN / "calibration-evidence.json").read_text())["runs"]["32"]
    report = {
        "scope": "New native mesh export of archived predictions. No new transformer inference or training run.",
        "model": "WORLDIFACT Surface Flow 32B, R9 parent materialization with R10 final MLP",
        "model_metadata_hub_revision": "5113391bd653599a22a60283e4769f7d49a9bb11",
        "historical_prediction_job_id": None,
        "loaded_parameters_in_archived_experiment": calibration["total_parameters_in_loaded_modules"],
        "trainable_row_and_bias_elements": calibration["trained_parameter_elements"],
        "parent_index_sha256": calibration["source"]["base_index_sha256"],
        "r10_overlay_sha256": calibration["source"]["r10_overlaid_sha256"],
        "calibrated_output_row_sha256": calibration["checkpoint_sha256"],
        "point_predictions_sha256": sha(predictions),
        "scene": SCENE, "scene_metadata_url": STAC_URL, "rgb_source": TCI_URL, "bounds_lon_lat": scene["bbox"],
        "imagery_credit": "Contains modified Copernicus Sentinel data 2025.",
        "elevation_credit": ("Produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and "
                             "© Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS "
                             "by the European Union and ESA; all rights reserved."),
        "dem_source": "https://doi.org/10.5270/ESA-c5d3d65",
        "texture_sha256": sha(texture), "texture_pixels": [32, 32],
        "height_datum": "Copernicus DSM, metres above EGM2008",
        "mesh_support": {"sampled_vertices": 16, "interpolated_triangles": 18,
                         "normals": "No stored NORMAL accessor; importer computes face normals.",
                         "uv": "TEXCOORD_0 registered to scene bounds",
                         "material": "One rough nonmetallic PBR material with an embedded Sentinel-2 RGB texture"},
        "andes": {name: score(andes, name) for name in ("native_before_height_m", "adapted_height_m")},
        "both_held_out_sites": {name: score(held_out, name) for name in ("native_before_height_m", "adapted_height_m")},
        "published_bilinear_baseline_both_sites": json.loads((TRAIN / "bilinear-baseline.json").read_text())["test"],
        "outputs": outputs,
    }
    (OUTPUT / "evidence.json").write_text(json.dumps(report, indent=2) + "\n")

if __name__ == "__main__":
    main()
