/** Additional direct directory-page checks after the full-release asset verifier.
 * No browser, generation, billing, supplier or authentication request is made.
 */
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { join } from 'node:path';

const sha = bytes => createHash('sha256').update(bytes).digest('hex');

export async function verifyGalleryPages(receipt, dist, fullRelease, { fetcher = fetch } = {}) {
  assert.equal(receipt.page, 'https://worldifact.xodobrox.workers.dev/print-tests/');
  assert.equal(fullRelease.origin, 'https://worldifact.xodobrox.workers.dev');
  assert.ok(fullRelease.verifiedAssets >= 514 + receipt.files.length, 'Full-release static verification is incomplete');
  assert.ok(fullRelease.htmlRoutes >= 12, 'Existing application routes were not verified');
  const pages = ['index.html', ...receipt.models.map(model => {
    assert.match(model.id, /^[a-z0-9][a-z0-9-]{0,79}$/u);
    assert.equal(model.url, `${fullRelease.origin}/print-tests/${model.id}/`);
    return `${model.id}/index.html`;
  })];
  const verified = [];
  for (const path of pages) {
    const spec = receipt.files.find(item => item.path === path);
    assert.ok(spec, 'Published page missing from the package inventory');
    const local = await readFile(join(dist, 'print-tests', path));
    assert.equal(local.length, spec.bytes); assert.equal(sha(local), spec.sha256);
    const url = receipt.page + path.replace(/index\.html$/u, '');
    const response = await fetcher(url, { method: 'GET', credentials: 'omit', redirect: 'error',
      headers: { 'Cache-Control': 'no-cache' }, signal: AbortSignal.timeout(30_000) });
    assert.equal(response.status, 200, 'The new model page did not return HTTP 200');
    assert.ok(response.headers.get('content-type')?.startsWith('text/html'), 'The new model route is not HTML');
    const actual = Buffer.from(await response.arrayBuffer());
    assert.deepEqual(actual, local, 'The new directory URL returned a fallback or stale page');
    verified.push({ url, sha256: spec.sha256, bytes: spec.bytes });
  }
  return { ...receipt, ...fullRelease, actualPublicGetVerified: true, newPages: verified,
    browserVisualCheck: 'BLOCKED_EXISTING_BROWSER_RESTRICTION' };
}
