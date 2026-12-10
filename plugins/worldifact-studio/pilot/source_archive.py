"""Build a reproducible source archive of the reconstructed Studio pilot."""

import hashlib
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "dist/WORLDIFACT-Studio-pilot-source.zip"
# Review each path before adding it. Runtime bindings and local stores stay external.
FILES = (
    ".gitignore",
    "README.md",
    "engine.mjs",
    "package-lock.json",
    "package.json",
    "pilot.mjs",
    "private-store.mjs",
    "review-ingress.mjs",
    "server/accounts.ts",
    "server/entry.ts",
    "server/guard.ts",
    "server/loginPage.ts",
    "server/mcpOAuth.ts",
    "source_archive.py",
    "tests/accounts.test.ts",
    "tests/integration.test.mjs",
    "tests/private-store.test.mjs",
)


def build():
    OUTPUT.parent.mkdir(exist_ok=True)
    with NamedTemporaryFile(dir=OUTPUT.parent, delete=False) as tmp:
        target = Path(tmp.name)
    try:
        with ZipFile(target, "w") as archive:
            for name in FILES:
                info = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, (ROOT / name).read_bytes())
        with ZipFile(target) as archive:
            if archive.testzip() is not None or archive.namelist() != list(FILES):
                raise ValueError("Invalid Studio source archive")
        os.replace(target, OUTPUT)
    finally:
        target.unlink(missing_ok=True)
    print(hashlib.sha256(OUTPUT.read_bytes()).hexdigest(), OUTPUT)


if __name__ == "__main__":
    build()
