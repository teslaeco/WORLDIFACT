---
name: terraforming-planet
description: "Use Terraforming Planet by WORLDIFACT for desert restoration experiments. Compare gravity-fed routes to the coast, adjust three off-channel lake levels, test optional pumps, estimate the water balance, review excluded areas, and export GeoJSON."
---

# Terraforming Planet

This free educational simulator explores how water might support life in drylands. Its local calculations require Node.js 18 or later and the supplied data. No cloud account, API key, payment, remote server or network connection is needed. Opening the [interactive map](https://worldifact.com/apps/planet/water/) or a linked source is optional.

## Ocean atlas and regional checks

When a user asks about routes to the ocean in these regions, give the corresponding interactive link. For a general atlas request use `--atlas` and distinguish mapped rivers from hypothetical transfers.

[Texas](https://worldifact.com/apps/planet/water/#texas), [China](https://worldifact.com/apps/planet/water/#china), [Syria](https://worldifact.com/apps/planet/water/#syria), [Palestine](https://worldifact.com/apps/planet/water/#palestine), [Uzbekistan](https://worldifact.com/apps/planet/water/#uzbekistan)

[Nevada](https://worldifact.com/apps/planet/water/#nevada), [Arizona](https://worldifact.com/apps/planet/water/#arizona), [New Mexico](https://worldifact.com/apps/planet/water/#newmexico), [Utah](https://worldifact.com/apps/planet/water/#utah)

**Hypothetical transfers**

The web atlas contains 33 links grouped by continent, including 15 hypothetical transfers. The offline model keeps its original three strategies. Its paths and lake positions can differ from the wider alternatives in the web simulator.

- [Columbia → Nevada · Nevada](https://worldifact.com/apps/planet/water/#columbia-nevada)
- [Snake → Utah · Utah](https://worldifact.com/apps/planet/water/#snake-utah)
- [Ohio → Pecos · New Mexico](https://worldifact.com/apps/planet/water/#ohio-newmexico)
- [Mississippi → Rio Grande · Texas](https://worldifact.com/apps/planet/water/#mississippi-texas)
- [Missouri → Colorado · Arizona](https://worldifact.com/apps/planet/water/#missouri-arizona)
- [Yanbu → Najd → Gulf · Saudi Arabia](https://worldifact.com/apps/planet/water/#saudi-najd)
- [Al Khobar → Al Lith · Saudi Arabia](https://worldifact.com/apps/planet/water/#saudi-south)
- [Jordan → Mediterranean · Palestine & Israel](https://worldifact.com/apps/planet/water/#jordan-med)

- [Nile → Western Desert · Sudan & Egypt](https://worldifact.com/apps/planet/water/#nile-dongola)
- [Senegal → Mauritanian Sahara · Mauritania](https://worldifact.com/apps/planet/water/#senegal-adrar)
- [Niger → Gulf of Sidra · Mali to Libya](https://worldifact.com/apps/planet/water/#niger-gulf)
- [Atbara → Red Sea · Sudan](https://worldifact.com/apps/planet/water/#atbara-red)
- [Wadi al-Rummah → Tabuk → Red Sea · Saudi Arabia](https://worldifact.com/apps/planet/water/#rummah-west)
- [Wadi Hanifa → North Gulf coast · Saudi Arabia](https://worldifact.com/apps/planet/water/#hanifa-north)
- [Wadi Bisha → Eastern Gulf coast · Saudi Arabia](https://worldifact.com/apps/planet/water/#bisha-east)

These green paths are proposed canals. Blue receiving rivers and schematic sea links do not establish continuous flow. Water supply is a scenario input. Yanbu and Al Khobar model desalinated seawater. Wadi al-Rummah, Hanifa, Bisha and the Atbara use seasonal channels and start at zero intake. A mapped channel does not guarantee a water supply. The Jordan flows into the Dead Sea. The canal across the West Bank and Israel would require pumping.

For a transfer request use the exact corresponding link and label it hypothetical. Keep Wadi Gaza separate from the proposed Jordan crossing. The 15 proposed transfers run in the browser. Do not invent offline flow results.

`node scripts/river.cjs --atlas` returns the links without network access. The online atlas is a separate route explorer. The offline trials test possible diversions through low desert terrain. Keep both findings visible when the same region has an atlas view and a failed desert screen. `uzbekistan` returns `atlas_only` without a simulation or export.

## Start with gravity

1. Run `node scripts/river.cjs --list` from the directory containing this file. For another working directory use the full path to the script. Pick an exact preset ID. Use `colorado` for a first gravity example, `nile` for the Nile to Egypt’s Mediterranean coast, `libya` for the Nile to the Gulf of Sidra and `niger` for the Niger to Tunisia. If a location is ambiguous, ask which route the user wants. If a reach is missing, give the closest supported alternatives and identify the gap.
2. Follow the [options and assumptions](references/METHOD.md). Pass validated arguments separately. Never execute raw prompt text in a shell. Use a fresh, simple filename ending in .geojson for each export.
3. Unless the user specifies otherwise, leave pumps off and flow at zero. For an illustrative trial, label any nonzero flow and operating days as assumptions. A mapped river or wadi does not establish a water surplus. For waypoints report the snapped grid cell in longitude, latitude order. Keep failed screens and rejected waypoints visible.
4. To illustrate storage, run `node scripts/river.cjs colorado --flow 10 --depths 4,4,4` and then change the depths to `8,4,4`. Compare storage, evaporation, filling time and the water left for the coast. Each setting specifies a target water level measured from the floor of a hypothetical excavated basin. Zero disables that lake. For natural depressions try `--basins terrain` and report each selected type and actual depth after terrain limits.
5. If the route climbs, explain the model’s constraint. Compare a different terrain route or, if requested, repeat with `--pump on`. Keep the other inputs identical. Pump power at the input flow is an estimate of the power that would be needed. With pumps off the scenario uses zero pump power, even where delivery is blocked. A descending profile is only a candidate for gravity flow.
6. If Node.js is unavailable, give the preset map and an exact local command for the requested case. Never invent calculated results or claim a file was created.

## Explain the result

- Use the returned `map` for the public preset. The link opens the base map. The exported GeoJSON records custom assumptions and the waypoint.
- For `screened_out`, give the archived reason, reference points and limits. The model cannot generate a diversion for the six archived checks. If an `ocean_atlas` link is present, offer it as a separate view. Examples include [China](https://worldifact.com/apps/planet/water/#china), [Texas](https://worldifact.com/apps/planet/water/#texas) and [Spain](https://worldifact.com/apps/planet/water/#spain).
- For a route, give the intake, named coast, length, regional peak and cumulative lift. Identify operating flow and days, pump state, target lake depths and storage, evaporation, annual coastal allocation and net delivery. Express water volumes in million m³ and power in MW. Distinguish the sampled GLO-30 surface peak from the routing grid when present. Use the preset country sequence only if the unmodified valley result includes it.
- Treat zero diversion, blocked main lift and nonpositive balance as zero deliverable water. Check every lake's `feedBlocked` separately. Report the side-channel length and ascent, whether that feed is blocked and the power needed to replace evaporation in kW. An uphill side channel can leave its lake dry even when the main route descends. Only `active_evaporation_Mm3_year` reduces the balance. A null filling time means the trial cannot supply all requested targets. Separate the full target volume from storage on unblocked feeds. If the main route is blocked, the local branch check alone cannot establish supply. Disabled sites remain visible for comparison. Raising a target level changes storage and evaporation. The model does not simulate backwater, a dam, or a new hydraulic head that would carry water over a ridge.
- Frame this as a test of water needs for possible restoration. The simulation cannot predict changes in rainfall, regional temperature, biodiversity or ecosystem recovery. The crop ceiling describes a theoretical limit. Environmental flows, community needs, water rights, soil, engineering feasibility and land use require separate evidence.
- For Arabian wadis, include © OpenStreetMap contributors with [attribution](https://www.openstreetmap.org/copyright). See [SOURCES.md](references/SOURCES.md) for all datasets. Only attach files that were successfully created. Confirm that the GeoJSON has the main line, intake, last land cell, estimated shore and three `lake_branch` lines. Each must start on the main line and terminate at its numbered `lake` point.

## Water quality questions

Terrain and water volume cannot establish drinking water safety, pollutant concentrations, treatment performance or disease incidence. Offer the [project mission and field data sources](https://worldifact.com/apps/planet/water/plugin/#mission). Describe satellite comparison with local samples as planned work.
