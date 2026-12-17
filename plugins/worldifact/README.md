# WORLDIFACT 1.4.0

Terraforming Planet is a free educational simulator in WORLDIFACT. We want every community to have an equal chance to understand, use and protect water resources. A channel that helps one community can reduce the water available downstream.

Estimate what happens **if** a hypothetical branch crosses desert lowlands to a sea or ocean. Choose a waypoint and test three lakes beside the channel. The model checks the main route and each lake feed separately for uphill steps. Inspect the result in a GIS or open the [interactive Terraforming Planet map](https://worldifact.com/apps/planet/water/#colorado).

## Explore the ocean atlas

Open a regional view in the browser. The atlas explores routes to the ocean separately from the desert water model.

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

Use `--atlas` to list 18 regional maps and 15 proposed transfers offline. The atlas does not override the six regional constraints. Uzbekistan has an online view only. The offline simulator still contains 28 routes, each with three strategies.

## Use with an assistant

Import the ZIP in a client that supports Agent Plugins 1.0 and local script execution. Availability depends on your client and workspace. The skill needs Node.js 18 or later to calculate routes. File export needs a writable working directory. It has no remote service or credentials.

Try one of these prompts.

- “Compare the Nile branch to the Mediterranean at 10 m³/s with pumps on and off. Export both routes.”
- “Test Wadi Bana for 20 days at an assumed 2 m³/s. Use three small lakes at 2, 3 and 4 metres. How much could reach the Gulf of Aden?”
- “Which test prevented a desert branch from reaching the sea in China?”

## Run on your computer

Extract the ZIP. Open a terminal in the folder containing `plugin.json`. Node.js is the only dependency.

```sh
node skills/terraforming-planet/scripts/river.cjs --list
node skills/terraforming-planet/scripts/river.cjs colorado --flow 10 --depths 4,4,4
node skills/terraforming-planet/scripts/river.cjs colorado --flow 10 --depths 8,4,4 --out higher-lake.geojson
node skills/terraforming-planet/scripts/river.cjs pisco --flow 10
node skills/terraforming-planet/scripts/river.cjs pisco --flow 10 --pump on
node skills/terraforming-planet/scripts/river.cjs nile --flow 10 --basins terrain
node skills/terraforming-planet/scripts/river.cjs china
node skills/terraforming-planet/scripts/river.cjs --atlas
```

The terminal displays a JSON report. The second Colorado example also writes a GeoJSON file. Open the file as a vector layer in QGIS to see the main route, three side channels and their lake sites. Existing files are protected. The China example returns a regional exclusion with no branch.

In the Pisco trial, the main profile descends but each lake requires a lift. With pumps off the three lake feeds are blocked. Their evaporation is excluded. Turning the pumps on adds about 9.02 kW to replace lost water at the target lake levels. The initial fill requires a separate analysis.

The [method](skills/terraforming-planet/references/METHOD.md) explains the units and assumptions. The [data credits](skills/terraforming-planet/references/SOURCES.md) cover the inputs. The [release notes](release_notes.md) describe this version.

## Icon

The listing and composer use the original rotating WORLDIFACT mark in `assets/icon-256_square.png`. Display it at a square aspect ratio. A viewer with APNG support plays the rotation. Static viewers can show the first frame. In documents that support local images, use the bundled file.

![WORLDIFACT mark](assets/icon-256_square.png)

## Privacy and support

The Node script reads only packaged inputs and writes only the requested new output file. It makes no network requests. Your assistant host handles your conversation and files under its own policies. External links open separately. See [help](https://worldifact.com/apps/planet/water/plugin/#support), [privacy](https://worldifact.com/apps/planet/water/plugin/#privacy) and [terms](https://worldifact.com/apps/planet/water/plugin/#terms).

## Planned water quality work

Our next goal is to support communities in Africa and India where families may have to rely on muddy or unsafe water. We also want to help local teams monitor canals in the Netherlands and England. In each region, local partners should choose the questions and sampling sites.

We plan to compare satellite observations of water colour and cloudiness with samples collected on the ground. This could help teams identify places to investigate and track efforts to clean up reservoirs, rivers and coastal waters. Narrow canals can be smaller than a satellite pixel. Clear water can still carry pathogens or dissolved pollutants.

Testing and appropriate treatment are essential for drinking water. This simulator does not purify water, detect disease or certify water as safe to drink.

[Monitoring sources and project mission](https://worldifact.com/apps/planet/water/plugin/#mission)
