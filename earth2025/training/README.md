# WORLDIFACT Earth terrain-detail calibration

The experiment uses archived WORLDIFACT Surface Flow models. Each split uses a distinct set of locations and acquisition dates. Sentinel-2 L2A true colour provides the optical input, with the scene classification layer filtering water, shadows and clouds. Copernicus GLO-30 supplies a static digital surface model in metres relative to EGM2008. Optically classified snow is permitted. The imagery dates to 2025. The DSM has its own acquisition history.

## What the network learns

For each roughly one-kilometre-wide scene, the experiment samples sixteen points on a registered 32 × 32 grid. Each point receives local position, original satellite colour, coarse elevation, and a scene-level RGB reference. Its target is the elevation residual relative to the mean of an 8 × 8 pixel block. Coarsening the source DSM simulates terrain detail lost at approximately 256 m sampling. Independent field measurements would be needed to estimate absolute accuracy in the landscape.

We compute the features by evaluating every native transformer block. The optimizer adapts the Z row and bias of the model's own output projection over 120 full-batch AdamW steps. Every other weight stays frozen. The report compares a coarse-DSM baseline, the inherited Z row interpreted at 50 m per output unit, and the calibrated Z row. It reports MAE and RMSE in metres, acquisition dates, splits, exact parameter counts and SHA-256 checksums. The fixed schedule uses no test labels.

The 32B evaluation uses the actual R10 model with its optimizer-updated final MLP on top of the R9 parent materialization. The 16B model is a **new initialization** of the documented 4096-wide, 53-block architecture. We crop 32B matrices by matching Q, K, V and modulation groups, map 47 parent layers to 53 native layers and store every result in an independent shard. Selected channels and repeated parent layers retain their original numeric values until updated. This procedure establishes no prior 16B training history. The two runs test an exposure to terrain data with limited held-out areas.

## Reproduction on the project training host

The archive paths in `init16.py` describe the original native weight files. Set `WORLDIFACT_ARCHIVE` to the restored model archive. Set `EARTH_TRAIN_ROOT` to a separate writable directory to place the downloaded observations and all generated results there. Its default is the directory containing these scripts. The verifier reads the 32B index from the configured model archive. For an offline evidence bundle with no configured archive it reads the bundled index in `reports/` under the results directory. With the Python source and archived checkpoints in place, run:

```sh
python observations.py
python init16.py
python train_detail.py 32
python train_detail.py 16
python predictions.py 32
python predictions.py 16
```

Acquisition requires NumPy, rasterio with GDAL HTTPS COG support, and access to Element 84 Earth Search and the public Copernicus buckets. Training requires NumPy, PyTorch 2.6 and the supplied project's archived `surface_flow.py` (SHA-256 `72e4f83a908c1e8001b428403233126e68231fd50cb621b827d59b8f282a16a0`). It streams model modules through RAM on CPU. A delta checkpoint contains one FP32 row and bias and pins its parent inputs. The full heritage checkpoints are needed to apply it to new scenes. The separate atlas experiment package contains the observed patches. A fresh checkout can run observations.py to acquire them. Point CSV files have longitude/latitude in degrees and orthometric heights in metres.

## Sources

- [Copernicus GLO-30 digital surface model and data terms](https://registry.opendata.aws/copernicus-dem/).
- [Sentinel-2 Level-2A Cloud-Optimized GeoTIFF and attribution](https://registry.opendata.aws/sentinel-2-l2a-cogs/).
- [Element 84 Earth Search, Sentinel-2 L2A catalog](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a).
- [WORLDIFACT model family and original project reports](https://huggingface.co/8Planetterraforming/worldifact-3d-8b-16b-32b).

Optical inputs contain modified Copernicus Sentinel data 2025. Copernicus DEM was provided under the Copernicus Programme by the European Union and ESA. The scene manifest records source product IDs, COG addresses, collection times, bounding boxes and data digests.

Each derived elevation sample and mesh carries this source notice. Produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved. [DEM DOI](https://doi.org/10.5270/ESA-c5d3d65).

`interpolation_metrics.py` independently computes a second geometric baseline by bilinearly interpolating between the centres of neighbouring coarse DSM blocks and holding boundary values constant. Re-run `python interpolation_metrics.py` to reproduce `bilinear-baseline.json`. To cross-check all neural and block-mean scores directly against the downloaded held-out observations and geolocated point predictions, run `python verify.py`. To reproduce the satellite-textured 16-point meshes of the held-out Andes patch, run `python terrain_outputs.py`.

## Recheck the public point data without the model archive

The test package includes both sets of geolocated predictions and the numerical calibration manifest. Run the standard-library tests from the repository root with `python -m unittest discover -s earth2025/tests -v`. This independently recomputes the held-out MAE and RMSE for the original and adapted rows. To reproduce the separate six-feature control on December sites, run `independent_inputs.py` and then `residual_control.py fit` and `residual_control.py test`.

In the native benchmark the 16B held-out RMSE changed from 36.73 to 43.27 m and the 32B from 34.65 to 42.43 m. The fixed bilinear benchmark reached 15.89 m. Both native adaptations increased held-out error. Across three independent December patches the separate six-feature regression scored 11.88 m versus 12.43 m for bilinear interpolation across the same 48 points. These scores quantify recovery of deliberately coarsened elevations from the same DSM and do not establish field accuracy.
