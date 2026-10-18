"""CPU-only SAM2 candidates from the exact private V2 reference; no GPU/API writes.

Outputs are encrypted to the owner session before GitHub artifact upload.
Masks remain candidates until full-resolution visual review; no gate is enabled.
"""
from __future__ import annotations
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.oracle_h100_bridge.r2_v2_source_audit import (
    BUCKET, KEY, SIZE, SHA256, configured_client, require,
)
from tools.runpod_h100_print.v2_reference_bundle import PANELS, SOURCES

SAM_REVISION = 'de431c4043854a71d8101e17995dfe596bf101a5'
SPEC = ROOT / 'ops/ROBOT_FOUR_VIEW_MASKS_20261018.json'
FORMAT = 'WORLDIFACT_FOUR_VIEW_MASKS_V1'
# Candidate prompts refer to the original crop pixels, not rescaled screenshots.
PROMPTS = {
    'front': {
        'box': [24, 8, 450, 995],
        'positive': [[250, 70], [250, 145], [250, 260], [125, 188], [377, 211],
                     [85, 400], [62, 498], [400, 450], [405, 538], [181, 550],
                     [309, 560], [170, 790], [312, 793], [153, 948], [350, 951]],
        'negative': [[12, 40], [450, 50], [250, 1025], [250, 850], [15, 900]],
    },
    'right_exposed_profile': {
        'box': [25, 8, 243, 990],
        'positive': [[142, 70], [165, 130], [129, 248], [117, 430], [141, 505],
                     [129, 600], [134, 790], [154, 929], [196, 954]],
        'negative': [[10, 40], [10, 500], [10, 1000], [230, 20], [235, 1040]],
    },
    'left_armored_profile': {
        'box': [24, 8, 239, 995],
        'positive': [[148, 75], [140, 145], [169, 245], [179, 395], [136, 493],
                     [143, 598], [139, 788], [112, 928], [95, 954]],
        'negative': [[10, 30], [10, 450], [10, 1025], [230, 20], [229, 1040]],
    },
    'back': {
        'box': [60, 8, 470, 995],
        'positive': [[275, 75], [273, 148], [259, 270], [166, 205], [375, 217],
                     [113, 419], [96, 520], [422, 420], [435, 533], [191, 592],
                     [338, 599], [175, 814], [341, 814], [164, 951], [351, 950]],
        'negative': [[15, 35], [480, 35], [265, 840], [250, 1040], [480, 950]],
    },
}


def fetch_source(client):
    response = client.get_object(Bucket=BUCKET, Key=KEY)
    require(response.get('ContentLength') == SIZE, 'PRIVATE_ARCHIVE_LENGTH_CHANGED')
    body = response['Body']
    try:
        archive = body.read(SIZE + 1)
    finally:
        body.close()
    require(len(archive) == SIZE and hashlib.sha256(archive).hexdigest() == SHA256,
            'PRIVATE_ARCHIVE_HASH_CHANGED')
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        entries = z.infolist()
        require(len(entries) < 30 and sum(x.file_size for x in entries) < 32 * 1024**2,
                'ARCHIVE_LIMIT')
        candidates = [x for x in entries if x.file_size == SOURCES['orthographic'][1]]
        raw = None
        for item in candidates:
            data = z.read(item)
            if hashlib.sha256(data).hexdigest() == SOURCES['orthographic'][0]:
                require(raw is None, 'AMBIGUOUS_CANONICAL_IMAGE')
                raw = data
    require(raw is not None, 'CANONICAL_IMAGE_NOT_FOUND')
    return raw


