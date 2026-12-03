"""Bounded manual operation of the private A40 and its Oracle archives."""
import argparse
from datetime import datetime
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from oracle import DURATIONS, POD, public_key

ROOT = Path(__file__).resolve().parent
API = f'https://api.runpod.io/v2/pods/{POD}'


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(path='', payload=None):
    body = None if payload is None else json.dumps(payload).encode()
    headers = {'Authorization': 'Bearer ' + os.environ['RUNPOD_API_KEY'], 'Content-Type': 'application/json'}
    req = Request(API + path, data=body, headers=headers)
    try:
        with build_opener(NoRedirect()).open(req, timeout=25) as response:
            return json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f'RunPod API returned HTTP {exc.code}') from None
    except (URLError, TimeoutError):
        raise RuntimeError('RunPod API unavailable') from None


def check_pod(data, quote=False):
    if data['id'] != POD or data['name'] != 'worldifact-unreal-login-restore':
        raise ValueError('The expected Unreal pod was not found')
    if data.get('gpu', {}).get('id') != 'NVIDIA A40' or data['gpu'].get('count') != 1:
        raise ValueError('The expected single A40 is unavailable')
    if data['disk'] != 240 or (data.get('mounts') or {}).get('network'):
        raise ValueError('The storage configuration changed')
    if quote:
        cost = data.get('cost')
        if isinstance(cost, bool) or not isinstance(cost,(float,int)) or not math.isfinite(cost) or not 0 < cost <= .80:
            raise ValueError('The current RunPod compute quote exceeds USD 0.80/h or is unavailable')
    return data['status']


def until(target, timeout=120):
    end = time.monotonic() + timeout
    while True:
        data = request()
        if data.get('id') != POD:
            raise ValueError('The provider returned a different pod')
        if data['status'] == target:
            return data
        if data['status'] in {'TERMINATED','ERROR'} or time.monotonic() >= end:
            raise RuntimeError(f'The pod did not reach {target}')
        time.sleep(4)


class Oracle:
    def __init__(self, directory):
        host = os.environ['ORACLE_MAINTENANCE_HOST'].strip()
        if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}',host):
            raise ValueError('Invalid Oracle hostname')
        private = directory / 'identity'
        private.write_text(os.environ['ORACLE_MAINTENANCE_SSH_KEY'].rstrip() + '\n')
        private.chmod(0o600)
        known = directory / 'known_hosts'
        known.write_text(os.environ['ORACLE_MAINTENANCE_KNOWN_HOSTS'].rstrip() + '\n')
        self.command = ['ssh','-F','/dev/null','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes',
                        '-o','GlobalKnownHostsFile=/dev/null','-o',f'UserKnownHostsFile={known}',
                        '-o','ForwardAgent=no','-o','BatchMode=yes','-o','ConnectTimeout=12',
                        '-i',str(private),'-T',f'opc@{host}']

    def __call__(self, *args):
        remote = shlex.join(['python3','-',*map(str,args)])
        with (ROOT/'oracle.py').open('rb') as code:
            done = subprocess.run([*self.command,remote],stdin=code,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=90)
        if done.returncode:
            raise RuntimeError('Oracle declined the operation or its private archives are unavailable')
        return json.loads(done.stdout)


def stop():
    data = request()
    if data.get('id') != POD: raise RuntimeError('Pod identity mismatch')
    if data['status'] != 'EXITED':
        request('/action', {'action':'stop'})
        until('EXITED')


