"""Private Oracle lease ledger and cold-restore launcher for one owner GPU."""
import argparse
import base64
import fcntl
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import subprocess
import shlex
import sys
import time

POD = 'rivlq09il68ufe'
ARCHIVE = Path.home() / 'worldifact-12w1/oracle-archive/epic-linux-preview-20261202'
IDENTITY = Path.home() / '.config/worldifact/runpod-first-inference-20261118/id_ed25519'
ENGINE = ARCHIVE / 'engines/5.8.4'
LAUNCHER = ARCHIVE / 'cbg4qqz83e85rw'
USD_LIMIT_CENTS = 1000
# Covers the two manually managed GPU sessions through their latest approved cutoff.
EARLIER_RESERVED_CENTS = 325
MAX_RATE_CENTS = 84  # GPU <= 0.80 USD/h plus 240 GB ephemeral storage.
DURATIONS = (30, 60, 120, 180)


def reserve(folder, request, minutes, now):
    """Conservatively charge the full lease, plus a ten-minute shutdown margin."""
    if not re.fullmatch(r'[1-9][0-9]{0,21}', request) or minutes not in DURATIONS:
        raise ValueError('Invalid lease request')
    def change(ledger):
        if request in ledger:
            raise ValueError('This workflow run already reserved a lease')
        if any(not row.get('closed') and row['deadline'] > now for row in ledger.values()):
            raise ValueError('A lease is already reserved for this pod')
        cents = math.ceil((minutes + 10) * MAX_RATE_CENTS / 60)
        used = EARLIER_RESERVED_CENTS + sum(row['cents'] for row in ledger.values())
        if used + cents > USD_LIMIT_CENTS:
            raise ValueError('The cumulative USD 10 allocation is exhausted')
        deadline = now + minutes * 60
        ledger[request] = {'cents': cents, 'start': now, 'deadline': deadline, 'claimed': False}
        return deadline
    return update_ledger(folder, change)


def update_ledger(folder, change):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (folder / 'lease.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = folder / 'lease.json'
        ledger = json.loads(path.read_text()) if path.exists() else {}
        result = change(ledger)
        temporary = path.with_suffix('.new')
        with temporary.open('w') as out:
            json.dump(ledger, out, sort_keys=True)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temporary, path)
        return result


def latest_lease(ledger):
    return max(ledger, key=lambda k: ledger[k]['start'], default=None)


def change_lease(folder, request, action):
    def change(ledger):
        if latest_lease(ledger) != request:
            raise ValueError('A different dispatch owns the pod')
        entry = ledger[request]
        if action == 'claim':
            if entry.get('closed') or entry.get('claimed') or entry['deadline'] <= time.time():
                raise ValueError('The lease cannot be claimed')
            entry['claimed'] = True
        else:
            # Reservations intentionally do not refund projected spend.
            entry['closed'] = True
    update_ledger(folder, change)
    return {'success': True}


def report(folder):
    path = folder / 'lease.json'
    ledger = json.loads(path.read_text()) if path.exists() else {}
    latest = latest_lease(ledger)
    entry = ledger.get(latest,{})
    active = latest if entry.get('claimed') and not entry.get('closed') else None
    return {'reservedCents':EARLIER_RESERVED_CENTS + sum(x['cents'] for x in ledger.values()),
            'activeRequest':active,'start':entry.get('start'),'deadline':entry.get('deadline'),
            'ready':bool(active and entry['deadline'] > time.time() and (folder/active/'ready').exists())}


def public_key(value):
    pieces = value.strip().split()
    if len(pieces) < 2 or pieces[0] != 'ssh-ed25519':
        raise ValueError('An Ed25519 public key is required')
    payload = base64.b64decode(pieces[1], validate=True)
    if len(payload) != 51 or payload[:19] != b'\0\0\0\x0bssh-ed25519\0\0\0\x20':
        raise ValueError('Invalid Ed25519 key')
    return ' '.join(pieces[:2])


