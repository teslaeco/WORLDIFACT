# WORLDIFACT browser visual hull

These three WORLDIFACT modules restore the published browser implementation pinned by the earlier generator's geometry test. The files are copied byte for byte from the shipped browser assets. The two-view reconstruction runs locally. The separately hosted, single-view R6 inference service is outside this module.

| Browser source | SHA-256 |
| --- | --- |
| [silhouette.js](https://worldifact.com/world/assets/generator-v21/silhouette.js) | `ab19bb0a76f2177ebb4c546dff5cda3520a81ed81e679915ec2c577891b1e444` |
| [finish.js](https://worldifact.com/world/assets/generator-v21/finish.js) | `86c36911b7638e2d90173be452014119d7980f6bff56a7b1352416f7c8714e1b` |
| [web-surface.js](https://worldifact.com/world/assets/generator-v21/web-surface.js) | `d76ea13e0affc3135e49e77edf9a0cccada61e36332fea7db73a237778a62736` |

The repository's earlier regression reconstructs three actual meshes from generated front and side masks. A 36-pixel and a 96-pixel side view produce different depth for the same front view. Changing both silhouettes from rectangles to ellipses changes the topology. [Original test and source pins](https://github.com/teslaeco/WORLDIFACT/blob/567398296a716677bf794a3937dc791e4d43cbb7/repairs/generator-inputs-20261203/tests/mesh.py)

The current form uses the 52-cell vertical sampling profile with measured front and right-side outlines. The mesh contains photo-derived vertex colors, inferred colors on unseen faces, UVs and a generated 1024 × 1024 tangent-space normal map. GLB dimensions are normalized. The source views determine the hull and color. The model cannot resolve interior concavities hidden in both views.

With the app running locally through `npm run dev -- --port 4179`, use Python 3, Playwright and Chromium to exercise all three example inputs through the customer form. Set `CHROMIUM_BINARY` to use an installed Chromium executable. The test saves the GLBs it downloads and prints their hashes.

```sh
python3 scripts/check-lighthouse-silhouette.py --output /tmp/worldifact-silhouettes
```

Add `--receipt /tmp/hull-runs.json` to capture hashes of the selected inputs, including the two JPEGs decoded from the clip, the browser's monotonic intervals from Generate to the download link and to the saved copy, plus the hashes of all three downloaded GLBs. The test compares each generated file against the corresponding download served by the build. [Recorded run](../../../public/experiments/lighthouse/qa/hull-runs.json)
