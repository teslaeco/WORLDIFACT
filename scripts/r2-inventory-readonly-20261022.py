"""One bounded, read-only Cloudflare R2 inventory; no customer object keys in output.

GitHub Production supplies the already-configured storage secrets. Only ListObjectsV2
is called. Treat partial pagination and provider errors as UNKNOWN, not zero.
"""
from __future__ import annotations
import json
import os
import re
import sys
from urllib.parse import urlsplit

REVISION = 'worldifact-r2-inventory-readonly-20261022-v1'
MAX_PAGES = 24
PAGE_SIZE = 500
MAX_BYTES = 10**15
GROUPS = ('models', 'operations', 'other')

class Refusal(Exception):
    pass

def validate_config(env):
    url = env.get('ARTIFACT_S3_ENDPOINT', '')
    if not re.fullmatch(r'https://[a-f0-9]{32}\.r2\.cloudflarestorage\.com/?', url):
        raise Refusal('R2_ENDPOINT_UNVERIFIED')
    if env.get('ARTIFACT_BUCKET') != 'worldifact-artifacts' or env.get('ARTIFACT_REGION') != 'auto':
        raise Refusal('R2_BUCKET_OR_REGION_UNVERIFIED')
    if not env.get('ARTIFACT_ACCESS_KEY_ID') or not env.get('ARTIFACT_SECRET_ACCESS_KEY'):
        raise Refusal('R2_CREDENTIALS_UNAVAILABLE')

def group_for_key(key):
    if key.startswith('jobs/'):
        return 'models'
    if key.startswith('ops/'):
        return 'operations'
    return 'other'

def summarize(client, bucket):
    counts = {name: {'objects': 0, 'bytes': 0} for name in GROUPS}
    seen = set()
    tokens = set()
    next_token = None
    for page in range(MAX_PAGES):
        request = {'Bucket': bucket, 'MaxKeys': PAGE_SIZE}
        if next_token:
            request['ContinuationToken'] = next_token
        data = client.list_objects_v2(**request)
        if not isinstance(data, dict) or not isinstance(data.get('IsTruncated'), bool):
            raise Refusal('R2_LIST_SHAPE_INVALID')
        entries = data.get('Contents', [])
        if not isinstance(entries, list) or len(entries) > PAGE_SIZE:
            raise Refusal('R2_LIST_SHAPE_INVALID')
        for entry in entries:
            if not isinstance(entry, dict):
                raise Refusal('R2_ITEM_INVALID')
            key, size = entry.get('Key'), entry.get('Size')
            if not isinstance(key, str) or not 1 <= len(key) <= 1024 or (
                type(size) is not int or size < 0 or size > MAX_BYTES
            ) or key in seen:
                raise Refusal('R2_ITEM_INVALID')
            seen.add(key)
            group = counts[group_for_key(key)]
            group['objects'] += 1
            group['bytes'] += size
        if not data['IsTruncated']:
            total_objects = sum(row['objects'] for row in counts.values())
            total_bytes = sum(row['bytes'] for row in counts.values())
            return {'revision': REVISION, 'verified': True, 'complete': True,
                    'readOnly': True, 'customerObjectsChanged': 0, 'gpuCalls': 0,
                    'pages': page + 1, 'objects': total_objects,
                    'bytes': total_bytes, 'groups': counts}
        next_token = data.get('NextContinuationToken')
        if not isinstance(next_token, str) or not 1 <= len(next_token) <= 1024 or next_token in tokens:
            raise Refusal('R2_PAGINATION_UNVERIFIED')
        tokens.add(next_token)
    raise Refusal('R2_INVENTORY_EXCEEDS_SAFE_PAGE_BUDGET')

def client_from_env(env):
    import boto3
    from botocore.config import Config
    return boto3.client('s3', endpoint_url=env['ARTIFACT_S3_ENDPOINT'],region_name='auto',
        aws_access_key_id=env['ARTIFACT_ACCESS_KEY_ID'],
        aws_secret_access_key=env['ARTIFACT_SECRET_ACCESS_KEY'],
        config=Config(connect_timeout=6, read_timeout=9,
                      retries={'total_max_attempts':1},
                      s3={'addressing_style':'path'}))

def run(env, client=None):
    validate_config(env)
    conn = client if client is not None else client_from_env(env)
    return summarize(conn, env['ARTIFACT_BUCKET'])

def main():
    try:
        report = run(os.environ)
        code = 0
    except Refusal as err:
        report = {'revision': REVISION, 'verified': False, 'complete': False,
                  'readOnly': True, 'customerObjectsChanged': 0,
                  'gpuCalls': 0, 'reason': str(err)}
        code = 2
    except Exception:
        report = {'revision': REVISION, 'verified': False, 'complete': False,
                  'readOnly': True, 'customerObjectsChanged': 0,
                  'gpuCalls': 0, 'reason': 'R2_READ_FAILED'}
        code = 2
    print(json.dumps(report, sort_keys=True))
    return code

if __name__ == '__main__':
    sys.exit(main())
