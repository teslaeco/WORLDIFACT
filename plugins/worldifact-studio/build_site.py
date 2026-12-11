"""Package the guest site for isolated review or approved static hosting."""
import argparse
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent
PAGES = ("index.html", "support/index.html", "privacy/index.html", "terms/index.html")
ICONS = ("assets/runicon.png", "assets/studio.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new site ZIP; use a fresh filename")
    args = parser.parse_args()
    buf = BytesIO()
    with ZipFile(buf, "w") as archive:
        for source, names in (("site", PAGES), ("package", ICONS)):
            for name in names:
                entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                entry.compress_type = ZIP_DEFLATED
                entry.external_attr = 0o100644 << 16
                archive.writestr(entry, (ROOT / source / name).read_bytes())
    with args.output.open("xb") as destination:
        destination.write(buf.getbuffer())


if __name__ == "__main__":
    main()
