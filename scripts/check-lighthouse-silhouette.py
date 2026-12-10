"""Generate and validate the three customer-facing visual hull examples in Chromium."""

import argparse
import hashlib
import json
import os
import struct
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright


INPUTS = {
    'render': ['front.png', 'side.png'],
    'sketch': ['front-sketch.png', 'side-sketch.png'],
    'video': ['front-side.mp4'],
}
RUNTIME_SHA256 = {
    'silhouette.js': 'ab19bb0a76f2177ebb4c546dff5cda3520a81ed81e679915ec2c577891b1e444',
    'finish.js': '86c36911b7638e2d90173be452014119d7980f6bff56a7b1352416f7c8714e1b',
    'web-surface.js': 'd76ea13e0affc3135e49e77edf9a0cccada61e36332fea7db73a237778a62736',
}


def inspect_glb(path):
    data = path.read_bytes()
    magic, version, size, json_size, chunk_type = struct.unpack_from('<5I', data)
    assert (magic, version, size, chunk_type) == (0x46546C67, 2, len(data), 0x4E4F534A)
    doc = json.loads(data[20:20 + json_size])
    primitive = doc['meshes'][0]['primitives'][0]
    positions = doc['accessors'][primitive['attributes']['POSITION']]
    triangles = doc['accessors'][primitive['indices']]['count'] // 3
    assert doc['asset']['extras']['referenceViews'] == ['front', 'right']
    assert {'POSITION', 'NORMAL', 'COLOR_0', 'TEXCOORD_0'} <= primitive['attributes'].keys()
    assert doc['materials'][0]['normalTexture']['index'] == 0
    image = doc['images'][doc['textures'][0]['source']]
    assert image['mimeType'] == 'image/png'
    bin_start = 28 + json_size
    buffer = doc['bufferViews'][image['bufferView']]
    header = data[bin_start + buffer['byteOffset']:][:24]
    assert header[:8] == b'\x89PNG\r\n\x1a\n' and struct.unpack_from('>2I', header, 16) == (1024, 1024)
    assert triangles > 100 and positions['count'] > 100
    return {'file': path.name, 'bytes': size, 'triangles': triangles, 'vertices': positions['count'],
            'sha256': hashlib.sha256(data).hexdigest()}


def source_files(page, base, names):
    files = []
    for name in names:
        response = page.request.get(base + '/inputs/' + name)
        assert response.ok, name
        data = response.body()
        files.append({'file': 'inputs/' + name, 'bytes': len(data),
                      'sha256': hashlib.sha256(data).hexdigest()})
    return files


def selected_views(form, variant):
    images = form.locator('.silhouette-views img').evaluate_all("""images => Promise.all(
        images.map(async image => {
            await image.decode();
            const response = await fetch(image.currentSrc);
            if (!response.ok) throw Error('Could not read the selected view.');
            const bytes = await response.arrayBuffer();
            const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
            const sha256 = Array.from(digest, b => b.toString(16).padStart(2, '0')).join('');
            return {name: image.alt.split(' · ').slice(1).join(' · '), width: image.naturalWidth,
                    height: image.naturalHeight, bytes: bytes.byteLength, sha256};
        }))""")
    assert len(images) == 2
    for index, image in enumerate(images):
        image['view'] = ['front', 'right'][index]
        image['azimuth_deg'] = [0, 90][index]
        image['elevation_deg'] = 0
        if variant == 'video':
            seconds = [0.4, 3.6][index]
            assert image['name'] == f'front-side.mp4 · {seconds:.2f} s.jpg'
            image['video_time_s'] = seconds
        else:
            assert image['name'] == INPUTS[variant][index]
    return images


def arm_timer(form):
    form.evaluate("""section => {
        const timer = {};
        window.hullReceiptTimer = timer;
        const button = section.querySelector('.silhouette-build');
        button.addEventListener('click', () => {
            timer.start = performance.now();
            const observer = new MutationObserver(() => {
                if (section.querySelector('a[download][href^="blob:"]')) {
                    timer.ready = performance.now();
                    observer.disconnect();
                }
            });
            observer.observe(section, {childList: true, subtree: true, attributes: true,
                                       attributeFilter: ['href']});
        }, {capture: true, once: true});
    }""")


