# Data and credits

Terraforming Planet by WORLDIFACT includes derived terrain and screening grids, coastal climatologies, selected waterway lines, regional exclusion records and nine archived elevation checks. The matching [public Water Lab map](https://worldifact.com/apps/planet/water/) displays the maps. The package requires no downloads for route computation.

## Terrain and climate

- [Copernicus DEM GLO-30](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM). African grids are aggregated. The Nile, Niger and seven Arabian wadi valley lines include separate surface samples. Produced using Copernicus WorldDEM-30 © DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018 provided under COPERNICUS by the European Union and ESA. All rights reserved.
- [NOAA NCEI ETOPO 2022](https://doi.org/10.25921/fd45-gt74) supplies regional relief outside Africa at one arcminute. Surface heights can include vegetation and buildings. Grid elevations are rounded to metres.
- [CRU TS 4.09](https://crudata.uea.ac.uk/cru/data/hrg/cru_ts_4.09/) by the Climatic Research Unit, University of East Anglia, and Met Office. Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). The mask uses 1991–2020 precipitation and potential evapotranspiration.
- Köppen–Geiger climate classification adapted from [Beck et al. (2023)](https://doi.org/10.1038/s41597-023-02549-6) via Stanford Natural Capital Alliance under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The 1991–2020 grid was resampled to retain only BWh and BWk cells that also meet the aridity criterion.
- [NASA Blue Marble Next Generation](https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/), Reto Stöckli, NASA Earth Observatory. January and July 2004 MODIS composites inform a coarse green-cover proxy. The route weights cannot identify farms or protected land.
- [NASA POWER](https://power.larc.nasa.gov/) MERRA-2 climatology for 2001–2020. The report links the exact public query for each January and July comparison. Air temperature is at 2 m and precipitation is a monthly mean daily water equivalent.

## Waterways

Made with [Natural Earth](https://www.naturalearthdata.com/downloads/10m-physical-vectors/10m-rivers-lake-centerlines/), 1:10 million public domain river centre lines and coastline. These are generalised features and may include intermittent streams. The [regional line index](../scripts/data/river-lines.json) contains the 90 Natural Earth lines intersecting the bounding boxes used for the preset screens. The model uses these lines and the Arabian wadi overlays below to keep lake centres off mapped waterways.

Arabian wadi lines and their derived intake markers © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), made available under the [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The selected geometry, source links, way references and provenance are bundled in [wadi-attribution.json](wadi-attribution.json). River lines are selected, labelled and rasterised to mark candidate cells. The hypothetical branch is solved separately. Keep attribution when sharing data.

- Saudi Arabia via [Humanitarian OpenStreetMap Team](https://data.humdata.org/dataset/hotosm_sau_waterways).
- Yemen via [Geofabrik](https://download.geofabrik.de/asia/yemen.html).
- Oman via WaterwayMap for [Wadi al Jizzi](https://waterwaymap.org/river/Wadi%20al%20Jizzi%20003054484766/) and [Wadi Ayninah](https://waterwaymap.org/river/Wadi%20Ayninah%20003918662511/).

The six regional checks include source links with their results. Where referenced, waterway data © OpenStreetMap contributors under ODbL 1.0.

## Offline format

Each regional JSON stores base64-encoded zlib streams. The terrain stream holds row-differenced little-endian 16-bit heights and a packed green-cover bit. The mask has one byte per cell. Zero excludes a cell. The lower four bits encode the local height band. Bit 4 marks the river. The top three bits encode the direction of a marine edge. The script verifies SHA-256 checksums of the inflated layers against the bundled catalogue. Three northern routes share a regional grid. These checks detect damaged data, without independently validating the measurements.


## Online atlas

The separate [ocean atlas](https://worldifact.com/apps/planet/water/#texas) carries its own route information. The plugin links to these interactive views and performs no network lookup. No atlas path is substituted for a rejected simulation.
