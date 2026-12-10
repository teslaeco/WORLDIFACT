# Andes terrain reproduction

The three GLBs use the same sixteen held-out Andes locations and Sentinel-2 colour image. They differ in height. One uses the archived native R10 output, one uses the archived calibrated output and one uses the reference digital surface model. The double-sided material embeds the Sentinel-2 image and maps each sample to its geographic pixel. [Download the GLBs and comparison](../../public/experiments/lighthouse/terrain)

The model family archive identifies WORLDIFACT Surface Flow. The terrain study records 32,067,596,876 loaded parameters, an R9 parent materialization, the R10 final-layer update, and a calibration of 6,145 output-row parameters. The exact index, update and row checksums are in the evidence file. The Hub metadata revision is `5113391bd653599a22a60283e4769f7d49a9bb11`. The native numerical values in this export come from the versioned point CSV. Its original job ID is unknown. [Training method](../../earth2025/training/README.md) · [Evaluation coordinates and heights](../../earth2025/training/run32/point-predictions.csv) · [Artifact manifest](../../public/experiments/lighthouse/terrain/evidence.json)

| Height estimate | Andes MAE, 16 samples | Andes RMSE | Both held-out sites MAE, 32 samples | Both sites RMSE |
| --- | ---: | ---: | ---: | ---: |
| Native 32B | 36.85 m | 43.49 m | 26.14 m | 34.65 m |
| Calibrated 32B | 45.39 m | 51.38 m | 35.51 m | 42.43 m |
| Published bilinear interpolation baseline | — | — | 11.83 m | 15.89 m |

The target measures reconstruction of deliberately coarsened Copernicus DSM heights. Native and calibrated heights share the same horizontal coordinates and imagery. Calibration increased held-out RMSE. The strongest of these three estimates on the held-out points was the bilinear interpolation baseline. [Baseline scores](../../earth2025/training/bilinear-baseline.json)

## Rebuild and inspect

Run from the repository root with Python, NumPy, Pillow and Blender. The export can reuse the checked-in texture offline. GDAL with HTTPS range support is needed for `--refresh-image`. Blender should include Pillow and the glTF importer.

```sh
python scripts/experiments/andes_terrain.py
python -m unittest discover -s earth2025/tests -v
blender -b -t 3 --python-exit-code 1 -P scripts/experiments/inspect_andes.py
```

To reconstruct the RGB crop from its source, run `python scripts/experiments/andes_terrain.py --refresh-image`. It reads the 18 November 2025 Sentinel-2B L2A acquisition and resamples its true-colour composite to the original 32 × 32 WGS84 bounds. The evidence file records the source URL, bounding box, attribution and SHA-256. [Scene metadata](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2B_19JDG_20251118_0_L2A)

Blender 4.3.2 imported all three meshes. Each has 16 vertices, 18 upward-facing triangles, 54 valid UV loops, one PBR material and a packed 32 × 32 RGB texture connected to the base colour. The native exporter omits the optional NORMAL accessor. Blender computed unit face normals during import. The three Cycles CPU renders share a camera, lights and exposure. [Import measurements](../../public/experiments/lighthouse/terrain/blender-check.json) · [Rendered comparison](../../public/experiments/lighthouse/terrain/comparison.png)

## Fresh CPU inference on a separately provisioned archive

The family code consumes point channels and an optional RGB reference. The terrain study provides coarse heights and positions as well as RGB. This code path has no text encoder, video encoder, topology decoder or UV baker. The command below exercises one supported height prediction. It checks the original implementation, parent index and R10 update against their SHA-256 digests, streams the 47 blocks, and writes a local job ID, point output, timing, peak RSS and verified module list. The run directory also contains the satellite-textured `native.glb`, plus `calibrated.glb` when a calibrated row is supplied. The receipt includes each export’s digest. Its working directory must be new.

```sh
nice -n 19 python scripts/experiments/run_andes_inference.py \
  --archive /path/to/heritage-reports --output /path/to/new-run
```

Use the CPU PyTorch environment for the archived implementation. Add `--trained-row /path/to/elevation-row.pt` to also evaluate the original calibrated row. No weight download, job provisioning, training or provider call is part of this script.

On 10 December 2026 the read-only inventory found all 52 parent shards at the sizes in the index, totalling 65,645,531,040 bytes. The parent index, R7 implementation and R10 overlay matched their reference SHA-256 digests. The gallery meshes use archived point predictions.

The running archive host has two OCPUs and 12 GB of RAM on a regular OCI A1.Flex instance. A local CPU task within the same allocation and uptime adds no OCPU-hour charge. The tenancy's overall bill depends on its combined usage. [OCI compute billing](https://docs.oracle.com/en-us/iaas/Content/Compute/References/burstable-instances.htm) · [OCI free resource allowances](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)

Repeated observations, including a follow-up at 00:55 UTC, found 0% idle CPU. Available RAM was approximately 5.9–6.1 GiB during those readings. Each transformer block has 679,569,408 parameters and requires 2,718,277,632 bytes in FP32. The input projection, time MLP and RGB reference encoder together retain another 209,004,800 bytes of FP32 parameters during the block loop. Mapped source weights, intermediate tensors and the Python runtime add to peak memory. The current service's delegated cgroup exposes CPU and memory controllers but lacks a hard I/O bandwidth controller. No fresh native inference was started on this busy host.

## Historical R10 single-image chair result

The R10 archive contains `full-chair/model.json`. Its SHA-256 digest is `84a1eb150af62bd5997fc62a19b2f1ec1879fe71ed1bc5c06317369bd932ded9`. This digest identifies the historical trace. A scheduler job ID was unavailable. The trace lists a single-image chair reconstruction with 51 executed modules, comprising the input projection, time MLP, reference encoder, all 47 native blocks and final modulation. It records 32,054,833,152 executed geometry parameters, 428 independent optimizer steps, the R9 weights index `1c40179b16cdaa072b445a922d888a11c50139bffeb3ab63113ada156746e690` and the R10 update `6698969ecaf3d61e6adaa42992de4f3c59a522ce3a759acf6bf41b57d79a5734`.

On 10 December 2026 the public GLB downloaded anonymously with HTTP 200. Its 14,975,820 bytes matched both the archived GLB and the trace's export digest. Blender 4.3.2 opened one mesh with 281,722 vertices, 456,590 triangles, one material and two 1152 × 768 images. A three-quarter render shows a seat and a patterned back, with irregular sides and disconnected-looking lower supports. The archived quality report gives a mean silhouette intersection-over-union of 45.76% across six unseen synthetic views and a worst view of 32.19%. These measurements describe the historical chair run with its original cameras. [Download the historical chair GLB](https://worldifact.com/library/pilot-8b-r7/r10-single-meble/core.glb) · [Archived quality measurements](https://worldifact.com/library/pilot-8b-r7/r10-single-meble/core.json)

To inspect this result, download the GLB and run `sha256sum core.glb`. The expected SHA-256 is `69ec3e87bb005bb38967bb7d4e9034124ea007ce45ca63949b658ce0a140c8df`. Import it in Blender with **File → Import → glTF 2.0**. The linked report is 2,648 bytes with SHA-256 `026f8a250669be0c040caf51d367cb4b596414c87a036561d5dcd09aed56c361`. The current lighthouse jobs and Shop integration require their own execution evidence.
