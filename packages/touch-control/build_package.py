"""Build the reviewed local extension ZIP and root demo; no network or publication."""
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parent
FILES = ["manifest.json", "service-worker.js", "editing.js", "key-state.js", "control.js"]


def build():
    manifest = json.loads((ROOT / "extension/manifest.json").read_text())
    assert manifest["manifest_version"] == 3
    assert sorted(manifest["permissions"]) == ["activeTab", "scripting"]
    for forbidden in ("host_permissions", "optional_permissions", "content_scripts", "externally_connectable"):
        assert forbidden not in manifest
    html = (ROOT / "demo/index.html").read_text().replace('href="demo.css"', 'href="demo/demo.css"')
    html = html.replace('src="demo.js"', 'src="demo/demo.js"').replace('../extension/', 'extension/')
    html = html.replace('../worldifact-touch-control-extension.zip', 'worldifact-touch-control-extension.zip')
    html = html.replace('../README.md', 'README.md').replace('src="creator-mouse.jpg"', 'src="demo/creator-mouse.jpg"')
    (ROOT / "index.html").write_text(html)
    output = ROOT / "worldifact-touch-control-extension.zip"
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in FILES:
            info = zipfile.ZipInfo(name, (2026, 12, 2, 0, 0, 0)); info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, (ROOT / "extension" / name).read_bytes())
        info = zipfile.ZipInfo("README.md", (2026, 12, 2, 0, 0, 0)); info.compress_type = zipfile.ZIP_DEFLATED
        archive.writestr(info, (ROOT / "README.md").read_bytes())
    with zipfile.ZipFile(output) as archive:
        assert archive.testzip() is None
        assert set(archive.namelist()) == set(FILES + ["README.md"])
    print(json.dumps({"zip": output.name, "bytes": output.stat().st_size,
                      "sha256": hashlib.sha256(output.read_bytes()).hexdigest()}))


if __name__ == "__main__":
    build()
