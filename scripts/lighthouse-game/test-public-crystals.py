"""Generate and play the public guest crystal game with all networking disabled at Generate."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

PROMPT = 'Latarnia morska na małej bazaltowej wyspie, czerwony dach, domek latarnika i pięć kryształów.'
READ_APIS = {'/api/health', '/api/account/config', '/api/account/me', '/api/session',
             '/api/account/session', '/api/account/entitlements'}


def check(output, capture=None):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'))
        context = browser.new_context(locale='pl-PL', viewport={'width': 1100, 'height': 820},
                                      accept_downloads=True, service_workers='block')
        isolated = False
        writes = []
        offline_requests = []

        def guard(route):
            req = route.request
            url = urlsplit(req.url)
            if req.method not in ('GET', 'HEAD'):
                writes.append(req.method)
                return route.abort()
            if url.scheme in ('http', 'https'):
                if isolated:
                    offline_requests.append(url.path)
                    return route.abort()
                if url.hostname not in ('worldifact.com', 'www.worldifact.com') or (
                    url.path.startswith('/api/') and url.path not in READ_APIS
                ):
                    return route.abort()
            return route.continue_()

        context.route('**/*', guard)
        context.route_web_socket('**/*', lambda ws: ws.close())
        page = context.new_page()
        errors = []
        console = []
        page.on('console', lambda message: console.append(message.type)
                if isolated and message.type in ('warning', 'error') else None)
        page.on('pageerror', lambda error: errors.append(str(error)))
        try:
            page.goto('https://worldifact.com/world', wait_until='domcontentloaded', timeout=30_000)
            page.locator('#wf-native-generate').wait_for(state='attached')
            dock = page.locator('#wf-prompt-dock')
            dock.get_by_role('button', name='🎮 Gra', exact=True).click()
            dock.locator('#promptText').fill(PROMPT)
            assert 'Grywalny prototyp zbierania kryształów' in dock.inner_text()
            assert dock.get_by_role('link', name='Zaloguj się').is_visible()
            create = dock.get_by_role('button', name='Utwórz grę', exact=True)
            assert create.is_enabled()
            isolated = True
            context.set_offline(True)
            assert page.evaluate('!navigator.onLine')
            page.clock.install()
            create.click()

            link = dock.get_by_role('link', name='Pobierz grę HTML', exact=True)
            link.wait_for()
            with page.expect_download() as downloading:
                link.click()
            assert downloading.value.suggested_filename == 'worldifact-gra.html'
            downloading.value.save_as(output)
            html = output.read_text(encoding='utf-8')
            cfg = json.loads(re.search(r'\}\)\((\{[^<]+\})\);</script>\s*$', html).group(1))
            assert not cfg['refs'] and cfg['title'].startswith('Latarnia morska')
            seed = cfg['seed']
            coords = []
            for _ in range(cfg['count']):
                seed = (seed * 1664525 + 1013904223) % 2**32
                x = .09 + .82 * seed / 2**32
                seed = (seed * 1664525 + 1013904223) % 2**32
                coords.append((x, .12 + .76 * seed / 2**32))

            cv = page.locator('canvas[width="800"][height="450"]:visible')
            mode = page.locator('select:visible').filter(has=page.locator('option[value="touch"]'))
            mode.select_option('keys')
            cv.focus()
            page.keyboard.down('ArrowLeft')
            page.clock.run_for(180)
            page.keyboard.up('ArrowLeft')
            mode.select_option('touch')
            cv.scroll_into_view_if_needed()
            box = cv.bounding_box()
            for x, y in coords:
                page.mouse.click(box['x'] + x * box['width'], box['y'] + y * box['height'])
                page.clock.run_for(10_000)
            finish = page.get_by_text(f'Misja ukończona · {len(coords)}/{len(coords)}', exact=True)
            assert finish.is_visible()
            if capture:
                host = cv.evaluate_handle("canvas => canvas.getRootNode().host || canvas.parentElement").as_element()
                host.screenshot(path=str(capture))
            page.get_by_role('button', name='Zagraj ponownie', exact=True).click()
            assert page.get_by_text(f'0 / {len(coords)}', exact=True).is_visible()
            assert not writes and not offline_requests and not errors and not console, (writes, offline_requests, errors, console)
            print(f'Guest export {output.stat().st_size} bytes, SHA-256 {sha256(output.read_bytes()).hexdigest()}')
            print(f'{len(coords)} crystals collected in the public preview and restarted. Zero outbound writes, post-cutoff network requests or console/script warnings or errors.')
        finally:
            # Close the isolated guest profile while it is still offline.
            browser.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='where to save the HTML download')
    parser.add_argument('--capture', type=Path, help='optional screenshot of the finished game')
    args = parser.parse_args()
    check(args.output, args.capture)
