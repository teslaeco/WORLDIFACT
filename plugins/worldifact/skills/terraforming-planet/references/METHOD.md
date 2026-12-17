# Terraforming Planet water model

## Commands

This free educational tool runs with Node.js 18 or later in the skill folder. It works without a cloud account or API key. No dependencies need installation. All calculations run locally. Internet access is only needed to open linked public maps and sources.

```sh
node scripts/river.cjs --list
node scripts/river.cjs --help
node scripts/river.cjs --atlas
node scripts/river.cjs pisco --flow 10
node scripts/river.cjs pisco --flow 10 --pump on
node scripts/river.cjs nile --flow 10 --basins terrain
node scripts/river.cjs colorado --flow 10 --depths 4,4,4
node scripts/river.cjs colorado --flow 10 --depths 8,4,4 --out higher-lake.geojson
node scripts/river.cjs nile --flow 10
node scripts/river.cjs nile --flow 10 --pump on
node scripts/river.cjs nile --flow 10 --via 31.48125,26.71875 --depths 4,3,2 --days 120 --out nile-via.geojson
node scripts/river.cjs niger --flow 5 --pump off
node scripts/river.cjs bana --flow 2 --days 20 --depths 2,3,4 --out bana.geojson
node scripts/river.cjs colorado --strategy protect --flow 3 --reserve 80
node scripts/river.cjs china
```

For a simulation or archived check, use a preset ID from `--list`. The `--atlas` flag lists 18 river maps and eight hypothetical transfers. Atlas-only IDs such as `uzbekistan` return links without a simulation. Values in the examples are trial inputs. The map opens a preset with its own initial controls. Match the settings before comparing results.

| Option | Default | Meaning |
| --- | --- | --- |
| `--strategy` | valley | valley favours low relief, short lowers the terrain penalty, protect increases the penalty on green cells |
| `--via` | none | One interior point in decimal longitude,latitude, snapped to its containing cell |
| `--flow` | 0 | Trial intake of 0–100 m³/s during operating days |
| `--days` | 365 | Whole operating days per year, 1–365 |
| `--pump` | off | Test gravity first. Use on to allow separate lifts at uphill steps |
| `--basins` | excavated | Use `terrain` to look for depressions, with excavated sites where no suitable depression is found |
| `--depths` | 4 m for excavations, 1 m for depressions | Three depths ordered by channel junction, each 0–10 m. Terrain depressions can impose a lower maximum. Zero disables a site |
| `--loss` | 15 | Conveyance loss of 0–80% of intake |
| `--evap` | 1800 | Net annual evaporation at target lake area, 0–4000 mm |
| `--reserve` | 50 | Share of deliverable water directed to the coast, 0–100% |
| `--crop` | 650 | Annual crop water deficit of 100–1800 mm |
| `--out` | none | New filename such as river-1.geojson in the working directory. Use letters, digits, underscores or hyphens, beginning with a letter or digit |

## What the route tests

The mask excludes cells without both a 1991–2020 aridity ratio below 0.20 and a desert Köppen class (BWh or BWk). Land must be at most 500 m in elevation with at most 200 m local relief and 45 m above the local minimum. The intake intersects a mapped river or wadi. The last land cell is 0–5 m high and touches a marine neighbour.

The solver first finds the lowest connecting pass in the selected grid. Each edge must be below 1% grade and diagonal moves cannot cut excluded corners. The weighted search then favours low ground with different penalties for climbs, relief, distance and green cover. The strategies may coincide. A waypoint splits the search into two parts. Loops are rejected. The last segment goes to the midpoint of the shared marine edge. Its distance is included in total length and excluded from the land elevation profile.

Grid spacing ranges from about 1.4 to 3.7 km north to south. A narrow ridge can be missed. The additional surface checks for the Nile, Niger and seven Arabian wadis apply only to exact stored valley lines. The GeoJSON member native_GLO30_profile records the land vertex heights and segment minimum and maximum values, excluding the short final step to the marine edge. The 30 m samples do not determine the route or pump estimate. All coordinates in the output use WGS84 longitude then latitude. The main line describes a hypothetical diversion. Each lake marker represents the endpoint of a separate side channel.

## Lake locations and GeoJSON

The search starts near 22%, 50% and 78% of the main route by cell count. It weighs distance, cumulative ascent, separation from waterways, green cover and spacing between lakes. A second search can widen the range of junctions. Side channels use permitted cells with grades below 1%. A site cannot occupy a mapped waterway, marine edge, main route or previously used channel. The screening grid cannot resolve all local waterways.

In terrain mode the solver favours natural depressions with at least two metres of modelled relief. It tests a connected footprint of at least two cells, reducing the depth to avoid overlaps. The area comes from the included cells and storage is the sum of water height times horizontal cell area. The reported `depth_m` is capped at `max_depth_m`. Existing water and usable storage are unknown. An excavated basin is used if no suitable depression is found.

