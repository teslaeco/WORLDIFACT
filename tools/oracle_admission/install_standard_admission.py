"""Install the reviewed durable STANDARD-admission successor on the exact live Oracle runtime.

No AI/provider request, account mutation, point settlement or provider-budget change.
The installer accepts only the exact reviewed durable-admission predecessor, requires
an idle queue and empty admission inbox, backs up first, changes only server.py and
durable_admission.py, restarts only froge-worker.service, verifies authenticated
local health, writes a chained successor receipt, and rolls back on failure.
"""
import argparse
import hashlib
import json
import os
import platform
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import activation_manifest
import standard_admission_patch

WORKER = 'froge-worker.service'
TUNNEL = 'froge-tunnel.service'
STANDARD_RECEIPT = '.worldifact-durable-standard-admission-runtime.json'
PREDECESSOR_RECEIPT = activation_manifest.RECEIPT
MODEL_RECEIPT = activation_manifest.MODEL_RECEIPT
CONSTRUCTION_RECEIPT = '.worldifact-standard-construction.json'
STANDARD_REVISION = standard_admission_patch.STANDARD_REVISION
BEFORE = standard_admission_patch.BEFORE


class InstallError(RuntimeError):
    pass


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def regular(path, maximum=2 * 1024 * 1024):
    path = Path(path).absolute()
    if any(p.is_symlink() for p in (path, *path.parents)) or not path.is_file():
        raise InstallError('unsafe_or_missing_file')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= maximum:
            raise InstallError('unexpected_file')
        raw = stream.read(maximum + 1)
        if len(raw) != info.st_size:
            raise InstallError('concurrent_file_change')
        return raw


def command(args, timeout=45):
    answer = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, timeout=timeout)
    if answer.returncode:
        raise InstallError('service_command_failed')
    return answer.stdout.strip()


def service_state(name):
    return command(['systemctl', '--user', 'show', name, '--property=ActiveState', '--value'])


