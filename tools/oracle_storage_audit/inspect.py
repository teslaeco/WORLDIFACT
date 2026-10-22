"""Read-only, output-redacted Oracle block-volume and mount inventory.

Runs over strict-host-key verified SSH on the owner's Oracle VM. No account data,
paths, device names, mount commands, privileged operations or writes are emitted.
"""
from __future__ import annotations
import json
import os
import subprocess

GIB = 1024 ** 3
MAX_DISKS = 32
REVISION = 'worldifact-oracle-storage-readonly-20261022-v1'

def _volume_size(value):
    try:
        amount = int(value)
    except (TypeError, ValueError):
        raise ValueError('INVALID_BLOCK_SIZE') from None
    if amount <= 0 or amount > 1_125_899_906_842_624:
        raise ValueError('INVALID_BLOCK_SIZE')
    return round(amount / GIB, 2)

def _mounts(node):
    if not isinstance(node, dict):
        raise ValueError('INVALID_BLOCK_TREE')
    result = []
    point = node.get('mountpoint')
    if isinstance(point, str) and point.startswith('/') and len(point) <= 1024:
        result.append(point)
    children = node.get('children', [])
    if not isinstance(children, list) or len(children) > 128:
        raise ValueError('INVALID_BLOCK_TREE')
    for child in children:
        result.extend(_mounts(child))
    return result

def _space(path, statvfs):
    try:
        raw = statvfs(path)
        block = int(raw.f_frsize)
        blocks = int(raw.f_blocks)
        available = int(raw.f_bavail)
        if not (0 < block <= 2 ** 20 and 0 <= available <= blocks <= 2 ** 50):
            raise ValueError('STATVFS_INVALID')
        return {'totalGiB': round(block * blocks / GIB, 2),
                'freeGiB': round(block * available / GIB, 2)}
    except (OSError, OverflowError, TypeError, ValueError):
        return {'totalGiB': None, 'freeGiB': None}

def summarize(data, statvfs=os.statvfs):
    if not isinstance(data, dict) or not isinstance(data.get('blockdevices'), list):
        raise ValueError('UNVERIFIED_BLOCK_LIST')
    volumes = data['blockdevices']
    disks = [v for v in volumes if isinstance(v, dict) and v.get('type') == 'disk']
    if not 1 <= len(disks) <= MAX_DISKS:
        raise ValueError('UNVERIFIED_BLOCK_COUNT')
    secondary = []
    for disk in disks:
        size = _volume_size(disk.get('size'))
        mounted = list(dict.fromkeys(_mounts(disk)))
        if '/' in mounted:
            continue
        actual = [p for p in mounted if p != '/' and p != '/proc' and p != '/sys']
        readable = [_space(p, statvfs) for p in actual]
        secondary.append({'sizeGiB': size,
                          'mounted': bool(actual),
                          'filesystems': readable})
    return {'revision': REVISION, 'verified': True, 'readOnly': True, 'writes': 0,
            'rootFilesystem': _space('/', statvfs), 'blockDisks': len(disks),
            'secondaryDiskCount': len(secondary),
            'secondaryMountedCount': sum(1 for d in secondary if d['mounted']),
            'secondaryDisks': secondary}

def main():
    try:
        result = subprocess.run(['lsblk', '--json', '--bytes', '--output',
                                 'NAME,SIZE,TYPE,MOUNTPOINT,FSTYPE'],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                text=True, timeout=9, check=False)
        if result.returncode != 0 or len(result.stdout) > 65_536:
            raise ValueError('LSBLK_NOT_AVAILABLE')
        data = json.loads(result.stdout)
        report = summarize(data)
        print(json.dumps(report, sort_keys=True))
    except (ValueError, OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
        print(json.dumps({'revision': REVISION, 'verified': False, 'readOnly': True,
                          'writes': 0, 'reason': 'ORACLE_DISK_INVENTORY_UNVERIFIED'}))
        raise SystemExit(2)

if __name__ == '__main__':
    main()
