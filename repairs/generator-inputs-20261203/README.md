# WORLDIFACT generator inputs

The five browser modules in this directory are served from `/world/assets/generator-v21/` on the WORLDIFACT homepage and shop. They repair the text-only submission path and preserve transparency on uploaded images. A user can draw a polygon around one subject before starting the experimental R6 single-view reconstruction. Its 48³ geometry and predicted unseen surfaces remain limitations of the model.

Prompt-only generation uses the existing authenticated image service. The interface reads the live offer and shows the price before a user submits. An account-scoped receipt binds identical requests to one image UUID. A new charge is never initiated by editing, refreshing the page, or selecting a reference. An uploaded image goes directly to R6. Multi-view silhouette reconstruction uses the labelled front, back and side images.

## Reproduce the browser checks

Install Playwright and Pillow, install Playwright Chromium, and run `python tests/browser.py`. To use a system Chromium, set `CHROMIUM_BINARY`. The fixture downloads the two pinned public runtime dependencies. For offline use, set `WF_FIXTURE_MODULES` to their directory. The test uses a local intercepted origin and synthetic account, image and R6 responses. No production job or account transaction is created.

The Chromium checks cover a mobile guest, text-only consent, double click and paid reference reuse, alpha-preserving photo transfer, foreground masking and recovery after reload, and exact input roles for the multi-view route.

Run `python tests/mesh.py` for the direct geometric regression. The real multi-view algorithm builds three GLBs from synthetic transparent PNG pairs. A wider side view must increase the exported depth. Changing rectangles to ovals must alter the vertex bytes and triangle count. This test makes no inference or image-generation requests.
