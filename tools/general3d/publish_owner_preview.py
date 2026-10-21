"""Publish one CPU-only 2K preview beside immutable owned 8K originals.

No provider API, geometry generation, account mutation, or overwrite. Each of
exactly two create-only R2 writes is reconciled by hash, including lost ACKs.
"""
from __future__ import annotations
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.general3d.collect_owner_result import (GetOnlyStore, collect_metadata, trusted_context,
    verify_budget_file, BUDGET_RECEIPT, JOB, PREFIX, BUCKET, ENDPOINT, require, sha)

DESTINATION = PREFIX + 'outputs/preview-2k/'
RESULT = '7deb9d30f60b2caf0ed703c5e146827413fa9ec31b2b57c1cab72c0245393ccb'
RUNTIME = 'e4635262215d8171c6b696801600b8c1140668a51afd97bbf91cd53214fe59af'


def build_preview(document, geometry, images):
    """Preserve geometry bytes and scene/accessors; replace only image storage."""
    from PIL import Image
    model = copy.deepcopy(document)
    require(model.get('asset', {}).get('version') == '2.0' and len(model.get('buffers', [])) == 1
            and model['buffers'][0]['byteLength'] == len(geometry)
            and len(model.get('images', [])) == 2 and len(images) == 2, 'INVALID_DETACHED_MODEL')
    payload = bytearray(geometry)
    for entry, raw in zip(model['images'], images):
        require('uri' in entry and 'bufferView' not in entry, 'INVALID_DETACHED_IMAGE')
        with Image.open(io.BytesIO(raw)) as image:
            image.load()
            require(image.mode in ('RGB', 'RGBA') and image.width <= 8192 and image.height <= 8192, 'INVALID_SOURCE_MAP')
            resized = image.resize((2048, 2048), Image.Resampling.LANCZOS)
            output = io.BytesIO(); resized.save(output, format='PNG', compress_level=6)
        encoded = output.getvalue()
        payload.extend(b'\0' * (-len(payload) % 4))
        entry.pop('uri'); entry['bufferView'] = len(model['bufferViews']); entry['mimeType'] = 'image/png'
        model['bufferViews'].append({'buffer': 0, 'byteOffset': len(payload), 'byteLength': len(encoded)})
        payload.extend(encoded)
    model['buffers'] = [{'byteLength': len(payload)}]
    metadata = json.dumps(model, separators=(',', ':'), allow_nan=False).encode()
    metadata += b' ' * (-len(metadata) % 4); payload.extend(b'\0' * (-len(payload) % 4))
    length = 28 + len(metadata) + len(payload)
    require(length < 48 * 1024 * 1024, 'PREVIEW_TOO_LARGE')
    require(payload[:len(geometry)] == geometry, 'GEOMETRY_CHANGED')
    return struct.pack('<4sII', b'glTF', 2, length) + struct.pack('<I4s', len(metadata), b'JSON') + metadata + struct.pack('<I4s', len(payload), b'BIN\0') + payload


def publish_create_only(client, name, raw, mime):
    require(name in ('model.glb', 'manifest.json') and len(raw) <= 48 * 1024 * 1024, 'WRITE_SCOPE_INVALID')
    digest = sha(raw)
    try:
        client.put_object(Bucket=BUCKET, Key=DESTINATION + name, Body=raw, ContentType=mime,
                          Metadata={'sha256': digest}, IfNoneMatch='*')
    except Exception:
        pass  # Conflict and lost acknowledgement both reconcile the SAME key.
    result = client.get_object(Bucket=BUCKET, Key=DESTINATION + name)
    body = result['Body']; checksum = hashlib.sha256(); count = 0
    try:
        require(result.get('ContentLength') == len(raw) and result.get('Metadata', {}).get('sha256') == digest
                and result.get('ContentType') == mime, 'DERIVATIVE_READBACK_METADATA_CHANGED')
        while True:
            chunk = body.read(min(1048576, len(raw) - count + 1))
            if not chunk: break
            count += len(chunk); require(count <= len(raw), 'DERIVATIVE_READBACK_TOO_LARGE'); checksum.update(chunk)
        require(count == len(raw) and checksum.hexdigest() == digest, 'DERIVATIVE_READBACK_FAILED')
    finally:
        body.close()
    return {'key': DESTINATION + name, 'bytes': count, 'sha256': digest, 'mime': mime}


