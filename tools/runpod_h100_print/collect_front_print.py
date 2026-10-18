"""Read, hash and encrypt real qualification outputs after verified GPU cleanup."""
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools/runpod_worker'))
from storage import S3Store, MAX_ARTIFACT, MAX_DECODER_ARTIFACT, digest
from engine import H100_EXPORT_CHECKPOINTS
from four_view_worker import prefix, require
from tools.runpod_h100_print.execute_front_print import SPEC, RUN, read_json
from tools.runpod_h100_print.prepare_four_view_masks import seal
from tools.runpod_h100_print.collect import download


def main():
    spec, cfg = json.loads(SPEC.read_bytes()), json.loads(RUN.read_bytes())
    store, p = S3Store.from_env(), prefix(spec)
    cleanup = read_json(store, p + 'independent-cleanup.json') or read_json(store, p + 'operator-cleanup.json')
    require(type(cleanup) is dict and cleanup.get('deleted') is True, 'GPU_CLEANUP_REQUIRED_BEFORE_COLLECTION')
    out = ROOT / 'front-print-delivery'
    for group in ('review', 'original', 'game', 'source', 'make'):
        (out / group).mkdir(parents=True, exist_ok=True)
    report = {'jobId': spec['jobId'], 'scope': spec['scope'], 'sourceSha256': spec['sourceSha256'],
              'cleanup': cleanup, 'artifacts': [], 'printReady': False, 'productionEnabled': False}
    for name in ('result.json', 'failure.json', 'operator-execution.json', 'input-receipt.json'):
        value = read_json(store, p + name)
        if value is not None:
            (out / 'review' / name).write_text(json.dumps(value, indent=2) + '\n')
    names = {'raw/' + n for n in ('decoder.npz', 'gpu.json', 'engine.json', 'original.glb', 'texture-evidence.json', 'surface.glb', 'surface-evidence.json')}
    names |= {'outputs/' + n for n in H100_EXPORT_CHECKPOINTS}
    total = 0
    with tempfile.TemporaryDirectory(prefix='four-view-verified-') as temp:
        for relative in sorted(names):
            checkpoint = read_json(store, p + 'checkpoints/' + relative + '.json')
            if checkpoint is None:
                continue
            require(checkpoint.get('jobId') == spec['jobId'], 'CHECKPOINT_JOB_CHANGED')
            item = checkpoint['artifact']
            limit = MAX_DECODER_ARTIFACT if relative == 'raw/decoder.npz' else MAX_ARTIFACT
            require(item.get('key') == p + relative and type(item.get('bytes')) is int
                    and 0 < item['bytes'] <= limit and re.fullmatch(r'[a-f0-9]{64}', item.get('sha256', '')),
                    'CHECKPOINT_ARTIFACT_CHANGED')
            total += item['bytes']; require(total <= 2 * 1024**3, 'TOTAL_DELIVERY_LIMIT')
            path = Path(temp) / relative
            download(store.client, store.bucket, item, path)
            require(digest(path) == item['sha256'], 'INDEPENDENT_ARTIFACT_HASH_FAILED')
            delivery = None
            # Native decoder is independently streamed/hashed and remains durable
            # in private R2; the useful review/export files get encrypted delivery.
            if relative != 'raw/decoder.npz':
                group = ('review' if path.suffix in ('.json', '.png') else
                         'original' if relative == 'raw/original.glb' else
                         'source' if path.name == 'source.blend' else
                         'make' if path.name.startswith('make.') else 'game')
                delivery = group + '/' + relative.replace('/', '__') + '.sealed'
                seal(path.read_bytes(), cfg['recipientPublicKeyPem'], out / delivery)
            report['artifacts'].append({**item, 'actualBytesVerified': True, 'delivery': delivery})
            path.unlink()
    (out / 'review/verified-manifest.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({'state': 'PRIVATE_OUTPUT_BYTES_VERIFIED', 'count': len(report['artifacts']),
                      'totalBytes': total, 'jobId': spec['jobId'], 'printReady': False}))


if __name__ == '__main__':
    main()
