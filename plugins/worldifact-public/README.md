# WORLDIFACT plugins

[Open Terraforming Planet](https://worldifact.com/apps/planet/water/) · [Downloads and support](https://worldifact.com/apps/planet/water/plugin/) · [SHA-256 checksums](SHA256SUMS)

Published by Sebastian Laskowski.

| Download | What you can do |
| --- | --- |
| [WORLDIFACT-1.4.0.zip](https://raw.githubusercontent.com/teslaeco/WORLDIFACT/public-plugins-20261217/plugins/worldifact-public/WORLDIFACT-1.4.0.zip) | Test 28 desert water routes offline, compare gravity and pumping, adjust three lake levels and export GeoJSON. The [online atlas](https://worldifact.com/apps/planet/water/) includes 18 river maps and 15 hypothetical transfers. |
| [WORLDIFACT-RunIcon-1.0.2.zip](https://raw.githubusercontent.com/teslaeco/WORLDIFACT/public-plugins-20261217/plugins/worldifact-public/WORLDIFACT-RunIcon-1.0.2.zip) | Preview the rotating WORLDIFACT mark and Earth. Change the direction or speed and export an animated PNG or GIF. Each original has 12 frames. |

These files are public on GitHub. They are distributed directly by WORLDIFACT. A GitHub installation is separate from listing in the public ChatGPT directory.

## Install from GitHub with Codex

Use a current Codex CLI with marketplace support. Add the collection once, then install either plugin or both.

```sh
codex plugin marketplace add teslaeco/WORLDIFACT --ref public-plugins-20261217 --sparse .agents/plugins --sparse plugins/worldifact --sparse plugins/worldifact-runicon
codex plugin add worldifact@worldifact-plugins
codex plugin add worldifact-runicon@worldifact-plugins
```

[Marketplace definition](../../.agents/plugins/marketplace.json) · [Simulator source](../worldifact/) · [RunIcon source](../worldifact-runicon/)

## Use a ZIP locally

Download your chosen archive and extract it to its own directory. The scripts use Node.js 18 or later. No cloud account, API key or remote server is needed to run them. On a phone you can [open the map](https://worldifact.com/apps/planet/water/#nile-dongola) directly.

From the extracted WORLDIFACT directory, compare a first trial and a deeper first lake. The flow is an example assumption. Pumps remain off.

```sh
node skills/terraforming-planet/scripts/river.cjs colorado --flow 10 --depths 4,4,4
node skills/terraforming-planet/scripts/river.cjs colorado --flow 10 --depths 8,4,4
```

From the extracted RunIcon directory, save the original looping logo. Use a fresh filename for each export.

```sh
node skills/runicon/scripts/runicon.cjs worldifact logo.png forward 200
```

To check a download on Linux, put the archive and [SHA256SUMS](SHA256SUMS) in one directory and run `sha256sum --ignore-missing -c SHA256SUMS`. Earlier versions remain available here for existing links.

The simulator is educational. A mapped river or a proposed canal does not establish available water or continuous flow. The [source notes](../worldifact/skills/terraforming-planet/references/SOURCES.md) include data attribution and licensing.
