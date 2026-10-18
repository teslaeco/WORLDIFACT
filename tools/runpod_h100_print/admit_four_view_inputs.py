"""Reproduce reviewed CPU masks exactly and persist eight private input PNGs."""
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools/runpod_worker'))
from tools.runpod_h100_print.prepare_four_view_masks import fetch_source, prepare
from tools.oracle_h100_bridge.r2_v2_source_audit import configured_client
from storage import S3Store
from four_view_worker import prefix, require
from multiview_candidate import VIEWS


def main():
    spec = json.loads((ROOT / 'ops/ROBOT_FOUR_VIEW_QUALIFICATION_20261018.json').read_bytes())
    archive, receipt = prepare(fetch_source(configured_client(os.environ)))
    require(receipt['assets'] == spec['maskReview']['assets'], 'MASK_REPRODUCTION_DIFFERS_FROM_VISUAL_REVIEW')
    store = S3Store.from_env()
    assets = []
    with zipfile.ZipFile(io.BytesIO(archive)) as z, tempfile.TemporaryDirectory() as temp:
        for view in VIEWS:
            for suffix in ('.png', '.mask.png'):
                name = view + suffix
                expected = spec['maskReview']['assets'][name]
                raw = z.read(name)
                path = Path(temp) / name
                path.write_bytes(raw)
                key = prefix(spec) + 'inputs/' + name
                # Existing exact inputs may be reused after a CPU-only interruption.
                prior = store.read(key, 12 * 1024**2)
                if prior is None:
                    item = store.put_file(key, path, 'image/png')
                else:
                    require(prior == raw, 'EXISTING_INPUT_CONFLICT')
                    item = {'key': key, **expected, 'mime': 'image/png'}
                actual = store.read(key, 12 * 1024**2)
                require(actual == raw and hashlib.sha256(actual).hexdigest() == expected['sha256'],
                        'PRIVATE_INPUT_READBACK_FAILED')
                assets.append(item)
    result = {'state': 'PRIVATE_FOUR_VIEW_INPUTS_HASH_VERIFIED', 'jobId': spec['jobId'],
              'sourceSha256': spec['sourceSha256'], 'assets': assets,
              'gpuCalls': 0, 'productionEnabled': False}
    require(store.create_json(prefix(spec) + 'input-receipt.json', result), 'INPUT_RECEIPT_EXISTS_RECONCILE')
    out = Path('four-view-input-proof'); out.mkdir()
    (out / 'receipt.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
