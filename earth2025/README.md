# TerraObserver · Earth in 2025

This directory contains the source used to reconstruct terrain, estimate environmental motion and evaluate terrain-detail calibration in the WORLDIFACT TerraObserver atlas. The hydrology index and field data packages live in the [TerraObserver 2025 atlas](https://worldifact.com/terra/2025/). Dates are UTC. Each layer retains its original sampling interval, coverage and missing values.

| Component | Inputs and reproducibility entry point |
|---|---|
| Terrain | `terrain/scripts/fetch.py` retrieves GLO-30, GEBCO, NOAA imagery and the two exact Sentinel STAC items. Run `regional.py`, `snow.py`, `meshes.py` and `bathy.py` for the Aletsch and ocean products. `terrain/out/snow.openeo.json` records the classification process. The digital surface model has its own acquisition history. |
| Atmosphere | `atmos/fetch_year.py` retrieves three hourly ERA5 cloud-cover layers for 2025. For the regional cloud volume run `fetch_imagery.py`, `stereo.py`, `fetch_era_event.py` and `build_region.py`. The pair of original NOAA GOES-16/18 images constrains the visible cloud tops. ERA5 supplies a modeled vertical condensate profile within that scene. |
| Ocean | `ocean/build_ocean.py --archive my --spacing 8.5 --out data` samples the 2025 Copernicus GLOBCURRENT reprocessed surface velocity components in m/s. Use `ocean/extract_native.py --utc 2025-07-01T12:00Z --point 30.1 -49.9` for a native 0.25-degree grid cell. |
| Rivers | `river/build_network.py MODEL.parquet METADATA.parquet`, `build_hourly.py` and `validate_rivers.py` reproduce outlet directions and the selected 2025 hourly discharge series. The two tables are listed below. The field kit contains all 6,838,900 outlets and full time series for 38 regions. `query_river.py LAT LON --utc TIMESTAMP --online` can retrieve a selected hour from the native service beyond those 38 series. |
| Observations | `originals/build.py` archives NASA GIBS daily corrected-reflectance observations. `river/optics/fetch_observations.py` downloads two original Sentinel-2 MSI granules cropped to the same 10 m grid. `measure_crests.py` resolves apparent crest propagation using intra-granule time lags. |
| Terrain calibration | `training/observations.py` acquires the Sentinel/DSM input patches and the frozen geographic splits. With the owner's archived parent weights and architecture, `train_detail.py` fits the native elevation-output row for each variant. See [the experiment instructions](training/README.md). |

## Field example and quality checks

The local river query selects by distance to the modeled outlet, optionally with a lower bound on drainage area. Around Grudziądz the field-kit query below returns GEOGLOWS reach 240223234 and 201.55 m³/s for the final UTC hour of 2025. Natural flow reversals and curves within a reach require local observations.

```sh
python earth2025/river/query_river.py 53.49 18.74 --min-area-km2 150000 --utc 2025-12-31T23:00:00Z
python -m unittest discover -s earth2025/tests -v
```

All 247 network tiles, all unique river identifiers and 332,880 hourly values passed the packaging checks. At the Grudziądz gauge the mean GEOGLOWS bias was −299.92 m³/s against 304 independent IMGW station-days in January–October 2025. Monthly coverage, station representativeness and the day-aggregation window matter to interpretation. The river discharge product has no native velocity measurement.

At Nazaré on 29 March 2025 the independent Sentinel-2B and Sentinel-2A overpasses gave median apparent wave-crest speeds of 11.39 and 11.84 m/s in qualified 960 m windows. The third optical band and static land patches provide internal checks. This is wave phase celerity; a local current measurement requires separate instrumentation. [Band timing and methodological basis, pp. 24–26](https://documentation.marine.copernicus.eu/QUID/CMEMS-GLO-QUID-SDB-016-001.pdf)

## Runtime

The standard-library river reader and offline tests require Python 3.11+. The environmental processing programs use NumPy, SciPy, Pillow, pyproj, rasterio/GDAL, duckdb, requests, omfiles, h5py, openEO with its local backend, GDAL Python bindings and matplotlib as appropriate. The ocean native reader requires system libblosc; terrain regridding needs the GDAL command-line tools. DCC exporters additionally require their named authoring environments. In an Unreal project with the Python editor plugin enabled, place the verified scene source package in SourceData, execute unreal/build_atlas.py, then run unreal/reopen_atlas.py to check persisted scene actors and triangle counts. `originals` and `atmos` produce their own output folders. Run source preparation before processing derived rasters. The release packages provide the full data inputs where distributed, field maps and independent checks. Run the dedicated acquisition programs on an Internet-connected analysis workstation first.

## Sources and attribution

- GEOGLOWS Hydrological Model v2. Contains information from the GEOGLOWS ECMWF Streamflow Service which is made available under the Creative Commons CC BY 4.0 License. WORLDIFACT joined the topology and outlet tables, tiled the outlets, quantized the geographical coordinates to 0.00001 degrees and selected hourly time series. [Model table](https://geoglows-v2.s3.us-west-2.amazonaws.com/tables/v2-model-table.parquet) · [Outlet coordinates](https://geoglows-v2.s3.us-west-2.amazonaws.com/tables/package-metadata-table.parquet) · [Data license](https://geoglows.ecmwf.int/license)
- Źródłem pochodzenia danych jest Instytut Meteorologii i Gospodarki Wodnej – Państwowy Instytut Badawczy. The independent Polish gauge check paired daily records by calendar day and reports metric discharge in m³/s. [IMGW-PIB source archive](https://danepubliczne.imgw.pl/data/dane_pomiarowo_obserwacyjne/dane_hydrologiczne/dobowe/2025/codz_2025.zip)
- Contains modified Copernicus Sentinel data (2025); Earth Search L2A and Planetary Computer Sentinel-1 RTC. Contains modified European Union Copernicus Marine Service Information (2025). Produced using Copernicus WorldDEM-30 © DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018 provided under COPERNICUS by the European Union and ESA; all rights reserved. [Copernicus DEM](https://doi.org/10.5270/ESA-c5d3d65) · [GLOBCURRENT](https://doi.org/10.48670/mds-00327) · [GEBCO 2025](https://doi.org/10.5285/37c52e96-24ea-67ce-e063-7086abc05f29)
- Cloud-top reconstruction uses original NOAA GOES-East/West ABI files. ERA5 comes from the public ARCO and Open-Meteo distributions. Global true-colour mosaics are from NASA GIBS. Derived layers carry their source intervals and coverage. [GOES](https://registry.opendata.aws/noaa-goes/) · [ERA5](https://doi.org/10.24381/cds.adbb2d47) · [NASA GIBS](https://www.earthdata.nasa.gov/eosdis/science-system-description/eosdis-components/gibs)