In GeoJSON, select features by `properties.role`. The `hypothetical_branch` runs from the intake to the estimated coast. A `lake_branch` starts at `split_km` along the main line and ends at a `lake` point with the same `lake_number`. Its `height_grid_m` array is aligned to the line vertices. Each pair includes enabled state, total ascent, length, blocking flags, active evaporation and estimated replacement power. Disabled sites remain in the file. The optional `via_cell` marks a snapped waypoint. The full report is in `scenario`.

## Gravity and lake levels

The default screen checks for uphill steps on the regional grid. A route with no such steps returns `gravity_candidate_on_grid` set to true. Real conveyance depends on water surface elevations, available head, channel geometry, friction and local obstacles. The grid alone cannot establish whether a gravity-fed scheme would work. The separate-lift assumption may overstate pumping where hydraulic head can be retained or understate it where friction dominates.

Set three target water levels relative to the excavated floors using `--depths`. A higher level increases storage and surface exposure to evaporation. The calculation does not raise upstream terrain, simulate backwater, or feed hydraulic head into the route. An environmental assessment would also need downstream flow requirements, field measurements and water rights. These scenarios do not predict a change in regional climate or vegetation.

## How to read the water budget

- A circular excavated basin has a 250 m floor radius and side slope of three horizontal to one vertical. At depth d the surface radius R is 250 + 3d. Target volume is πd(250² + 250R + R²)/3 in cubic metres. The excavated footprints and depths are illustrative.
- Annual gross intake in million m³ is flow × operating days × 0.0864. Subtract conveyance loss and active surface area in km² × net evaporation in mm/year ÷ 1000. The field `target_evaporation_Mm3_year` covers all enabled lakes. Subtract `excluded_evaporation_Mm3_year` to obtain `active_evaporation_Mm3_year`. Use this last value in the balance.
- With pumps off, an ascent on the main route blocks all coastal delivery. An ascent on an enabled side channel sets that lake’s `feedBlocked` to true. That lake’s evaporation is excluded while the main route remains independently evaluated. `storage_on_unblocked_feeds_Mm3` sums locally unblocked targets only. It gives no assurance of supply from the main route. If any requested lake is blocked or the margin is nonpositive, the time to fill all targets is null. A zero total target needs no fill time. The earliest fill time allocates all positive net inflow to storage and ignores seasonal timing.
- A fixed share of delivery is allocated to the coast. The implied crop area uses the remainder at 80% application efficiency and the chosen deficit. The result is a water-limited upper bound before soil, salinity, drainage, land use, rights or habitat screening. The model neither tracks the return of drainage to the sea nor estimates salt removal.
- Pump power in MW is 9.81 × flow × sum of uphill steps ÷ 750. It describes the power required at the entered flow under 75% efficiency, even when pumps are switched off. It omits friction, pipe losses, recovery, storage scheduling, detailed hydraulics and underground works. The field `required_pump_MW_at_input_flow` gives the hypothetical requirement. The field `enabled_pump_MW_at_input_flow` is zero when pumps are off. Both values describe the main route.
- For each enabled uphill lake feed, the trial replacement rate is the annual evaporation volume in million m³ divided by (0.0864 × operating days). With pumps on and positive intake, the same power formula at this rate gives the power to replace evaporation. The sum in kW appears as `branch_makeup_kW`. The reported `total_enabled_pump_MW` includes the enabled main lift plus this amount divided by 1000. It excludes side-channel pumping for initial filling. Replacement demand can exceed the assumed supply. Check the net balance before drawing conclusions.
- January and July averages describe the fixed coastal reference point, independently of the trial flow. They never substitute for river measurements.

## Reproducible checks

At an assumed 10 m³/s and 365 operating days, the [Colorado example](https://worldifact.com/apps/planet/water/#colorado) follows 129.66 km to the Gulf of California. The regional grid descends from 47 to 2 m with zero cumulative lift. Changing the first lake from 4 to 8 m while leaving the others at 4 m increases total storage from 2.471 to 3.374 million m³. Annual coastal allocation after filling falls from 133.446 to 133.428 million m³ as evaporation increases.

The [Nile example](https://worldifact.com/apps/planet/water/#nile) at `--flow 10` has 788 land cells, approximately 1,236.35 km to shore and 198 m of cumulative ascent. With pumps off, delivery is zero. Adding `--pump on` gives 25.8984 MW for the main lift plus 60.375 kW for replacement on the side channels. Total estimated power is 25.959 MW with 133.446 million m³/year assigned to the coast under the trial assumptions.

At the same flow the [Pisco example](https://worldifact.com/apps/planet/water/#pisco) has a descending main route and side-channel ascents of 2, 34 and 20 m. With pumping off, all three lake feeds are blocked and active evaporation is zero. The model allocates 134.028 million m³/year to the coast. With pumps on, replacement needs about 9.016 kW and coastal allocation falls to 133.446 million m³/year.

The [China check](https://worldifact.com/apps/planet/water/#china) returns `screened_out` and no GeoJSON. The linked ocean atlas is a separate exploration of regional routes. It cannot change the archived result.
