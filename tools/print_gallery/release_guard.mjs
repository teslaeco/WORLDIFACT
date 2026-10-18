import assert from 'node:assert/strict';
import { readFile, writeFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

export const BASELINE = 'f626baa1-667a-436c-a975-e0a641870d79';

export function observedDeployment(payload) {
  assert.equal(payload?.success, true, 'Cloudflare inventory did not succeed');
  const d = payload.result?.deployments?.[0];
  assert.ok(d && typeof d.id === 'string' && d.id.length > 0, 'Deployment identity missing');
  assert.equal(d.versions?.length, 1, 'Split deployments require reconciliation');
  assert.equal(d.versions[0].percentage, 100, 'Only a complete single-version deployment is supported');
  assert.match(d.versions[0].version_id, /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/u);
  return { id: d.id, versionId: d.versions[0].version_id };
}

export function assertBaseline(deployment, marker) {
  assert.equal(marker.id, 'overnight-print-gallery-20261019');
  assert.equal(marker.baselineVersionId, BASELINE);
  assert.equal(deployment.versionId, BASELINE, 'Production changed; refusing stale application composition');
}

export function assertUnchanged(before, current) {
  assert.deepEqual(current, before, 'A concurrent production update occurred; refusing overwrite');
}

async function inspect() {
  const account = process.env.CLOUDFLARE_ACCOUNT_ID;
  const token = process.env.CLOUDFLARE_API_TOKEN;
  assert.match(account || '', /^[a-f0-9]{32}$/iu, 'Cloudflare account is unavailable');
  assert.ok(typeof token === 'string' && token.length > 10, 'Cloudflare credential is unavailable');
  const r = await fetch(`https://api.cloudflare.com/client/v4/accounts/${account}/workers/scripts/worldifact/deployments`, {
    method: 'GET', redirect: 'error', headers: { Authorization: `Bearer ${token}`, 'Cache-Control': 'no-cache' },
    signal: AbortSignal.timeout(30_000),
  });
  assert.ok(r.ok, 'Production inventory unavailable');
  return observedDeployment(await r.json());
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const [operation, markerPath, receiptPath] = process.argv.slice(2);
  assert.ok(['baseline', 'recheck'].includes(operation) && markerPath && receiptPath);
  const marker = JSON.parse(await readFile(markerPath, 'utf8'));
  const current = await inspect(); assertBaseline(current, marker);
  if (operation === 'baseline') await writeFile(receiptPath, JSON.stringify(current) + '\n', { mode: 0o600, flag: 'wx' });
  else assertUnchanged(JSON.parse(await readFile(receiptPath, 'utf8')), current);
  console.log('Production baseline verified; existing applications must remain byte-for-byte preserved.');
}
