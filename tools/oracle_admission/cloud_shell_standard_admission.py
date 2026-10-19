"""Launch the reviewed STANDARD durable-admission successor from Oracle Cloud Shell.

Default is PLAN ONLY. Approved mode verifies an exact local Git commit, packages only
reviewed public Python files, uses the existing OCI identity and SSH key, and runs the
bounded installer on the existing froge-blender VM. No provider/model call is made.
"""
import argparse
import base64
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys

FILES = (
    'install_standard_admission.py',
    'standard_admission_patch.py',
    'standard_receipts.py',
    'activation_manifest.py',
    'read_only_probe.py',
)
LIMIT = 262144
OUTPUT_LIMIT = 32768


class LaunchError(RuntimeError):
    pass


def need(value, code):
    if not value:
        raise LaunchError(code)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def repo_root():
    root = Path(__file__).resolve().parents[2]
    need((root / '.git').exists(), 'NOT_REPOSITORY')
    return root


def exact_head(root, expected):
    need(isinstance(expected, str) and re.fullmatch(r'[a-f0-9]{40}', expected),
         'EXACT_SOURCE_COMMIT_REQUIRED')
    answer = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=root, stdin=subprocess.DEVNULL,
                            capture_output=True, text=True, timeout=10)
    need(answer.returncode == 0 and answer.stdout.strip() == expected, 'SOURCE_COMMIT_MISMATCH')


def package(root):
    values = {}
    folder = root / 'tools/oracle_admission'
    for name in FILES:
        path = folder / name
        need(path.is_file() and not path.is_symlink(), 'PACKAGE_FILE_MISSING')
        raw = path.read_bytes()
        need(0 < len(raw) <= LIMIT, 'PACKAGE_FILE_SIZE')
        compile(raw, name, 'exec')
        values[name] = {'sha256': digest(raw), 'data': base64.b64encode(raw).decode()}
    return base64.b64encode(json.dumps(values, sort_keys=True).encode()).decode()


def connection():
    home = Path.home()
    key = home / 'ssh-key-2026-09-06.key'
    need(key.is_file() and not any(p.is_symlink() for p in (key, *key.parents)),
         'ORIGINAL_SSH_KEY_REQUIRED')
    need(Path('/etc/oci/config').is_file(), 'EXISTING_CLOUD_SHELL_IDENTITY_REQUIRED')
    env = {**os.environ, 'OCI_CLI_CONFIG_FILE': '/etc/oci/config',
           'OCI_CLI_AUTH': 'instance_obo_user', 'OCI_CLI_PROFILE': 'eu-amsterdam-1'}

    def lookup(args):
        result = subprocess.run(['oci', '--region', 'eu-amsterdam-1'] + args, env=env,
                                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        need(result.returncode == 0 and len(result.stdout) <= 65536, 'OCI_LOOKUP_FAILED')
        value = json.loads(result.stdout)
        need(isinstance(value, list) and len(value) == 1 and isinstance(value[0], str),
             'EXACT_VM_REQUIRED')
        return value[0]

    instance = lookup([
        'search', 'resource', 'structured-search',
        '--query-text', "query instance resources where displayName = 'froge-blender' && lifeCycleState = 'RUNNING'",
        '--query', 'data.items[].identifier', '--output', 'json'])
    need(re.fullmatch(r'ocid1\.instance\.[A-Za-z0-9._-]+', instance), 'INVALID_VM_ID')
    address = lookup([
        'compute', 'instance', 'list-vnics', '--instance-id', instance, '--all',
        '--query', 'data[]."public-ip"', '--output', 'json'])
    ip = ipaddress.ip_address(address)
    need(ip.is_global and not ip.is_multicast and '%' not in address, 'INVALID_VM_ADDRESS')

    return [
        'ssh', '-F', '/dev/null', '-T', '-i', str(key),
        '-o', 'IdentitiesOnly=yes', '-o', 'StrictHostKeyChecking=yes',
        '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=20',
        '-o', 'ServerAliveInterval=10', '-o', 'ServerAliveCountMax=2',
        'opc@' + address, 'PYTHONDONTWRITEBYTECODE=1 python3 -B -',
    ]


REMOTE = r"""
import base64, hashlib, json, os, pathlib, subprocess, sys, tempfile
failed={'phase':'LAUNCH_UNCONFIRMED','paid_generation_requested':False,
        'job_rows_changed':False,'provider_limits_changed':False}
try:
    payload=json.loads(base64.b64decode(PAYLOAD,validate=True))
    if not isinstance(payload,dict) or set(payload)!=set(FILES): raise ValueError('package')
    root=pathlib.Path.home()/'.local/state/worldifact-astra-guard'
    if any(p.is_symlink() for p in (root,*root.parents)): raise ValueError('path')
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    folder=pathlib.Path(tempfile.mkdtemp(prefix='standard-admission-successor-',dir=root))
    for name in FILES:
        item=payload[name]
        raw=base64.b64decode(item['data'],validate=True)
        if hashlib.sha256(raw).hexdigest()!=item['sha256']: raise ValueError('hash')
        compile(raw,name,'exec')
        fd=os.open(folder/name,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'wb') as out:
            out.write(raw); out.flush(); os.fsync(out.fileno())
    process=subprocess.run(
        [sys.executable,'-B',str(folder/'install_standard_admission.py'),'--approve-service-restart'],
        cwd=folder,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=240)
    raw=process.stdout[-32768:]
    lines=raw.decode('utf-8','strict').splitlines()
    value=json.loads(lines[-1])
    allowed={'PLAN_ONLY','INSTALLED_AND_LOCALLY_VERIFIED','ALREADY_INSTALLED_AND_VERIFIED','STOPPED_OR_ROLLED_BACK'}
    if not isinstance(value,dict) or value.get('phase') not in allowed or value.get('paid_generation_requested') is not False:
        raise ValueError('result')
    print(json.dumps(value,sort_keys=True))
    raise SystemExit(process.returncode)
except (Exception, KeyboardInterrupt):
    print(json.dumps(failed,sort_keys=True))
    raise SystemExit(1)
"""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--source-commit')
    parser.add_argument('--approve-service-maintenance', action='store_true')
    args = parser.parse_args(argv)
    if not args.approve_service_maintenance:
        print('PLAN ONLY. No OCI/SSH connection, service restart, database write or paid generation.')
        return

    root = repo_root()
    exact_head(root, args.source_commit)
    payload = package(root)
    program = 'FILES=' + repr(FILES) + '\nPAYLOAD=' + repr(payload) + '\n' + REMOTE
    reply = subprocess.run(connection(), input=program, text=True, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, timeout=300)
    need(len(reply.stdout.encode()) <= OUTPUT_LIMIT, 'REMOTE_OUTPUT_INVALID')
    try:
        value = json.loads(reply.stdout)
    except Exception:
        raise LaunchError('REMOTE_RESULT_UNCONFIRMED') from None
    print(json.dumps(value, sort_keys=True))
    if reply.returncode != 0:
        raise SystemExit(1)


if __name__ == '__main__':
    try:
        main()
    except SystemExit:
        raise
    except (Exception, KeyboardInterrupt):
        print('STOP: STANDARD admission upgrade is unconfirmed; do not start a paid generation.',
              file=sys.stderr)
        raise SystemExit(1)