def check(origin, output, receipt=None):
    local = urlparse(origin)
    if local.scheme != 'http' or local.hostname not in ['127.0.0.1', 'localhost', '::1']:
        raise ValueError('A loopback app URL is required.')
    output.mkdir(parents=True, exist_ok=True)
    records = []
    runs = []
    base = origin.rstrip('/') + '/experiments/lighthouse'
    if receipt:
        runtime = Path(__file__).resolve().parents[1] / 'src/lib/silhouette-runtime'
        for name, digest in RUNTIME_SHA256.items():
            assert hashlib.sha256((runtime / name).read_bytes()).hexdigest() == digest, name
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ.get('CHROMIUM_BINARY'),
                                              args=['--no-sandbox', '--disable-background-networking'])
        page = browser.new_page(accept_downloads=True)
        paid_requests = []

        def intercept(route):
            url = urlparse(route.request.url)
            if url.netloc != local.netloc:
                return route.abort()
            if url.path.startswith('/api/'):
                if route.request.method != 'GET':
                    paid_requests.append(url.path)
                return route.fulfill(json={'user': None})
            return route.continue_()

        page.route('http*/**', intercept)
        page.goto(base, wait_until='domcontentloaded')
        form = page.locator('.silhouette-generator')
        for index, variant in enumerate(INPUTS):
            form.locator('.silhouette-actions button').nth(index).click(timeout=60000)
            generate = form.locator('.silhouette-build')
            if receipt:
                expect(generate).to_be_enabled(timeout=60000)
                expect(form.locator('a[download]')).to_have_count(0)
                sources = source_files(page, base, INPUTS[variant])
                views = selected_views(form, variant)
                if variant != 'video':
                    assert [f['sha256'] for f in sources] == [v['sha256'] for v in views]
                arm_timer(form)
            generate.click(timeout=60000)
            link = form.locator('a[download]')
            link.wait_for(timeout=60000)
            with page.expect_download() as downloaded:
                link.click()
            path = output / (variant + '.glb')
            downloaded.value.save_as(path)
            if receipt:
                ready_ms, saved_ms = page.evaluate("""() => {
                    const {start, ready} = window.hullReceiptTimer;
                    return [ready - start, performance.now() - start];
                }""")
                assert 0 < ready_ms <= saved_ms
            records.append(inspect_glb(path))
            static_file = 'exports/lighthouse-' + variant + '-hull.glb'
            static = page.request.get(base + '/' + static_file)
            assert static.ok and static.body() == path.read_bytes(), 'Saved sample differs from browser output'
            if receipt:
                runs.append({'input_type': variant, 'sources': sources, 'selected_views': views,
                             'generate_to_ready_ms': round(ready_ms, 1),
                             'generate_to_saved_ms': round(saved_ms, 1),
                             'download': {**records[-1], 'file': static_file, 'matches_shipped_bytes': True}})
        browser_version = browser.version
        browser.close()
        assert not paid_requests
    assert len({record['sha256'] for record in records}) == 3
    if receipt:
        report = {
            'schema_version': 1,
            'recorded_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'route': '/experiments/lighthouse',
            'browser': 'Chromium ' + browser_version,
            'timing': 'One run per preset. Browser performance.now() from the Generate GLB click to the visible download link and to the first reading after Playwright saves the file. Input selection and video decoding precede the click.',
            'algorithm': {'name': 'WORLDIFACT generator-v21 visual hull',
                          'source_pin_commit': '567398296a716677bf794a3937dc791e4d43cbb7',
                          'module_sha256': RUNTIME_SHA256},
            'settings': {'quality': 'hq', 'vertical_grid_cells': 52, 'normal_map_px': [1024, 1024],
                         'dimensions': 'normalized', 'azimuth_reference': 'Front is 0 degrees; right is 90 degrees.',
                         'projection': 'horizontal orthographic', 'orthographic_extent': 7.2},
            'runs': runs,
        }
        receipt.parent.mkdir(parents=True, exist_ok=True)
        receipt.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps(records, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--origin', default='http://127.0.0.1:4179')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--receipt', type=Path, help='Write reproducibility data and observed UI timings as JSON.')
    args = parser.parse_args()
    check(args.origin, args.output, args.receipt)
