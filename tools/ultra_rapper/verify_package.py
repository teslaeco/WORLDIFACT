"""Offline, read-only validator for the owner's private ULTRA rapper ZIP.
No GPU, provider API, credit mutation, R2 upload or secret access.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import sys
import zipfile

PREFIX = 'WORLDIFACT_ULTRA_Rapper/'
IMAGES = {
    'hero_front.png': ('fa2f5636855bd4b2a8c16cb22e61ecafe4f7daa0f3e15ec9df206cc8fd9ed7d5', 1024, 1536),
    'multiview_design_sheet.png': ('984e78667d9d5dbebed4765a75e42e3ff81327f53f1053f81a43685ae97b45ff', 1448, 1086),
    'front_view_uncalibrated.png': ('60d3fb2a3fc8d59c47e49c7b8d5328ce27bf8ad0506da31583d719536a23d648', 319, 593),
    'three_quarter_view_uncalibrated.png': ('9f9db64b54197ed932cc7226c2c91b89f50b89d9ff3948c8750e2610f97d2ec2', 283, 593),
    'side_view_uncalibrated.png': ('19b00f482e4f55a1d0c2d2256c7563b9c516ccb2b73529a8339af5c25562446b', 254, 593),
    'back_view_uncalibrated.png': ('f7cb422049962543e364c484b96cf1815bb3c49856cf857c6af6f22c3b582200', 264, 593),
}
EXTRAS = {'reference_manifest.json', 'CODEX_TASK.md'}
MAX_BYTES = 15_000_000


def verify_reference_archive(path: str | Path) -> dict[str, object]:
    """Reject altered, missing, duplicate, oversized or differently dimensioned inputs."""
    result: dict[str, object] = {'valid': False, 'images': len(IMAGES),
                                 'calibrated_cameras': False, 'segmentation_masks_verified': False,
                                 'authorizes_gpu': False}
    with zipfile.ZipFile(path) as archive:
        members = archive.infolist()
        names = [entry.filename for entry in members]
        required = {PREFIX + name for name in IMAGES} | {PREFIX + name for name in EXTRAS}
        if len(names) != len(set(names)) or set(names) != required:
            raise ValueError('Reference files missing, repeated or unexpected')
        if any(entry.is_dir() or entry.file_size > MAX_BYTES or entry.flag_bits & 1 for entry in members):
            raise ValueError('Archive contains a directory, oversized file or encrypted member')
        with archive.open(PREFIX + 'reference_manifest.json') as stream:
            manifest = json.load(stream)
        if manifest.get('project') != 'WORLDIFACT ULTRA' or not isinstance(manifest.get('images'), dict):
            raise ValueError('Missing original reference provenance')
        if set(manifest['images']) != set(IMAGES):
            raise ValueError('Inconsistent manifest image names')
        for name, (expected_hash, width, height) in IMAGES.items():
            member = archive.getinfo(PREFIX + name)
            with archive.open(member) as stream:
                content = stream.read(MAX_BYTES + 1)
            if len(content) > MAX_BYTES or len(content) != member.file_size:
                raise ValueError('Oversized or truncated reference: ' + name)
            actual = hashlib.sha256(content).hexdigest()
            if actual != expected_hash or manifest['images'][name].get('sha256') != actual:
                raise ValueError('Reference sha256 mismatch: ' + name)
            if content[:16] != b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR':
                raise ValueError('Not a PNG with valid header: ' + name)
            dimensions = struct.unpack('>II', content[16:24])
            if dimensions != (width, height) or manifest['images'][name].get('dimensions') != [width, height]:
                raise ValueError('Image dimensions mismatch: ' + name)
    result['valid'] = True
    result['reference_set_sha256'] = hashlib.sha256(
        ''.join(IMAGES[name][0] for name in sorted(IMAGES)).encode()).hexdigest()
    return result


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python tools/ultra_rapper/verify_package.py <owner-private-zip>')
    print(json.dumps(verify_reference_archive(sys.argv[1]), sort_keys=True))