def atomic_write(path, raw, mode=0o600):
    path = Path(path)
    if any(p.is_symlink() for p in (path.parent, *path.parent.parents)) or path.is_symlink():
        raise InstallError('unsafe_target')
    fd, pending = tempfile.mkstemp(prefix='.worldifact-standard-admission-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as output:
            os.fchmod(output.fileno(), mode)
            output.write(raw)
            output.flush()
            os.fsync(output.fileno())
        os.replace(pending, path)
        directory = os.open(str(path.parent), os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(pending):
            os.unlink(pending)


def db_count(path, query):
    path = Path(path)
    if any(p.is_symlink() for p in (path, *path.parents)) or not path.is_file():
        raise InstallError('database_unavailable')
    db = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=5)
    try:
        db.execute('PRAGMA query_only=ON')
        return int(db.execute(query).fetchone()[0])
    finally:
        db.close()


def idle(source):
    active = db_count(source / 'state/jobs.sqlite',
                      "SELECT COUNT(*) FROM jobs WHERE state NOT IN ('succeeded','failed','cancelled')")
    if active:
        raise InstallError('runtime_not_idle')
    admissions_path = source / 'state/admissions.sqlite'
    jobs_path = source / 'state/jobs.sqlite'
    admissions = sqlite3.connect(admissions_path.as_uri() + '?mode=ro', uri=True, timeout=5)
    jobs = sqlite3.connect(jobs_path.as_uri() + '?mode=ro', uri=True, timeout=5)
    try:
        admissions.execute('PRAGMA query_only=ON')
        jobs.execute('PRAGMA query_only=ON')
        rows = admissions.execute('SELECT id,phase FROM admissions LIMIT 10001').fetchall()
        if len(rows) > 10000:
            raise InstallError('admission_history_limit')
        for job_id, phase in rows:
            if phase == 'blocked':
                continue
            prior = jobs.execute('SELECT state FROM jobs WHERE id=?', (job_id,)).fetchone()
            if phase != 'queued' or prior is None or prior[0] not in ('succeeded','failed','cancelled'):
                raise InstallError('pending_admission')
    finally:
        admissions.close()
        jobs.close()


def model_receipt(source, expected_server_sha):
    raw = regular(source / MODEL_RECEIPT, 65536)
    try:
        proof = json.loads(raw)
    except Exception:
        raise InstallError('model_receipt_invalid') from None
    sha = proof.get('sha256')
    expected = {
        'server.py': expected_server_sha,
        'codex_runner.py': BEFORE['codex_runner.py'],
        'studio_execution.py': BEFORE['studio_execution.py'],
    }
    if (not isinstance(proof, dict) or proof.get('revision') != 'studio-execution-v1'
            or sha != expected or proof.get('offline_model_pipeline') is not True
            or proof.get('models') != ['astra', 'sol', 'luna']
            or proof.get('modes') != ['standard', 'fast']):
        raise InstallError('model_receipt_mismatch')
    construction = regular(source / CONSTRUCTION_RECEIPT, 65536)
    if proof.get('construction_receipt_sha256') != digest(construction):
        raise InstallError('model_receipt_construction_mismatch')
    return raw, proof


def rebound_model_receipt(source, original_raw, original_proof, changed_server):
    if digest(original_raw) != digest(regular(source / MODEL_RECEIPT, 65536)):
        raise InstallError('model_receipt_changed_during_upgrade')
    value = dict(original_proof)
    value['sha256'] = dict(original_proof['sha256'])
    value['sha256']['server.py'] = digest(changed_server)
    value['standardAdmissionSuccessor'] = {
        'revision': STANDARD_REVISION,
        'predecessorReceiptSha256': digest(original_raw),
        'serverBeforeSha256': BEFORE['server.py'],
        'serverAfterSha256': digest(changed_server),
        'providerCalls': 0,
        'jobRowsChanged': False,
        'providerLimitsChanged': False,
    }
    return (json.dumps(value, sort_keys=True, indent=2) + '\n').encode()


def predecessor_receipt(source):
    raw = regular(source / PREDECESSOR_RECEIPT, 65536)
    try:
        proof = json.loads(raw)
    except Exception:
        raise InstallError('predecessor_receipt_invalid') from None
    if (not isinstance(proof, dict) or proof.get('revision') != activation_manifest.REVISION
            or proof.get('sha256') != BEFORE):
        raise InstallError('predecessor_receipt_mismatch')
    refs = proof.get('receipt_sha256')
    if not isinstance(refs, dict) or not refs:
        raise InstallError('predecessor_receipt_chain_missing')
    for name, expected in refs.items():
        if (not isinstance(name, str) or name.startswith('/') or '..' in Path(name).parts
                or not isinstance(expected, str) or len(expected) != 64):
            raise InstallError('predecessor_receipt_chain_invalid')
        if digest(regular(source / name, 65536)) != expected:
            raise InstallError('predecessor_receipt_chain_mismatch')
    return raw


def source_manifest(source):
    values = {name: regular(source / name) for name in BEFORE}
    hashes = {name: digest(raw) for name, raw in values.items()}
    if hashes != BEFORE:
        raise InstallError('installed_source_not_exact_predecessor')
    return values


def worker_token(source):
    try:
        value = json.loads(regular(source / 'state/config.json', 16384))
    except Exception:
        raise InstallError('worker_config_invalid') from None
    value = value.get('token')
    if not isinstance(value, str) or not 20 <= len(value) <= 256:
        raise InstallError('worker_token_invalid')
    return value


def health(source, expect_standard):
    deadline = time.monotonic() + 45
    last = 'health_unavailable'
    while time.monotonic() < deadline:
        try:
            request = urllib.request.Request(
                'http://127.0.0.1:8765/v1/health',
                headers={'Authorization': 'Bearer ' + worker_token(source), 'Accept': 'application/json'})
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(request, timeout=5) as response:
                if response.status != 200:
                    last = 'health_http_failed'
                else:
                    body = json.loads(response.read(32768))
                    if body.get('ready') is not True or body.get('studioAdmissionRevision') != activation_manifest.REVISION:
                        last = 'durable_health_unverified'
                    elif expect_standard and body.get('studioStandardAdmissionRevision') != STANDARD_REVISION:
                        last = 'standard_health_unverified'
                    elif not expect_standard and body.get('studioStandardAdmissionRevision') is not None:
                        last = 'unexpected_standard_health'
                    else:
                        return {
                            'ready': True,
                            'studioAdmissionRevision': activation_manifest.REVISION,
                            'studioStandardAdmissionRevision': body.get('studioStandardAdmissionRevision'),
                            'connectorVersion': body.get('connectorVersion'),
                        }
        except Exception:
            last = 'health_unavailable'
        time.sleep(1)
    raise InstallError(last)


def successor_receipt(predecessor_raw, before, after, model_before_raw, model_after_raw):
    full = dict(BEFORE)
    full.update({name: digest(raw) for name, raw in after.items()})
    return (json.dumps({
        'revision': STANDARD_REVISION,
        'predecessorRevision': activation_manifest.REVISION,
        'predecessorReceiptSha256': digest(predecessor_raw),
        'beforeSha256': {name: digest(raw) for name, raw in before.items()},
        'afterSha256': {name: digest(raw) for name, raw in after.items()},
        'sourceManifestSha256': full,
        'paidGenerationRequested': False,
        'jobRowsChanged': False,
        'providerLimitsChanged': False,
        'modelReceiptBeforeSha256': digest(model_before_raw),
        'modelReceiptAfterSha256': digest(model_after_raw),
        'createdAt': int(time.time() * 1000),
    }, sort_keys=True, indent=2) + '\n').encode()


def installed_successor(source):
    receipt = source / STANDARD_RECEIPT
    if not receipt.is_file():
        return None
    try:
        value = json.loads(regular(receipt, 65536))
    except Exception:
        raise InstallError('standard_receipt_invalid') from None
    if (value.get('revision') != STANDARD_REVISION
            or value.get('paidGenerationRequested') is not False
            or value.get('jobRowsChanged') is not False
            or value.get('providerLimitsChanged') is not False):
        raise InstallError('standard_receipt_invalid')
    manifest = value.get('sourceManifestSha256')
    if not isinstance(manifest, dict) or set(manifest) != set(BEFORE):
        raise InstallError('standard_receipt_manifest_invalid')
    actual = {name: digest(regular(source / name)) for name in manifest}
    if actual != manifest:
        raise InstallError('standard_receipt_source_mismatch')
    return value


def install(source):
    source = Path(source).resolve()
    expected = Path.home() / 'froge-connector'
    if os.getuid() == 0 or platform.machine() != 'aarch64' or sys.version_info < (3, 9):
        raise InstallError('wrong_runtime_user_or_platform')
    if source != expected or source.is_symlink():
        raise InstallError('unexpected_worker_directory')
    if service_state(WORKER) != 'active' or service_state(TUNNEL) != 'active':
        raise InstallError('services_not_active')
    if command(['systemctl', '--user', 'show', WORKER, '--property=WorkingDirectory', '--value']) != str(source):
        raise InstallError('worker_directory_mismatch')

    existing = installed_successor(source)
    if existing is not None:
        idle(source)
        verified = health(source, True)
        return {'phase': 'ALREADY_INSTALLED_AND_VERIFIED', 'revision': STANDARD_REVISION,
                'paid_generation_requested': False, 'job_rows_changed': False,
                'provider_limits_changed': False, **verified}

    idle(source)
    originals = source_manifest(source)
    predecessor = predecessor_receipt(source)
    model_raw, model_proof = model_receipt(source, BEFORE['server.py'])
    changed = standard_admission_patch.build(originals)
    if set(changed) != {'server.py', 'durable_admission.py'}:
        raise InstallError('unexpected_patch_set')
    for name, raw in changed.items():
        compile(raw, name, 'exec')
    if all(changed[name] == originals[name] for name in changed):
        raise InstallError('empty_patch')

    backup = source / 'state/code-backups' / ('standard-admission-v1-' + str(time.time_ns()))
    if backup.exists() or backup.is_symlink():
        raise InstallError('backup_collision')
    backup.mkdir(parents=True, mode=0o700)
    os.chmod(backup, 0o700)
    for name in ('server.py', 'durable_admission.py'):
        (backup / name).write_bytes(originals[name])
        os.chmod(backup / name, 0o600)
    (backup / MODEL_RECEIPT).write_bytes(model_raw)
    os.chmod(backup / MODEL_RECEIPT, 0o600)
    (backup / 'predecessor-receipt.json').write_bytes(predecessor)
    os.chmod(backup / 'predecessor-receipt.json', 0o600)
    (backup / 'manifest.json').write_text(json.dumps({
        'revision': STANDARD_REVISION,
        'before': {n: digest(originals[n]) for n in changed},
        'after': {n: digest(changed[n]) for n in changed},
        'paid_generation_requested': False,
    }, sort_keys=True, indent=2) + '\n')
    os.chmod(backup / 'manifest.json', 0o600)

    modes = {name: stat.S_IMODE((source / name).stat().st_mode) for name in changed}
    model_mode = stat.S_IMODE((source / MODEL_RECEIPT).stat().st_mode)
    rebound_model = rebound_model_receipt(source, model_raw, model_proof, changed['server.py'])
    stopped = False
    receipt_path = source / STANDARD_RECEIPT
    try:
        idle(source)
        command(['systemctl', '--user', 'stop', WORKER])
        stopped = True
        idle(source)
        for name in ('durable_admission.py', 'server.py'):
            atomic_write(source / name, changed[name], modes[name])
        atomic_write(source / MODEL_RECEIPT, rebound_model, model_mode)
        model_receipt(source, digest(changed['server.py']))
        command(['systemctl', '--user', 'start', WORKER], timeout=60)
        stopped = False
        verified = health(source, True)
        receipt = successor_receipt(predecessor, {n: originals[n] for n in changed}, changed, model_raw, rebound_model)
        atomic_write(receipt_path, receipt, 0o600)
        if installed_successor(source) is None:
            raise InstallError('standard_receipt_not_verified')
        idle(source)
        return {'phase': 'INSTALLED_AND_LOCALLY_VERIFIED', 'revision': STANDARD_REVISION,
                'backup': str(backup), 'paid_generation_requested': False,
                'job_rows_changed': False, 'provider_limits_changed': False, **verified}
    except BaseException as error:
        try:
            if not stopped:
                subprocess.run(['systemctl', '--user', 'stop', WORKER],
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=30)
            if receipt_path.exists() and not receipt_path.is_symlink():
                receipt_path.unlink()
            for name in ('durable_admission.py', 'server.py'):
                atomic_write(source / name, originals[name], modes[name])
            atomic_write(source / MODEL_RECEIPT, model_raw, model_mode)
            command(['systemctl', '--user', 'start', WORKER], timeout=60)
            source_manifest(source)
            health(source, False)
        except BaseException:
            raise InstallError('upgrade_failed_and_rollback_unverified') from None
        code = str(error) if isinstance(error, InstallError) else 'unconfirmed'
        raise InstallError('upgrade_rolled_back_' + code) from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--approve-service-restart', action='store_true')
    args = parser.parse_args(argv)
    if not args.approve_service_restart:
        print(json.dumps({'phase': 'PLAN_ONLY', 'revision': STANDARD_REVISION,
                          'paid_generation_requested': False,
                          'files': ['server.py', 'durable_admission.py']}, sort_keys=True))
        return
    print(json.dumps(install(Path.home() / 'froge-connector'), sort_keys=True))


if __name__ == '__main__':
    try:
        main()
    except (InstallError, ValueError, UnicodeDecodeError, urllib.error.URLError) as error:
        print(json.dumps({'phase': 'STOPPED_OR_ROLLED_BACK', 'revision': STANDARD_REVISION,
                          'paid_generation_requested': False, 'job_rows_changed': False,
                          'provider_limits_changed': False, 'error': str(error)[:180]}, sort_keys=True))
        raise SystemExit(1)
