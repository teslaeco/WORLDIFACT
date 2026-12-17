# WORLDIFACT RunIcon

Published by Sebastian Laskowski.

Choose either the WORLDIFACT logo or the Earth icon. Preview the original animation or save a custom loop as APNG or GIF. Each design has 12 frames at 256 × 256 pixels. The default cycle lasts 2.4 seconds.

Try “Show me the rotating WORLDIFACT logo” or “Export a reversed Earth GIF with a 1.2 second loop.”

## Local export

The original APNGs are included under `skills/runicon/assets`. To customize them, run Node.js 18 or later from a writable directory. No dependency installation, sign-in or remote service is required.

```sh
node skills/runicon/scripts/runicon.cjs worldifact logo.png forward 200
node skills/runicon/scripts/runicon.cjs earth globe.gif reverse 100
```

The last argument sets the frame delay in milliseconds. Use a multiple of 10 from 50 to 1000. The converter reads only the two bundled icons and creates a new file in the working directory. It refuses to overwrite an existing file. GIF renders partially transparent pixels as opaque. Open an APNG in a compatible viewer to preserve its transparency and motion.

The two original animations are WORLDIFACT artwork. This package includes no third-party artwork or external dependencies. The converter makes no network requests and collects no analytics.

[Support](https://worldifact.com/apps/planet/water/plugin/#support) · [Privacy](https://worldifact.com/apps/planet/water/plugin/#privacy) · [Terms](https://worldifact.com/apps/planet/water/plugin/#terms)