def main(env=os.environ):
    os.umask(0o077)
    require(env.get('PREVIEW_CONFIRMATION') == 'PUBLISH-EXISTING-MATERIALS-2K', 'PREVIEW_APPROVAL_REQUIRED')
    trusted_context(env); verify_budget_file(BUDGET_RECEIPT, env)
    require(env.get('ARTIFACT_S3_ENDPOINT', '').rstrip('/') == ENDPOINT and env.get('ARTIFACT_BUCKET') == BUCKET
            and env.get('ARTIFACT_REGION', 'auto') == 'auto', 'STORAGE_DESTINATION_CHANGED')
    import boto3
    from botocore.config import Config
    client = boto3.client('s3', endpoint_url=ENDPOINT, region_name='auto',
        aws_access_key_id=env['ARTIFACT_ACCESS_KEY_ID'], aws_secret_access_key=env['ARTIFACT_SECRET_ACCESS_KEY'],
        config=Config(signature_version='s3v4', connect_timeout=10, read_timeout=90,
                      retries={'total_max_attempts': 1}, s3={'addressing_style': 'path'}))
    store = GetOnlyStore(client)
    selected, manifest, _, _ = collect_metadata(store, expected_result_sha=RESULT, expected_runtime_fingerprint=RUNTIME)
    with tempfile.TemporaryDirectory(prefix='worldifact-preview-private-') as temporary:
        folder = Path(temporary)
        names = ['outputs/separate/model.textured.gltf', 'outputs/separate/geometry.bin']
        names += ['outputs/separate/' + image['path'] for image in manifest['images']]
        require(len(names) == 4 and all(image['width'] == 8192 and image['height'] == 8192 for image in manifest['images']), 'SOURCE_MAPS_CHANGED')
        for index, name in enumerate(names): store.download(name, selected[name], folder / str(index))
        document = json.loads((folder / '0').read_bytes()); geometry = (folder / '1').read_bytes()
        require(sha(geometry) == manifest['external']['binarySha256'], 'GEOMETRY_CHANGED')
        maps = {image['path']: (folder / str(index + 2)).read_bytes() for index, image in enumerate(manifest['images'])}
        preview = build_preview(document, geometry, [maps[image['uri']] for image in document['images']])
    verify_budget_file(BUDGET_RECEIPT, env)  # No write after the authoritative proof expires.
    file = publish_create_only(client, 'model.glb', preview, 'model/gltf-binary')
    sidecar = {'revision': 'general3d-preview-2k-v1', 'jobId': JOB, 'resultSha256': RESULT,
        'originalSha256': manifest['input']['sha256'], 'geometrySha256': manifest['geometry']['sha256'],
        'width': 2048, 'height': 2048, 'geometryChanged': False, 'newInference': False, 'file': file}
    publish_create_only(client, 'manifest.json', json.dumps(sidecar, separators=(',', ':')).encode(), 'application/json')
    print(json.dumps({'status': 'EXISTING_MATERIALS_PREVIEW_VERIFIED', 'previewSha256': file['sha256'],
        'bytes': file['bytes'], 'width': 2048, 'height': 2048, 'providerCalls': 0, 'createOnlyWrites': 2, 'geometryChanged': False}))


if __name__ == '__main__':
    try: main()
    except Exception:
        print(json.dumps({'status': 'PREVIEW_PUBLICATION_UNCONFIRMED', 'automaticRetry': False, 'providerCalls': 0}))
        raise SystemExit(2) from None
