"""Check one authorized local SnowEx20 master row and pit-wall photograph."""
import argparse
import csv
from datetime import datetime
from hashlib import sha256
import json
import math
from pathlib import Path
import re

MASTER = "SnowEx20_SnowPits_GMIOP_Summary_SWE_2020_v01.csv"

def local_day(text):
    value = text.strip().split()[0].split("T")[0]
    for pattern in ("%Y-%m-%d", "%m/%d/%Y", "%Y%m%d"):
        try:
            return datetime.strptime(value, pattern).strftime("%Y%m%d")
        except ValueError:
            continue
    raise ValueError("Unknown field date: " + value)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("master", type=Path)
    parser.add_argument("photo", type=Path)
    args = parser.parse_args()
    match = re.fullmatch(r"SnowEx20_SnowPits_GMIOP_(\d{8})_([A-Za-z0-9-]+)_pit1_v01\.jpg", args.photo.name)
    if not match or args.master.name != MASTER:
        parser.error("Expected the official SWE master and a v01 pit1 photograph")
    with args.master.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        ids = [key for key in fields if key.strip("# ").replace(" ", "").lower() == "pitid"]
        dates = [key for key in fields if key.strip("# ").lower().startswith("date")]
        if len(ids) != 1 or len(dates) != 1:
            parser.error("Unrecognized or ambiguous pit ID/date columns: " + repr(fields))
        day, pit = match.groups()
        rows = [row for row in reader if row[ids[0]].strip() == pit and local_day(row[dates[0]]) == day]
    if len(rows) != 1:
        parser.error(f"Expected exactly one row; found {len(rows)}")
    row = rows[0]
    values = {key: float(row[key]) for key in ("Snow Depth (cm)", "SWE Mean (mm)")}
    if any(not math.isfinite(x) or x < 0 for x in values.values()):
        parser.error("Missing or invalid measurement")
    photo = args.photo.read_bytes()
    if not photo.startswith(b"\xff\xd8\xff") or not photo.endswith(b"\xff\xd9"):
        parser.error("File lacks JPEG boundary markers")
    print(json.dumps(dict(pit=pit, day=day, measurements=values,
                          master_sha256=sha256(args.master.read_bytes()).hexdigest(),
                          photo_sha256=sha256(photo).hexdigest(),
                          visual_review="pending; exclude from model inputs")))

if __name__ == "__main__":
    main()