def start(oracle, minutes, project, run_id):
    pod = request()
    if check_pod(pod) == 'RUNNING':
        print('Existing session is running with its current deadline.')
        return
    if check_pod(pod, quote=True) != 'EXITED' or 'start' not in pod.get('actions',[]):
        raise RuntimeError('The pod is not available for a GPU start')
    lease = oracle('reserve','--request',run_id,'--minutes',minutes,'--project',project)
    owner = public_key(lease['key'])
    deadline = int(lease['deadline'])
    if check_pod(request(),quote=True) != 'EXITED':
        raise RuntimeError('Another session claimed the pod')
    oracle('claim','--request',run_id)
    try:
        request('/action', {'action':'start'})
        until('RUNNING',120)
        deadline_wait = time.monotonic() + 60
        while True:
            data = request()
            check_pod(data, quote=True)
            direct = data.get('ssh',{}).get('direct',{})
            if direct.get('host') and direct.get('port'): break
            if time.monotonic() >= deadline_wait:
                raise RuntimeError('Direct SSH endpoint did not become available')
            time.sleep(3)
        ip = ipaddress.ip_address(direct['host'])
        if not ip.is_global or direct.get('username') != 'root' or not 0 < int(direct['port']) < 65536:
            raise RuntimeError('Unusable SSH endpoint')
        code = (ROOT/'arm.sh').read_text()
        result = request('/exec',{'command':['bash','-c',code,'worldifact',POD,str(deadline),owner],'timeoutSeconds':20})
        if result.get('exitCode') != 0 or result.get('timedOut') or result.get('truncated'):
            raise RuntimeError('The pod watchdog or key enrollment failed')
        host_key = public_key(result['stdout'])
        oracle('restore','--request',run_id,'--project',project,'--host',str(ip),
               '--port',int(direct['port']),'--host-key',host_key)
        if os.environ.get('GITHUB_OUTPUT'):
            with open(os.environ['GITHUB_OUTPUT'],'a') as out: print(f'deadline={deadline}',file=out)
        print(f'Private Oracle restoration started. Automatic shutdown at {time.strftime("%Y-%m-%d %H:%M UTC",time.gmtime(deadline))}.')
    except BaseException:
        stop()
        raise


def owned_live(data, lease):
    if data.get('id') != POD or not lease.get('activeRequest'): return False
    if data['status'] == 'EXITED': return True
    try:
        started = datetime.fromisoformat(data['startedAt'].replace('Z','+00:00')).timestamp()
    except (KeyError, TypeError, ValueError):
        return False
    return lease['start'] - 15 <= started <= min(lease['deadline'],lease['start'] + 300)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['start','stop','status','guard'])
    parser.add_argument('--minutes',type=int,choices=DURATIONS,default=60)
    parser.add_argument('--project',choices=['microphone','coast'],default='coast')
    args=parser.parse_args()
    if os.environ.get('GITHUB_REPOSITORY','').lower() != 'teslaeco/worldifact' or os.environ.get('GITHUB_REF') != 'refs/heads/main':
        raise ValueError('A protected production dispatch on main is required')
    if os.environ.get('GITHUB_ACTOR','').lower() != 'teslaeco' or os.environ.get('GITHUB_EVENT_NAME') != 'workflow_dispatch':
        raise ValueError('Owner dispatch is required')
    run_id = os.environ['GITHUB_RUN_ID']
    if not re.fullmatch('[1-9][0-9]{0,21}',run_id): raise ValueError('Invalid workflow run')
    with tempfile.TemporaryDirectory() as tmp:
        oracle = Oracle(Path(tmp))
        if args.action == 'start':
            if os.environ.get('GITHUB_RUN_ATTEMPT') != '1': raise ValueError('Start requires a fresh dispatch')
            start(oracle,args.minutes,args.project,run_id)
        elif args.action == 'stop':
            lease = oracle('report')
            pod = request()
            if pod.get('id') != POD: raise ValueError('The expected pod was not found')
            if pod['status'] != 'EXITED' and not owned_live(pod,lease):
                raise RuntimeError('The active session belongs to another operation. Use its original stop control.')
            stop()
            if lease.get('activeRequest'): oracle('close','--request',lease['activeRequest'])
            print('Verified EXITED')
        elif args.action == 'guard':
            lease = oracle('report')
            if lease.get('activeRequest') == run_id and owned_live(request(),lease):
                stop()
                oracle('close','--request',run_id)
                print('Stopped the failed dispatch')
        else:
            pod = request()
            status = check_pod(pod)
            summary = oracle('report')
            print(json.dumps({'pod':POD,'state':status,'gpu':pod['gpu']['id'],'vCPU':pod['gpu'].get('vcpuCount'),
                              'quotedUsdPerHour':pod.get('cost'),'lease':summary}))


if __name__=='__main__':
    try: main()
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