def require_archive(project):
    zipfile = ENGINE / 'Linux_Unreal_Engine_5.8.4.zip'
    if not zipfile.is_file() or zipfile.stat().st_size != 39819212076:
        raise ValueError('The complete Oracle editor archive is unavailable')
    for file in [ARCHIVE / 'EpicGamesLauncher-x86_64.deb', LAUNCHER / 'installed/installed-native-launcher.tar.gz',
                 LAUNCHER / 'viewer/viewer-edge-final.tar.gz', LAUNCHER / 'resume-epic-linux.sh',
                 ENGINE / 'restore-engine.sh', ENGINE / f'projects/{project}.tar.gz', ENGINE / f'projects/{project}.sha256']:
        if not file.is_file(): raise ValueError('The desktop or project archive is incomplete')


def configure_session(folder, owner_key, host, port):
    ip = ipaddress.ip_address(host)
    if not ip.is_global or not 0 < port < 65536: raise ValueError('Invalid RunPod SSH endpoint')
    key = public_key(owner_key)
    alias = 'worldifact-unreal'
    (folder / 'known_hosts').write_text(f'{alias} {key}\n')
    cfg = folder / 'ssh-config'
    cfg.write_text(f'Host {alias}\n HostName {ip}\n Port {port}\n User root\n IdentityFile {IDENTITY}\n'
                   f' HostKeyAlias {alias}\n UserKnownHostsFile {folder}/known_hosts\n GlobalKnownHostsFile /dev/null\n'
                   ' StrictHostKeyChecking yes\n IdentitiesOnly yes\n ForwardAgent no\n BatchMode yes\n ConnectTimeout 12\n')
    return cfg, alias


def restore(folder, args):
    ledger = json.loads((folder/'lease.json').read_text())
    if report(folder)['activeRequest'] != args.request or ledger[args.request]['deadline'] <= time.time():
        raise ValueError('The restore has no active lease')
    require_archive(args.project)
    session = folder / args.request
    session.mkdir(mode=0o700)  # Duplicate requests cannot replace a running session.
    cfg, alias = configure_session(session, args.host_key, args.host, args.port)
    launcher = [str(LAUNCHER/'resume-epic-linux.sh'),str(ARCHIVE/'EpicGamesLauncher-x86_64.deb'),
                str(LAUNCHER/'installed/installed-native-launcher.tar.gz'),str(cfg),alias,POD,str(LAUNCHER/'viewer/viewer-edge-final.tar.gz')]
    engine = [str(ENGINE/'restore-engine.sh'),str(cfg),alias,POD,args.project]
    # All arguments are fixed, validated identifiers or strictly quoted filesystem paths.
    deps = ['ssh','-F',str(cfg),alias,'command -v rsync >/dev/null || (apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq rsync)']
    script = '\n'.join(['set -eu', shlex.join(launcher), shlex.join(deps), shlex.join(engine),
                        'touch -- ' + shlex.quote(str(session/'ready'))])
    with (session/'restore.log').open('w') as log:
        subprocess.Popen(['bash','-c',script], stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                         start_new_session=True, close_fds=True)
    print(json.dumps({'restoreStarted':True}))


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('action', choices=('reserve','claim','close','restore','report'))
    parser.add_argument('--request', default=''); parser.add_argument('--minutes', type=int, default=60)
    parser.add_argument('--project', choices=('coast','microphone'), default='coast'); parser.add_argument('--host')
    parser.add_argument('--port', type=int); parser.add_argument('--host-key'); args=parser.parse_args()
    os.umask(0o077);folder=ARCHIVE/'runtime-leases-10usd'
    if args.action=='reserve':
        require_archive(args.project); deadline=reserve(folder,args.request,args.minutes,int(time.time()))
        print(json.dumps({'deadline':deadline,'key':public_key(IDENTITY.with_suffix('.pub').read_text())}))
    elif args.action=='restore': restore(folder,args)
    elif args.action in ('claim','close'):
        print(json.dumps(change_lease(folder, args.request, args.action)))
    else:
        print(json.dumps(report(folder)))


if __name__=='__main__': main()
