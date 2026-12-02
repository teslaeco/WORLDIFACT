import assert from 'node:assert/strict';
import worker from './worker.mjs';
let reads = [];
const env = { REVIEW_ASSETS: { get: async key => {
  reads.push(key); return { size: 2, httpEtag: '"abc"', body: 'ok' };
} } };
const request = (path, method = 'GET', host = 'worldifact.com') =>
  worker.fetch(new Request(`https://${host}${path}`, { method }), env);
assert.equal((await request('/test-unreal-worldifact')).status, 308);
assert.equal((await request('/test-unreal-worldifact/')).status, 200);
assert.equal(await (await request('/test-unreal-worldifact/', 'HEAD')).text(), '');
assert.equal((await request('/test-unreal-worldifact/', 'POST')).status, 405);
for (const path of ['/review/ogrod-o-swicie', '/test-unreal-worldifact/private',
  '/test-unreal-worldifact/../../secret', '/test-unreal-worldifact/%2e%2e/secret',
  '/test-unreal-worldifact/constructor', '/test-unreal-worldifact/__proto__'])
  assert.equal((await request(path)).status, 404);
assert.equal((await request('/test-unreal-worldifact/', 'GET', 'unrelated.example')).status, 404);
assert.equal(reads.length, 2);
assert.ok(reads.every(key => key.startsWith('review/unreal-worldifact/20261202/music-v1/')));
const missing = await worker.fetch(new Request('https://worldifact.com/test-unreal-worldifact/'),
  { REVIEW_ASSETS: { get: async () => null } });
assert.equal(missing.status, 503);
console.log('PASS: redirect, GET/HEAD, method block, host/path isolation, missing object');
