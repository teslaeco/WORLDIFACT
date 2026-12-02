#!/usr/bin/env python3
"""Build a bounded, reviewed static Worker. No network or deployment operations."""
import argparse
import base64
import hashlib
import json
from pathlib import Path, PurePosixPath
import re

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_TOTAL_BYTES = 5 * 1024 * 1024
MIMES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.json': 'application/json; charset=utf-8', '.md': 'text/plain; charset=utf-8', '.txt': 'text/plain; charset=utf-8', '.zip': 'application/zip', '.svg': 'image/svg+xml', '.png': 'image/png', '.jpg': 'image/jpeg'}


def build(source_root, names, template):
    root = Path(source_root)
    if not root.is_dir() or root.is_symlink():
        raise ValueError('Source root must be a real directory')
    root = root.resolve()
    assets = {}
    total = 0
    for name in names:
        if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9_./-]+', name):
            raise ValueError('Invalid public path')
        parts = name.split('/')
        if any(part in ('', '.', '..') for part in parts) or name in assets:
            raise ValueError('Noncanonical or duplicate public path')
        path = root
        for part in parts:
            path = path / part
            if path.is_symlink():
                raise ValueError('Symlinks are not public assets')
        if not path.is_file() or not path.resolve().is_relative_to(root):
            raise ValueError('Missing or unconfined public asset')
        mime = MIMES.get(path.suffix)
        if not mime:
            raise ValueError('Unsupported public type')
        if path.stat().st_size > MAX_FILE_BYTES:
            raise ValueError('Asset exceeds static-package budget')
        with path.open('rb') as source:
            data = source.read(MAX_FILE_BYTES + 1)
        if len(data) > MAX_FILE_BYTES:
            raise ValueError('Asset grew beyond static-package budget')
        total += len(data)
        if total > MAX_TOTAL_BYTES:
            raise ValueError('Package exceeds static-package budget')
        if name.endswith(('.html', '.js', '.mjs', '.css', '.json', '.md', '.txt', '.svg')):
            data.decode('utf-8', errors='strict')
        entry = {'mime': mime, 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest(), 'base64': base64.b64encode(data).decode('ascii')}
        if path.suffix == '.zip':
            entry['download'] = PurePosixPath(name).name
        assets[name] = entry
    if 'demo/index.html' not in assets:
        raise ValueError('Package needs an explicit demo/index.html')
    marker = '__TOUCH_CONTROL_ASSETS__'
    if template.count(marker) != 1:
        raise ValueError('Template must contain exactly one asset marker')
    worker = template.replace(marker, json.dumps(assets, separators=(',', ':'), sort_keys=True))
    receipt = {'schema_version': 1, 'status': 'prepared_not_deployed', 'route': '/tools/touch-control/', 'files': {name: {key: value for key, value in asset.items() if key != 'base64'} for name, asset in assets.items()}, 'total_bytes': total, 'worker_sha256': hashlib.sha256(worker.encode()).hexdigest()}
    return worker, receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', type=Path, required=True)
    parser.add_argument('--allowlist', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    names = json.loads(args.allowlist.read_text())
    if not isinstance(names, list) or not names:
        raise ValueError('Allowlist must be a nonempty array')
    worker, receipt = build(args.site, names, Path(__file__).with_name('worker.template.mjs').read_text())
    args.output.mkdir(parents=True, exist_ok=True)
    for name in ('worker.mjs', 'build-receipt.json'):
        target = args.output / name
        if target.is_symlink():
            raise ValueError('Output may not follow a symlink')
    (args.output / 'worker.mjs').write_text(worker)
    (args.output / 'build-receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps({'files': len(receipt['files']), 'bytes': receipt['total_bytes'], 'worker_sha256': receipt['worker_sha256']}))


if __name__ == '__main__':
    main()
