"""Compare the previous and current native terrain CLI with the same bounded input rasters."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import numpy as np
import rasterio
from rasterio.transform import from_origin

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = Path('earth2025/terrain/scripts')
BASE = '25a0f39d95e09d194e207c9567ee191836d66649'


def run_export(folder, previous):
    scripts = folder / 'scripts'
    output = folder / 'out'
    scripts.mkdir(parents=True)
    output.mkdir()
    entry = scripts / 'native_terrain.py'
    if previous:
        entry.write_bytes(subprocess.check_output(
            ['git', 'show', f'{BASE}:{SCRIPTS}/native_terrain.py'], cwd=ROOT))
    else:
        shutil.copyfile(ROOT / SCRIPTS / entry.name, entry)
        shutil.copy(ROOT / SCRIPTS / 'roblox_xml.py', scripts)
    for name, size, dtype in [('Copernicus-DSM.tif', 320, 'int16'), ('SnowIce-openEO.tif', 400, 'uint8')]:
        row, column = np.indices((size, size))
        values = 2800 + ((3 * column + row) // 4) % 650 if size == 320 else np.where((row + column) % 17 < 8, 100, 0)
        transform = from_origin(423800, 5152200, 8000 / size, 8000 / size)
        with rasterio.open(output / name, 'w', driver='GTiff', width=size, height=size,
                           count=1, dtype=dtype, crs='EPSG:32632', transform=transform) as dataset:
            dataset.write(values.astype(dtype), 1)
    subprocess.run([sys.executable, entry], check=True)
    return {p.relative_to(output).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (output / 'DCC').rglob('*') if p.is_file()}


with tempfile.TemporaryDirectory() as temp:
    baseline = run_export(Path(temp) / 'before', previous=True)
    current = run_export(Path(temp) / 'after', previous=False)
    assert baseline == current and len(current) == 3, 'Legacy terrain exports changed'
    for name, digest in sorted(current.items()):
        print(digest, name)
