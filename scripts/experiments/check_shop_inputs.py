"""Exercise the existing Shop's four lighthouse input paths in an isolated Chromium session."""
import argparse
import hashlib
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect

INPUTS = Path(__file__).resolve().parents[2] / 'public/experiments/lighthouse/inputs'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--origin',default='http://127.0.0.1:3000')
    parser.add_argument('--chromium',default='/usr/bin/chromium')
    args=parser.parse_args()
    if urlparse(args.origin).hostname not in ('127.0.0.1','localhost'):
        parser.error('Run these simulated-service checks on a loopback Shop preview')
    cases = [('prompt.txt','#studio-reference-file',0),('reference.png','#studio-photos',1),
             ('sketch.png','#studio-photos',1),('orbit.mp4','#studio-reference-file',3)]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium)
        for name, picker, count in cases:
            context = browser.new_context()
            posts = []
            def service(route):
                if route.request.method == 'POST':
                    posts.append(urlparse(route.request.url).path)
                route.fulfill(status=503,content_type='application/json',body='{}')
            context.route('**/api/**', service)
            page = context.new_page()
            page.goto(args.origin+'/shop',wait_until='domcontentloaded')
            page.locator(picker).set_input_files(INPUTS/name)
            if count:
                photos = page.locator('img[src^="data:image/jpeg"]')
                expect(photos).to_have_count(count)
                assert len(set(photos.evaluate_all('(images) => images.map(i => i.src)'))) == count
            else:
                expect(page.locator('textarea').first).to_have_value(
                    'Reference brief (prompt.txt):\n'+(INPUTS/name).read_text().strip())
            assert not posts, f'{name} unexpectedly submitted a service request'
            print(f'{name}: {count} image references, zero submissions, SHA-256 {hashlib.sha256((INPUTS/name).read_bytes()).hexdigest()}')
            context.close()
        browser.close()


if __name__ == '__main__':
    main()
