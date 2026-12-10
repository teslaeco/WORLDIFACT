# Local neural lighthouse study

The local study uses the OpenAI Shap-E models directly on the CPU. The model and CLIP revisions match the project's [native text adapter](../../tools/runpod_worker/native_text_shap_e.py). The review form offers the English paragraph of the authored lighthouse brief and the rendered reference as separate fixed inputs. Text uses `text300M`. Image uses `image300M`. Both models use the Shap-E transmitter to decode the sampled field. The experiment is independent of the Shop's paid job coordinator and the WORLDIFACT Surface Flow terrain experiment.

## Reproduce the environment

Use Python 3.12 and Linux with sufficient temporary space for CPU PyTorch, the two public model checkouts and about 5 GB of model weights. Under a working directory of your choice, clone each upstream repository and check out the revisions below.

| Local directory | Upstream | Revision |
| --- | --- | --- |
| `shap-e` | [OpenAI Shap-E](https://github.com/openai/shap-e) | `50131012ee11c9d2617f3886c10f000d3c7a3b43` |
| `CLIP` | [OpenAI CLIP](https://github.com/openai/CLIP) | `d05afc436d78f1c48dc0dbf8e5980a9d471f35f6` |

Install the CPU wheels for PyTorch 2.6.0 and torchvision 0.21.0 in a separate Python environment. Install Shap-E's Python dependencies, the CLIP dependencies, trimesh and xatlas 0.0.11. The experiment adds the two checkouts to its Python path and verifies their revisions and tracked files. The original software and model data remain subject to the upstream terms.

Prepare `shap_e_model_cache/` next to the two checkouts. The URLs and SHA-256 digests of the `transmitter`, `text300M` and `image300M` weights and configurations and the `diffusion` config are listed in the pinned `shap_e/models/download.py`. Use the OpenAI CLIP `ViT-L/14` URL in the pinned `clip/clip.py`. Keep the original filenames. Before inference, the study runner checks each file against the corresponding upstream digest. The runner needs only local files.

## Start a study job

From the repository root, set `WF_SHAPE_WORKSPACE` to the directory containing the checkouts and model cache, and `STUDIO_SHAPE_PYTHON` to the absolute path of the Python interpreter. Start the optional development queue on loopback.

```sh
npm run dev -- --host 127.0.0.1 --port 5181 --strictPort
```

Open `/experiments/lighthouse?lang=en` and use **Run · text** or **Run · image** under **Shap-E · CPU**. The queue retains job IDs across refreshes and runs one fixed study input at a time. Repeated clicks reuse the existing job. An explicit retry after a failure checks the previous job ID. The queue checks the input, GLB and texture hashes against the run receipt before it exposes the three files together. Run `node --test tests/lighthouse-shape-queue.test.mjs` to check duplicate submissions, serialization, invalid receipts and targeted retries. The static viewer reads completed artifacts. The Vite development middleware is excluded from the production build.

A single command can also reproduce an individual output. Use a fresh output directory.

```sh
"$STUDIO_SHAPE_PYTHON" scripts/experiments/shap_e_cpu.py --mode text \
  --input public/experiments/lighthouse/inputs/prompt.txt --output /tmp/lighthouse-text-replay
```

Each receipt records the input SHA-256, source revisions, weight digests, seed, guidance, sampling steps, field grid, elapsed time, mesh counts and artifact hashes. The output GLB has an embedded base-color map baked from the decoded field's RGB values. The exported PNG exposes those same colors for inspection. Coordinates use relative model units. The experiment makes no real-world scale calibration.

While a job is active, the browser keeps its last known job IDs in the current development tab's session storage. If status polling loses its connection, it labels those values as stale and resumes GET requests. Refreshing a loaded development page can recover them as soon as the application assets are reachable. To repeat the read-only browser check, run `python scripts/experiments/check_shape_reconnect.py --evidence /tmp/reconnect.json` while a local study job is running or queued. [Observed Chromium transitions](../../docs/evidence/lighthouse/shap-e-reconnect.json)

Chromium 156 used the six visible download links on the compiled study page. The GLB, PNG and receipt for each completed job matched its recorded SHA-256 values, and the standalone PNG pixels matched the embedded texture. Text job `shap-e-text-44d2a2be5cc34d919ca680a16a4b864f` took 839.73 seconds and produced GLB SHA-256 `fce6ac3488abb90645b1c04429fb3cad8451d21e109beb547898e433c52dfb5f`. Image job `shap-e-image-8648b43cb9c74048a4ca39b71858f3b0` took 1213.24 seconds and produced GLB SHA-256 `a25eeba80ad85ee8c1a2c09d416366a4ab9b60b96aff4503d7bd3d0caa3ae830`.

## Reproduce the independent Blender comparison

From the repository root, render the checked-in authored reference and both completed study jobs. The command creates a new QA output directory. Blender needs its glTF importer, Cycles CPU, NumPy, Pillow with WebP support, and the DejaVu Sans font. The historical report uses its original UTC inspection date.

```sh
qa_output=$(mktemp -d)
blender -b --factory-startup -noaudio -t 1 --python-exit-code 1 \
  -P scripts/experiments/inspect_shap_e.py -- \
  --output "$qa_output" --report-date 2026-12-10
cmp "$qa_output/shap-e-blender-comparison.webp" public/experiments/lighthouse/qa/shap-e-blender-comparison.webp
cmp "$qa_output/shap-e-blender-inspection.json" public/experiments/lighthouse/qa/shap-e-blender-inspection.json
```

A clean run using Blender 4.3.2, NumPy 2.2.4, Pillow 11.1.0, libwebp 1.5.0 and FreeType 2.13.3 reproduced both files byte for byte. The WebP SHA-256 is `d9dbe90ccf31f667493cc6ff606814a8f2e6f79cdbe1ff1ca75515e71453f49f` and the JSON SHA-256 is `11a0cfa33d80230b014795a1dbb2279c4fdc6042f0ef77f06b763bdd49a3b0de`. Other renderer, font and encoder versions can change pixels or compressed bytes and thus the image digest recorded in the JSON. Use `--font` to supply a local DejaVuSans.ttf file if needed. Omit `--report-date` for a new inspection dated today.

The script verifies input, job, receipt and output hashes, measures topology and material data, renders four orthographic views per file, and measures front and side silhouette overlap. Human notes in the report are keyed to the exact model digests. [Portable Blender inspection](inspect_shap_e.py) · [Measured data](../../public/experiments/lighthouse/qa/shap-e-blender-inspection.json) · [Rendered comparison](../../public/experiments/lighthouse/qa/shap-e-blender-comparison.webp)
