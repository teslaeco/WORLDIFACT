"""Create a sibling page inside an existing private, authenticated noVNC webroot."""
import argparse
import os
from pathlib import Path
import shutil

p = argparse.ArgumentParser()
p.add_argument("root", type=Path)
root = p.parse_args().root
template = (root / "vnc.html").read_text()
if "app/ui.js" not in template or "</body>" not in template:
    raise SystemExit("Expected the noVNC full UI with an ES-module app/ui.js")
assets = root / "worldifact-input"
page = root / "worldifact-vnc.html"
if page.exists() or assets.exists():
    raise SystemExit("Destination already exists")
shutil.copytree(Path(__file__).parent / "worldifact-input", assets)
try:
    with page.open("x") as out:
        out.write(template.replace("</body>", '<link rel="stylesheet" href="worldifact-input/panel.css">\n<script type="module" src="worldifact-input/panel.js"></script>\n</body>', 1))
except Exception:
    shutil.rmtree(assets)
    raise
print(page)
