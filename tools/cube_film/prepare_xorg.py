#!/usr/bin/env python3
"""Prepare task-local Xorg modules without installing or changing host drivers."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


def checked(args, *, timeout=60, stdout=None):
    return subprocess.run(
        args, check=True, timeout=timeout, text=True,
        stdout=stdout if stdout is not None else subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def main():
    runtime = Path(sys.argv[1]).resolve()
    template = Path(sys.argv[2]).resolve()
    if runtime != Path('/workspace/cube-film'):
        raise RuntimeError('RUNTIME_PATH_REFUSED')
    modules = runtime / 'xorg-modules'
    modules.mkdir(mode=0o700, exist_ok=True)
    query = checked([
        'nvidia-smi', '--query-gpu=pci.bus_id,driver_version,name',
        '--format=csv,noheader,nounits',
    ]).stdout.strip().splitlines()
    if len(query) != 1:
        raise RuntimeError('EXACTLY_ONE_ASSIGNED_GPU_REQUIRED')
    pci, driver, gpu = [part.strip() for part in query[0].split(',', 2)]
    match = re.fullmatch(r'([0-9a-fA-F]{4,8}):([0-9a-fA-F]{2}):([0-9a-fA-F]{2})\.([0-7])', pci)
    if not match or not re.fullmatch(r'\d{3}\.\d{1,3}(?:\.\d{1,3})?', driver):
        raise RuntimeError('GPU_IDENTITY_FORMAT_REFUSED')
    domain, bus, slot, function = [int(value, 16) for value in match.groups()]
    # Xorg's PCI BusID uses decimal bus and slot, unlike nvidia-smi's hex output.
    bus_id = f'PCI:{bus}@{domain}:{slot}:{function}' if domain else f'PCI:{bus}:{slot}:{function}'

    names = ('nvidia_drv.so', f'libglxserver_nvidia.so.{driver}')
    search_roots = ('/usr/lib', '/usr/lib64', '/lib', '/lib64', '/usr/local/nvidia')
    found = {}
    for root in search_roots:
        if len(found) == len(names) or not Path(root).exists():
            continue
        for folder, _subfolders, files in os.walk(root):
            for name in names:
                candidate = Path(folder) / name
                if name not in found and name in files and candidate.is_file():
                    found[name] = candidate.resolve()
            if len(found) == len(names):
                break

    fallback_hash = None
    if len(found) != len(names):
        # Some Runpod hosts have older NVIDIA container-toolkit versions which
        # mount graphics libraries but omit the Xorg modules. The exact installed
        # driver archive is extracted only; its installer is never run.
        archive = runtime / f'NVIDIA-Linux-x86_64-{driver}.run'
        url = f'https://download.nvidia.com/XFree86/Linux-x86_64/{driver}/{archive.name}'
        checked([
            'curl', '--fail', '--silent', '--show-error', '--location',
            '--proto', '=https', '--proto-redir', '=https', '--connect-timeout', '20',
            '--max-time', '180', '--output', str(archive), url,
        ], timeout=190)
        fallback_hash = hashlib.file_digest(archive.open('rb'), 'sha256').hexdigest()
        checked(['sh', str(archive), '--check'], timeout=90)
        extracted = runtime / f'nvidia-extracted-{driver}'
        if extracted.exists():
            raise RuntimeError('NVIDIA_EXTRACT_DIRECTORY_ALREADY_EXISTS')
        checked([
            'sh', str(archive), '--extract-only', '--target', str(extracted),
        ], timeout=90)
        for name in names:
            matches = list(extracted.rglob(name))
            if len(matches) != 1 or not matches[0].is_file():
                raise RuntimeError('MATCHING_NVIDIA_XORG_MODULE_NOT_FOUND')
            found[name] = matches[0].resolve()

    receipts = []
    for name in names:
        target = modules / name
        if target.exists():
            raise RuntimeError('NVIDIA_TASK_MODULE_ALREADY_EXISTS')
        # Copy only these two user-space modules into the isolated runtime path.
        shutil.copy2(found[name], target)
        receipts.append({
            'name': name,
            'sha256': hashlib.file_digest(target.open('rb'), 'sha256').hexdigest(),
        })
    (modules / 'libglxserver_nvidia.so').symlink_to(f'libglxserver_nvidia.so.{driver}')
    config = template.read_text().replace('@GPU_BUS_ID@', bus_id).replace('@TASK_MODULE_PATH@', str(modules))
    if '@GPU_' in config or '@TASK_' in config:
        raise RuntimeError('XORG_TEMPLATE_PLACEHOLDER_REMAINS')
    (runtime / 'xorg.conf').write_text(config)
    (runtime / 'recordings' / 'nvidia-runtime.json').write_text(json.dumps({
        'gpu': gpu,
        'driverVersion': driver,
        'pciBusId': pci,
        'xorgBusId': bus_id,
        'xorgModules': receipts,
        'exactDriverArchiveSha256': fallback_hash,
        'kernelDriverInstalled': False,
        'physicalDisplayModesetting': False,
    }, indent=2) + '\n')
    print(f'NVIDIA_XORG_MODULES_READY gpu={gpu} driver={driver}', flush=True)


if __name__ == '__main__':
    main()
