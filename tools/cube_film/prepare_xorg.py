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
import tarfile
import tempfile
import threading


def checked(args, *, timeout=60, stdout=None):
    try:
        return subprocess.run(
            args, check=True, timeout=timeout, text=True,
            stdout=stdout if stdout is not None else subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        print(f'CUBE_FILM_COMMAND_FAILED executable={Path(args[0]).name}', file=sys.stderr, flush=True)
        for label, captured in (('stdout', error.stdout), ('stderr', error.stderr)):
            if captured:
                if isinstance(captured, bytes):
                    captured = captured.decode('utf-8', errors='replace')
                print(f'CUBE_FILM_COMMAND_{label.upper()}\n{captured[-65536:]}', file=sys.stderr, flush=True)
        raise


def extract_xorg_modules(archive, output, names, *, timeout=90):
    """Read selected regular files without restoring vendor archive ownership.

    NVIDIA's Makeself wrapper runs tar as root with archived ownership and hides
    tar errors before sending itself SIGTERM. Container filesystems can reject
    those ownership changes. The caller verifies the vendor checksums first;
    here we decode its payload and write only the two named user-space modules.
    """
    with archive.open('rb') as package:
        header = package.read(8192)
        matches = re.findall(rb'^skip=([0-9]+)\r?$', header, re.MULTILINE)
        if len(matches) != 1 or not 2 <= int(matches[0]) <= 20000:
            raise RuntimeError('NVIDIA_ARCHIVE_PAYLOAD_HEADER_REFUSED')
        package.seek(0)
        for _ in range(int(matches[0]) - 1):
            line = package.readline(65537)
            if not line.endswith(b'\n') or package.tell() > 4 * 1024 * 1024:
                raise RuntimeError('NVIDIA_ARCHIVE_PAYLOAD_OFFSET_REFUSED')
        offset = package.tell()
        magic = package.read(6)
    if magic.startswith(b'\x28\xb5\x2f\xfd'):
        command = ['zstd', '-d', '-c']
    elif magic.startswith(b'\x1f\x8b'):
        command = ['gzip', '-d', '-c']
    elif magic == b'\xfd7zXZ\x00':
        command = ['xz', '-d', '-c']
    else:
        raise RuntimeError('NVIDIA_ARCHIVE_COMPRESSION_REFUSED')

    output.mkdir(mode=0o700)
    found = {}
    expired = threading.Event()
    # Unbuffered input makes the descriptor inherited by the decoder start at
    # exactly offset, without a Python read-ahead buffer changing its position.
    with archive.open('rb', buffering=0) as payload, tempfile.TemporaryFile() as errors:
        payload.seek(offset)
        decoder = subprocess.Popen(command, stdin=payload, stdout=subprocess.PIPE, stderr=errors)

        def stop_decoder():
            expired.set()
            decoder.kill()

        timer = threading.Timer(timeout, stop_decoder)
        timer.daemon = True
        timer.start()
        try:
            with tarfile.open(fileobj=decoder.stdout, mode='r|') as members:
                for member in members:
                    name = member.name.rsplit('/', 1)[-1]
                    if name not in names:
                        continue
                    if name in found or not member.isfile() or not 4 <= member.size <= 128 * 1024 * 1024:
                        raise RuntimeError('NVIDIA_XORG_ARCHIVE_MEMBER_REFUSED')
                    target = output / name
                    with members.extractfile(member) as source, target.open('xb') as destination:
                        shutil.copyfileobj(source, destination, length=1024 * 1024)
                    with target.open('rb') as module:
                        if target.stat().st_size != member.size or module.read(4) != b'\x7fELF':
                            raise RuntimeError('NVIDIA_XORG_MODULE_FORMAT_REFUSED')
                    found[name] = target
            # tar may stop before decoder EOF; drain so the decoder can verify
            # its full stream and exit, and so no pipe backpressure can hang it.
            while decoder.stdout.read(1024 * 1024):
                pass
            returncode = decoder.wait()
            if expired.is_set():
                raise subprocess.TimeoutExpired(command, timeout)
            if returncode != 0:
                raise subprocess.CalledProcessError(returncode, command)
            if len(found) != len(names):
                raise RuntimeError('MATCHING_NVIDIA_XORG_MODULE_NOT_FOUND')
        except Exception as error:
            if expired.is_set() and not isinstance(error, subprocess.TimeoutExpired):
                raise subprocess.TimeoutExpired(command, timeout) from error
            raise
        finally:
            timer.cancel()
            if decoder.poll() is None:
                decoder.kill()
            decoder.wait()
            decoder.stdout.close()
            errors.seek(0)
            captured = errors.read(65536).decode('utf-8', errors='replace')
            if captured:
                print(f'CUBE_FILM_DECODER_STDERR\n{captured}', file=sys.stderr, flush=True)
    print(f'CUBE_FILM_NVIDIA_EXTRACTED modules={len(found)} compression={command[0]}', flush=True)
    return found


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
        found = extract_xorg_modules(archive, extracted, names, timeout=90)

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
