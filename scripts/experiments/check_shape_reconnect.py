"""Observe already running study jobs in Chromium through a connection loss and recovery."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
import urllib.request
from playwright.sync_api import sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--origin", default="http://127.0.0.1:5181")
parser.add_argument("--evidence", required=True, type=Path)
args = parser.parse_args()
if urlparse(args.origin).hostname not in ("localhost", "127.0.0.1", "::1"):
    parser.error("Use a local development server")
route = "/experiments/lighthouse"
status_url = args.origin + route + "/_local-shape/status"
with urllib.request.urlopen(status_url, timeout=5) as response:
    before = json.load(response)
active = {mode: job["id"] for mode, job in before.items() if job["state"] in ("running", "queued")}
assert active, "Start a study job separately before this read-only check"
steps = []
def record(action):
    steps.append({"at": datetime.now(timezone.utc).isoformat(), "action": action})

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox", "--disable-gpu"])
    context = browser.new_context()
    page = context.new_page()
    posts = []
    page.on("request", lambda request: posts.append(request.url) if request.method == "POST" else None)
    page.goto(args.origin + route + "?lang=en", wait_until="domcontentloaded")
    section = page.locator("section[aria-labelledby='lh-shape-title']")
    section.scroll_into_view_if_needed()
    for job_id in active.values():
        section.get_by_text(job_id, exact=True).wait_for()
    record("Read live job IDs and status before disconnect")
    warning = section.get_by_text("Local worker connection lost.", exact=False)

    context.set_offline(True)
    warning.wait_for(timeout=20000)
    for job_id in active.values():
        assert section.get_by_text(job_id, exact=True).is_visible()
    assert section.get_by_role("button", name="Run · text", exact=True).count() == 0
    record("Chromium offline; last-known IDs retained and reconnecting message visible")

    def unavailable(handler):
        handler.abort("failed")
    page.route(status_url, unavailable)
    context.set_offline(False)
    page.reload(wait_until="domcontentloaded")
    warning.wait_for(timeout=18000)
    for job_id in active.values():
        assert section.get_by_text(job_id, exact=True).is_visible()
    record("Page refreshed with app assets reachable and status requests still interrupted; remembered IDs restored")

    page.unroute(status_url, unavailable)
    warning.wait_for(state="hidden", timeout=18000)
    for job_id in active.values():
        assert section.get_by_text(job_id, exact=True).is_visible()
    record("Restored live polling with the same server job IDs")
    assert not posts, "Read-only recovery must issue no POST"
    version = browser.version
    browser.close()

with urllib.request.urlopen(status_url, timeout=5) as response:
    after = json.load(response)
for mode, job_id in active.items():
    assert after[mode]["id"] == job_id
report = {"browser": "Chromium " + version, "scope": "Actual opt-in local CPU job queue",
          "initial": {m: {"id": j.get("id"), "state": j["state"]} for m,j in before.items()},
          "final": {m: {"id": j.get("id"), "state": j["state"]} for m,j in after.items()},
          "events": steps, "browser_post_requests": len(posts)}
args.evidence.write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