def seal(raw, public_pem, destination):
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa, padding
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    key = serialization.load_pem_public_key(public_pem.encode())
    require(isinstance(key, rsa.RSAPublicKey) and key.key_size >= 3072, 'BAD_RECIPIENT')
    secret, nonce = os.urandom(32), os.urandom(12)
    wrapped = key.encrypt(secret, padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),
                          algorithm=hashes.SHA256(), label=FORMAT.encode()))
    header = {'format': FORMAT, 'nonce': nonce.hex(), 'wrappedKey': wrapped.hex(),
              'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
    aad = json.dumps(header, sort_keys=True, separators=(',', ':')).encode()
    encrypted = AESGCM(secret).encrypt(nonce, raw, aad)
    with destination.open('xb') as out:
        out.write(struct.pack('>I', len(aad)) + aad + encrypted)


def prepare(raw):
    import numpy as np
    import torch
    from PIL import Image
    from transformers import Sam2Model, Sam2Processor
    image = Image.open(io.BytesIO(raw)).convert('RGB')
    require(image.size == (1448, 1086), 'CANONICAL_IMAGE_SIZE_CHANGED')
    torch.set_num_threads(2)
    processor = Sam2Processor.from_pretrained('facebook/sam2.1-hiera-tiny', revision=SAM_REVISION)
    model = Sam2Model.from_pretrained('facebook/sam2.1-hiera-tiny', revision=SAM_REVISION,
                                    use_safetensors=True).eval()
    require(next(model.parameters()).device.type == 'cpu', 'CPU_ONLY_REQUIRED')
    files, stats = {}, {}
    for name, rect in PANELS.items():
        crop = image.crop(rect)
        prompt = PROMPTS[name]
        points = prompt['positive'] + prompt['negative']
        labels = [1] * len(prompt['positive']) + [0] * len(prompt['negative'])
        require(all(0 <= x < crop.width and 0 <= y < crop.height for x, y in points),
                'PROMPT_OUTSIDE_IMAGE')
        inputs = processor(images=crop, input_points=[[points]], input_labels=[[labels]],
                           input_boxes=[[prompt['box']]], return_tensors='pt')
        with torch.inference_mode():
            result = model(**inputs, multimask_output=False)
        masks = processor.post_process_masks(result.pred_masks.cpu(), inputs['original_sizes'])[0]
        array = np.asarray(masks[0, 0], dtype=bool)
        require(array.shape == (crop.height, crop.width), 'MASK_SHAPE_CHANGED')
        coverage = float(array.mean())
        require(.10 < coverage < .85, 'MASK_COVERAGE_INVALID')
        mask = Image.fromarray(array.astype('uint8') * 255)
        rgba = crop.convert('RGBA')
        rgba.putalpha(mask)
        for filename, obj in ((f'{name}.png', crop), (f'{name}.mask.png', mask),
                              (f'{name}.rgba.png', rgba)):
            stream = io.BytesIO(); obj.save(stream, format='PNG')
            files[filename] = stream.getvalue()
        stats[name] = {'coverage': coverage, 'box': list(mask.getbbox() or []),
                       'positivePointsKept': sum(bool(array[y, x]) for x, y in prompt['positive']),
                       'positivePointsTotal': len(prompt['positive']),
                       'negativePointsRejected': sum(not bool(array[y, x]) for x, y in prompt['negative']),
                       'negativePointsTotal': len(prompt['negative']),
                       'visuallyAccepted': False}
    receipt = {'state': 'MASK_CANDIDATES_REQUIRE_VISUAL_REVIEW',
               'sourceSha256': SOURCES['orthographic'][0], 'sourceArchiveSha256': SHA256,
               'samRevision': SAM_REVISION, 'views': stats, 'gpuCalls': 0, 'astraCalls': 0,
               'productionEnabled': False, 'cameraCalibrationVerified': False,
               'assets': {k: {'bytes': len(v), 'sha256': hashlib.sha256(v).hexdigest()}
                          for k, v in files.items()}}
    files['receipt.json'] = json.dumps(receipt, sort_keys=True, indent=2).encode()
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return output.getvalue(), receipt


def main():
    spec = json.loads(SPEC.read_text())
    require(spec['id'] == 'robot-four-view-masks-20261018-v1'
            and spec['sourceSha256'] == SOURCES['orthographic'][0]
            and spec['gpuCallsAllowed'] is False, 'SPEC_CHANGED')
    raw = fetch_source(configured_client(os.environ))
    package, receipt = prepare(raw)
    out = Path('four-view-mask-review'); out.mkdir(exist_ok=False)
    seal(package, spec['recipientPublicKeyPem'], out / 'masks.zip.sealed')
    (out / 'receipt.json').write_text(json.dumps(receipt, sort_keys=True, indent=2) + '\n')
    print(json.dumps({'state': receipt['state'], 'views': receipt['views'],
                      'gpuCalls': 0, 'astraCalls': 0}))


if __name__ == '__main__':
    main()
