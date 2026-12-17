---
name: runicon
description: Preview or export the rotating WORLDIFACT logo or Earth icon. Use for the two bundled designs, animated PNG or GIF conversion, changes to playback speed, and reversing the loop.
---

# WORLDIFACT RunIcon

Respond in the user's language. For a request about the rotating WORLDIFACT logo, show the original animated PNG by default. For Earth, select the globe. Only these two built-in designs are available.

## Choose a design

- WORLDIFACT uses `assets/ikona.png` and the command argument `worldifact`.
- Earth uses `assets/ziemia.png` and the argument `earth`.

Each original is a 256 × 256 animated PNG with 12 frames. Each frame lasts 200 ms, so the complete loop lasts 2.4 seconds. Both repeat indefinitely. For original previews use the bundled file directly, or copy its bytes to a new file in the user's output directory. Provide an inline preview where supported and a file link.

## Customize an export

Run `scripts/runicon.cjs` with Node.js 18 or later from a writable output directory. Resolve the script relative to this skill. Pass separate arguments, using only the allowed choices below. Use a fresh, simple filename you generate. Never interpolate arbitrary user text into a shell command.

```sh
node /path/to/skills/runicon/scripts/runicon.cjs worldifact worldifact.png forward 200
node /path/to/skills/runicon/scripts/runicon.cjs earth earth-fast.gif forward 100
node /path/to/skills/runicon/scripts/runicon.cjs worldifact worldifact-reversed.png reverse 200
```

1. Choose `worldifact` or `earth`.
2. Use a filename ending in `.png` for APNG or `.gif` for GIF. Begin with an ASCII letter or digit and use at most 63 letters, digits, hyphens or underscores before the extension. Use no path components. Existing files are protected.
3. Choose `forward` for the original rotation or `reverse` to retain the same first frame and reverse the remaining sequence.
4. Set the frame delay to 50–1000 ms, in steps of 10 ms. For a requested total loop duration, divide the duration in milliseconds by 12, then round to the nearest supported step. Report the actual loop time. A shorter delay means faster rotation.

Use the script's JSON result to confirm success and timing before attaching the new file. If the file exists, retry with a fresh name. If the runtime is unavailable, offer an original animated PNG and explain which requested changes could not be made. If integrity verification fails, stop.

GIF preserves fully transparent areas but makes partially transparent pixels opaque. Prefer APNG for the original transparency. Some apps display a static first frame, even when the file contains animation. For playback checks, open the exported file in an animation-capable viewer. Distinguish file verification from playback on a particular site.
