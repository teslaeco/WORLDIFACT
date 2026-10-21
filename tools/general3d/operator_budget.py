"""Validate a same-run authoritative reservation before any paid source operation.

The admission fingerprint binds immutable source/settings/caps before R2 access.
The execution fingerprint additionally binds the later observed GPU quote.
No local receipt or failed subprocess can independently reserve external funds.
"""
from __future__ import annotations

import datetime
import json
import os
import stat
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REQUEST = Path('general3d-operator-budget-request.json')
RECEIPT = Path('general3d-operator-budget-receipt.json')
RUN_ID = 'worldifact-overnight-2026-10-21'
APPROVAL_ID = '7dd1bdeb-c322-44dd-8b38-f8d6b1a7d082'
CONTEXT = {'githubRepository': 'GITHUB_REPOSITORY', 'githubRef': 'GITHUB_REF',
           'githubSha': 'GITHUB_SHA', 'githubRunId': 'GITHUB_RUN_ID'}


class BudgetUnconfirmed(ValueError):
    pass


def require(condition):
    if not condition:
        raise BudgetUnconfirmed('OPERATOR_BUDGET_UNCONFIRMED_NO_DISPATCH')


def timestamp(value):
    require(isinstance(value, str) and value.endswith('Z'))
    try:
        parsed = datetime.datetime.fromisoformat(value[:-1] + '+00:00')
        return round(parsed.timestamp() * 1000)
    except (ValueError, OverflowError):
        raise BudgetUnconfirmed('OPERATOR_BUDGET_UNCONFIRMED_NO_DISPATCH') from None


def read_receipt(path=RECEIPT):
    metadata = path.lstat()
    require(stat.S_ISREG(metadata.st_mode) and stat.S_IMODE(metadata.st_mode) == 0o600
            and metadata.st_nlink == 1 and 0 < metadata.st_size <= 32768)
    value = json.loads(path.read_text())
    require(type(value) is dict)
    return value


def validate_receipt(value, request, env, *, now_ms=None):
    now = int(time.time() * 1000) if now_ms is None else now_ms
    require(type(value) is dict and value.get('revision') == 'general3d-operator-dispatch-budget-v1')
    require(value.get('terms') == request['terms'] and value.get('jobExpiresAt') == request['jobExpiresAt'])
    require(all(value.get(key) == request.get(key) == env.get(name) for key, name in CONTEXT.items()))
    require(value.get('ownerScopeSha256') == request['terms']['scope']
            and value.get('fundingMode') == 'operator-funded'
            and type(value.get('pointDebit')) is int and value['pointDebit'] == 0
            and type(value.get('pointHold')) is int and value['pointHold'] == 0
            and value.get('fresh') is True and value.get('repeated') is False
            and value.get('cleanupConfirmed') is True)
    reserved = timestamp(value.get('reservationAt'))
    verified = timestamp(value.get('verifiedAt'))
    expires = timestamp(value.get('dispatchExpiresAt'))
    require(reserved <= verified <= now < expires <= verified + 60000
            and now - verified <= 60000 and expires <= request['jobExpiresAt'])
    terms = request['terms']
    require(terms['capCents'] == 2000 and terms['breakdown'] == {
        'planningCents': 0, 'imageCents': 0, 'gpuCents': 600, 'storageCents': 1400, 'transferCents': 0})
    return {'revision': 'general3d-verified-budget-v1', 'jobId': terms['jobId'],
            'scope': terms['scope'], 'admissionFingerprint': terms['fingerprint'],
            'capCents': 2000, 'gpuCents': 600, 'storageCents': 1400}


def reserve(intent, admission_fingerprint, expires_at, env, *, execute=subprocess.run):
    require(env.get('GITHUB_REPOSITORY') == 'teslaeco/WORLDIFACT'
            and env.get('GITHUB_REF') == 'refs/heads/main'
            and env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch'
            and env.get('GITHUB_RUN_ATTEMPT') == '1')
    require(not REQUEST.exists() and not RECEIPT.exists())
    terms = {'runId': RUN_ID, 'approvalId': APPROVAL_ID, 'jobId': intent['jobId'],
             'fingerprint': admission_fingerprint, 'image': intent['image'], 'scope': intent['scope'],
             'capCents': intent['capCents'], 'breakdown': intent['breakdown']}
    request = {'revision': 'general3d-operator-budget-request-v1', 'terms': terms,
               'jobExpiresAt': expires_at, **{key: env.get(name) for key, name in CONTEXT.items()}}
    # Exclusive private creation preserves ambiguous prior operations across retries.
    fd = os.open(REQUEST, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as stream:
        json.dump(request, stream, separators=(',', ':'))
        stream.flush()
        os.fsync(stream.fileno())
    result = execute(['node', str(ROOT / 'scripts/reserve-operator-budget-preview.mjs')],
                     env=dict(env), timeout=180, check=False, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)
    require(result.returncode == 0)
    receipt = read_receipt()
    authority = validate_receipt(receipt, request, env)
    return request, receipt, authority
