# WORLDIFACT 1.4.0

Adds seven hypothetical canal links in the Sahara and Saudi Arabia. The atlas groups 33 online maps by continent. The 28 offline experiments and six regional checks are unchanged.

# WORLDIFACT 1.3.0

WORLDIFACT now links to Nevada and four other US state maps, plus eight hypothetical transfers in the USA, Saudi Arabia, Palestine and Israel. These are online experiments. The 28 offline simulations and six regional checks are unchanged. The plugin and skill reference the original animated WORLDIFACT icon.

Use `--atlas` for the map links and `hypothetical_transfers` labels. Each new map starts with pumps off. The work required to lift water depends on the modeled terrain. No surplus, water rights or continuous flow are assumed.

# WORLDIFACT 1.2.0

Each lake now has a separate channel. See where it leaves the main route, check its uphill sections and compare the power needed to replace evaporation. Export three side channels with their lake sites. The online ocean atlas adds five regional views.

## Changes for existing users

- The offline calculator still starts with zero diversion and pumps off. The online Colorado example starts at a hypothetical 10 m³/s.
- Try `--basins terrain` to test natural depressions where the grid supports them. Excavated basins remain the default. Each enabled lake now reports `feedBlocked` separately from the main route.
- The budget subtracts active evaporation. A blocked side channel contributes no evaporation and prevents a finite estimate for filling all target lakes. Its target capacity remains visible.
- GeoJSON now contains three `lake_branch` lines and three `lake` points. The previous `hypothetical_excavated_lake` point at the junction is replaced by the actual modelled endpoint. The main route retains the `hypothetical_branch` role.
- `--atlas` lists the online views. These views are independent of the six archived regional constraints and the 28 simulated routes.

[Method and examples](skills/terraforming-planet/references/METHOD.md) · [Data credits](skills/terraforming-planet/references/SOURCES.md)
