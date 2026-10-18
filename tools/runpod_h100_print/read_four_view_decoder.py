"""Recover one existing decoder for CPU diagnosis; no provider or R2 writes."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools/runpod_worker'))
from storage import S3Store
from tools.runpod_h100_print.prepare_four_view_masks import seal

JOB = '44de88be-b2a4-4ff7-8d59-4eb0af9496da'
SCOPE = '35868cadec6541a425064c7d001c51d2f2740c0982d1db704bd5e4f89bcd0c15'
EXPECTED = '27ae19455b12bb23157a5688ee4a4b2c1ce6da798ab098c0aee1a06a42850512'
SIZE = 151367240


def main():
    import numpy as np
    cfg = json.loads((ROOT / 'ops/ROBOT_FOUR_VIEW_RUN_20261018.json').read_text())
    spec = json.loads((ROOT / 'ops/ROBOT_FOUR_VIEW_QUALIFICATION_20261018.json').read_text())
    assert cfg['jobId'] == spec['jobId'] == JOB and spec['scope'] == SCOPE
    out = ROOT / 'decoder-recovery'
    out.mkdir(mode=0o700)
    s = S3Store.from_env()
    key = f'jobs/{SCOPE}/{JOB}/raw/decoder.npz'
    response = s.client.get_object(Bucket=s.bucket, Key=key)
    body = response['Body']
    temporary = out / 'decoder.npz'
    try:
        assert response['ContentLength'] == SIZE
        h = hashlib.sha256(); size = 0
        with temporary.open('xb') as stream:
            while size < SIZE:
                data = body.read(min(1024**2, SIZE - size))
                assert data
                stream.write(data); h.update(data); size += len(data)
            assert not body.read(1)
        assert h.hexdigest() == EXPECTED and size == SIZE
        with np.load(temporary, allow_pickle=False) as data:
            assert set(data.files) == {'vertices', 'faces', 'coords', 'attrs'}
            shapes = {name: list(data[name].shape) for name in data.files}
            attr = data['attrs']; assert attr.ndim == 2 and attr.shape[1] == 6
            assert np.isfinite(attr).all()
            color = attr[:, :3].astype(np.float32)
            green = (color[:, 1] > color[:, 0] * 1.25) & (color[:, 1] > color[:, 2] * 1.2) & (color[:, 1] > .3)
            report = {'jobId': JOB, 'sourceSha256': EXPECTED, 'shapes': shapes,
                      'attributeMin': attr.min(axis=0).tolist(), 'attributeMax': attr.max(axis=0).tolist(),
                      'meanRGB': color.mean(axis=0).tolist(), 'greenVoxelFraction': float(green.mean()),
                      'newInferenceCalls': 0, 'printReady': False}
        seal(temporary.read_bytes(), cfg['recipientPublicKeyPem'], out / 'decoder.npz.sealed')
        (out / 'diagnosis.json').write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps(report))
    finally:
        body.close()
        temporary.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
