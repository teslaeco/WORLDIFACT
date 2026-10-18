"""One-time, read-only, owner-scoped encrypted H100 GAME readback.

Run only in gated Production Actions after explicit review. No GPU or AI calls.
Never output plaintext artifacts or credentials to workflow logs/artifacts.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

SOURCE_RUN = 39069183817
SOURCE_COMMIT = 'ba7ea6f434fadc1cee8a3ae22c6e1c09b8ad803e'
SCOPE = '881f163cc40c9edb9d9c690696e65e1cfec57b2f501d6f42df598e4a1f7fc3e6'
JOB_ID = 'cd97df75-f4ad-4488-9a9d-551cd48691e5'
BUCKET = 'worldifact-artifacts'
FORMAT = 'WORLDIFACT_H100_GAME_READBACK_V1'
BLOCK = 1024 * 1024
MAX_TOTAL = 180 * 1024 * 1024
HEX = re.compile('[a-f0-9]{64}')


def require(condition, code):
    if not condition:
        raise ValueError(code)


def check(spec, run):
    require(type(spec) is dict and spec.get('schemaVersion') == 1 and spec.get('enabled') is True, 'SPEC_INVALID')
    require(spec.get('sourceRunId') == SOURCE_RUN and spec.get('sourceCommit') == SOURCE_COMMIT, 'SOURCE_BINDING_CHANGED')
    require(spec.get('scope') == SCOPE and spec.get('jobId') == JOB_ID, 'JOB_SCOPE_CHANGED')
    require(type(run) is dict and run.get('id') == SOURCE_RUN and run.get('head_sha') == SOURCE_COMMIT
            and run.get('status') == 'completed' and run.get('conclusion') == 'success'
            and run.get('event') == 'push' and run.get('run_attempt') == 1
            and run.get('repository', {}).get('full_name') == 'teslaeco/WORLDIFACT'
            and run.get('path', '').split('@', 1)[0] == '.github/workflows/h100-print-gpu-resume-once.yml',
            'SOURCE_RUN_INVALID')
    try:
        key = serialization.load_pem_public_key(spec['recipientPublicKeyPem'].encode())
    except (ValueError, TypeError, KeyError, AttributeError):
        raise ValueError('PUBLIC_KEY_INVALID') from None
    require(isinstance(key, rsa.RSAPublicKey) and key.key_size >= 3072, 'PUBLIC_KEY_INVALID')
    names = ['outputs/game.glb'] + [f'outputs/{kind}_{view}.png'
             for kind in ('pbr', 'clay') for view in ('front', 'three_quarter', 'side', 'back')]
    assets = spec.get('assets')
    require(type(assets) is list and len(assets) == 9, 'ASSET_COUNT_INVALID')
    byname = {}
    for record in assets:
        require(type(record) is dict and set(record) == {'file', 'bytes', 'sha256'}, 'ASSET_FIELDS_INVALID')
        name = record['file']
        require(name in names and name not in byname, 'ASSET_NAME_INVALID')
        require(type(record['bytes']) is int and 100_000 <= record['bytes'] <= MAX_TOTAL
                and isinstance(record['sha256'], str) and HEX.fullmatch(record['sha256']), 'ASSET_LIMIT_INVALID')
        byname[name] = record
    require(set(byname) == set(names), 'ASSET_LIST_INVALID')
    require(sum(x['bytes'] for x in assets) < MAX_TOTAL, 'ASSET_TOTAL_INVALID')
    pubbytes = key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return key, hashlib.sha256(pubbytes).hexdigest(), byname


def seal_one(s3, item, key, recipient_fingerprint, out):
    name, size, expected = item['file'], item['bytes'], item['sha256']
    remote = f'jobs/{SCOPE}/{JOB_ID}/{name}'
    try:
        response = s3.get_object(Bucket=BUCKET, Key=remote)
    except Exception:
        raise ValueError('PRIVATE_ASSET_READ_FAILED') from None
    body = response.get('Body')
    require(body is not None, 'PRIVATE_ASSET_BODY_MISSING')
    try:
        require(response.get('ContentLength') == size and response.get('Metadata', {}).get('sha256') == expected,
                'PRIVATE_ASSET_METADATA_CHANGED')
        secret, nonce = os.urandom(32), os.urandom(12)
        wrapped = key.encrypt(secret, padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),
                            algorithm=hashes.SHA256(), label=FORMAT.encode()))
        header = {'format': FORMAT, 'sourceRunId': SOURCE_RUN, 'sourceCommit': SOURCE_COMMIT,
                  'file': name, 'bytes': size, 'sha256': expected,
                  'recipientSha256': recipient_fingerprint, 'nonce': nonce.hex(), 'wrappedKey': wrapped.hex()}
        aad = json.dumps(header, sort_keys=True, separators=(',', ':')).encode()
        require(len(aad) <= 8192, 'ENCRYPTION_HEADER_LIMIT')
        encryptor = Cipher(algorithms.AES(secret), modes.GCM(nonce)).encryptor()
        encryptor.authenticate_additional_data(aad)
        out_path = out / (Path(name).name + '.sealed')
        digest = hashlib.sha256()
        count = 0
        with out_path.open('xb') as target:
            target.write(struct.pack('>I', len(aad)))
            target.write(aad)
            while count < size:
                chunk = body.read(min(BLOCK, size - count))
                require(chunk and isinstance(chunk, bytes), 'PRIVATE_ASSET_TRUNCATED')
                count += len(chunk)
                digest.update(chunk)
                target.write(encryptor.update(chunk))
            require(not body.read(1) and count == size and digest.hexdigest() == expected,
                    'PRIVATE_ASSET_HASH_CHANGED')
            target.write(encryptor.finalize())
            target.write(encryptor.tag)
        with out_path.open('rb') as inp:
            cipher_sha = hashlib.file_digest(inp, 'sha256').hexdigest()
        return {'file': out_path.name, 'bytes': out_path.stat().st_size, 'sha256': cipher_sha,
                'plaintextName': name, 'plaintextBytes': size, 'plaintextSha256': expected}
    finally:
        body.close()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--spec', required=True, type=Path)
    p.add_argument('--source-run', required=True, type=Path)
    p.add_argument('--output', type=Path)
    args = p.parse_args()
    spec = json.loads(args.spec.read_text())
    run = json.loads(args.source_run.read_text())
    key, fingerprint, assets = check(spec, run)
    if args.output is None:
        print(json.dumps({'gate':'PASS', 'sourceRunId':SOURCE_RUN,'files':len(assets),'paidCalls':0}))
        return
    require(not args.output.exists(), 'OUTPUT_EXISTS')
    args.output.mkdir(mode=0o700, parents=True)
    import boto3
    from botocore.config import Config
    require(os.environ.get('ARTIFACT_BUCKET') == BUCKET, 'BUCKET_CONFIG_CHANGED')
    s3 = boto3.client('s3', endpoint_url=os.environ['ARTIFACT_S3_ENDPOINT'], region_name=os.getenv('ARTIFACT_REGION','auto'),
        aws_access_key_id=os.environ['ARTIFACT_ACCESS_KEY_ID'], aws_secret_access_key=os.environ['ARTIFACT_SECRET_ACCESS_KEY'],
        config=Config(signature_version='s3v4', retries={'total_max_attempts':1},connect_timeout=10,read_timeout=90,
                      s3={'addressing_style':'path'}))
    written=[]
    for name in sorted(assets):
        written.append(seal_one(s3,assets[name],key,fingerprint,args.output))
    (args.output / 'manifest.json').write_text(json.dumps({
        'format':FORMAT, 'sourceRunId':SOURCE_RUN,'sourceCommit':SOURCE_COMMIT,
        'recipientSha256':fingerprint,'assets':written, 'status':'PRIVATE_ENCRYPTED_ONLY',
        'gpuCalls':0,'astraCalls':0,'supplierQuote':None,'modelNotManufacturingApproved':True
    }, sort_keys=True,indent=2)+'\n')
    print(json.dumps({'gate':'ENCRYPTED_PRIVATE_GAME_RECOVERED','files':len(written),
                      'paidCalls':0,'published':False,'unsealedBytes':0}))

if __name__ == '__main__':
    main()
