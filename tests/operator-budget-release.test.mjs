import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { mkdtemp, mkdir, readFile, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'
import { prepareOperatorBudgetRelease, readUploadedVersion, verifyOperatorBudgetPreview, inspectOperatorRelease, verifyOperatorRelease } from '../scripts/prepare-operator-budget-release.mjs'

const baseBytes = await readFile(new URL('../wrangler.jsonc', import.meta.url))
const base = JSON.parse(baseBytes)
const UID = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'
const ownerHash = createHash('sha256').update(UID).digest('hex')
const id = n => `${String(n).padStart(8, '0')}-0000-4000-8000-000000000000`
const now = () => Date.parse('2026-10-21T10:00:00Z')
const env = { OPERATOR_RELEASE_APPROVAL: 'PREPARE-OPERATOR-BUDGET-RELEASE', GITHUB_REPOSITORY: 'teslaeco/WORLDIFACT',
  OPERATOR_RELEASE_INTENT: 'OPERATOR-BUDGET-AND-OWNER-PRIVATE-LIBRARY',
  GITHUB_EVENT_NAME: 'workflow_dispatch', GITHUB_REF: 'refs/heads/main', GITHUB_RUN_ATTEMPT: '1', GITHUB_RUN_ID: '12345678',
  GITHUB_SHA: 'f'.repeat(40), OPERATOR_RELEASE_APPROVED_SHA: 'f'.repeat(40), CLOUDFLARE_ACCOUNT_ID: 'a'.repeat(32),
  CLOUDFLARE_API_TOKEN: 'synthetic-token-never-sent-to-provider' }
const bindings = [
  { name: 'WORLDIFACT_ASTRA_PROJECT_BUDGET', type: 'plain_text', text: JSON.stringify({ accountId: UID }) },
  { name: 'ACCOUNT_LEDGER_MODE', type: 'plain_text', text: 'live' },
  { name: 'PRIVATE_CONFIG', type: 'plain_text', text: 'private-value-must-not-be-copied' },
  { name: 'OPENAI_API_KEY', type: 'secret_text' },
  { name: 'ASSETS', type: 'assets' },
  ...base.durable_objects.bindings.map(row => ({ ...row, type: 'durable_object_namespace', namespace_id: 'b'.repeat(32) })),
  ...base.ratelimits.map(row => ({ ...row, type: 'ratelimit' })),
]
const settings = { bindings, compatibility_date: base.compatibility_date, compatibility_flags: [], observability: { enabled: false } }
const libraryBinding = { name: 'OWNER_MODEL_ARTIFACTS', type: 'r2_bucket', bucket_name: 'worldifact-artifacts' }
const deployment = { deployments: [{ id: id(1), strategy: 'percentage', created_on: '2026-10-21T09:00:00Z',
  versions: [{ version_id: id(2), percentage: 100 }] }] }
const clone = value => structuredClone(value)
function metadata({ changeSettings, changeDeployment, changeSubdomain, changeVersion, publicFiles, libraryInitiallyExists = false, ledgerSecret = false } = {}) {
  const calls = []; let reads = 0
  return { calls, async fetcher(url, init) {
    const target = new URL(url); calls.push({ url: target.toString(), init })
    assert.equal(init.method, 'GET')
    if (target.toString() === 'https://worldifact.xodobrox.workers.dev/api/health') {
      assert.equal(init.headers.Authorization, undefined)
      return Response.json({ mode: 'READY', generationReady: true })
    }
    if (target.origin === 'https://00000003-worldifact.xodobrox.workers.dev') {
      assert.equal(init.headers.Authorization, undefined)
      if (target.pathname === '/api/health') return Response.json({ mode: 'READY', generationReady: true })
      assert.ok(!target.pathname.startsWith('/api/'))
      const item = publicFiles?.get(target.pathname) ?? publicFiles?.get('/index.html')
      return new Response(item?.bytes ?? '', { status: item ? 200 : 404, headers: { 'Content-Type': item?.type ?? 'text/plain' } })
    }
    assert.equal(target.origin, 'https://api.cloudflare.com')
    assert.equal(init.redirect, 'error')
    let result
    if (target.pathname.endsWith('/deployments')) { result = clone(deployment); changeDeployment?.(result, ++reads) }
    else if (target.pathname.endsWith('/settings')) {
      result = clone(settings)
      if (ledgerSecret) result.bindings[1] = { name: 'ACCOUNT_LEDGER_MODE', type: 'secret_text' }
      if (libraryInitiallyExists) result.bindings.push(clone(libraryBinding)); changeSettings?.(result)
    }
    else if (target.pathname.endsWith('/subdomain')) { result = { enabled: true, previews_enabled: true }; changeSubdomain?.(result) }
    else if (target.pathname.endsWith('/versions/' + id(2)) || target.pathname.endsWith('/versions/' + id(3))) {
      result = { id: target.pathname.split('/').at(-1), resources: { bindings: clone(bindings), script_runtime: { compatibility_date: base.compatibility_date } },
        metadata: { created_on: '2026-10-21T10:00:00Z' }, annotations: { 'workers/tag': 'operator-budget-' + env.GITHUB_SHA } }
      if (ledgerSecret) result.resources.bindings[1] = { name: 'ACCOUNT_LEDGER_MODE', type: 'secret_text' }
      if (result.id === id(3) || libraryInitiallyExists) result.resources.bindings.push(clone(libraryBinding))
      changeVersion?.(result)
    }
    else assert.fail('Unexpected metadata route')
    return Response.json({ success: true, result })
  } }
}
const prepare = async fixture => prepareOperatorBudgetRelease(baseBytes, env, { now, ownerHash, fetcher: fixture.fetcher })
function uploaded(changes = {}) { return JSON.stringify({ type: 'version-upload', version: 1, worker_name: 'worldifact',
  worker_name_overridden: false, version_id: id(3), preview_url: 'https://00000003-worldifact.xodobrox.workers.dev', ...changes }) + '\n' }

test('prepare performs only GETs, omits vars, preserves bindings and records exact rollback', async () => {
  const fixture = metadata(), { config, trafficConfig, receipt } = await prepare(fixture)
  assert.deepEqual(config, { ...Object.fromEntries(Object.entries(base).filter(([key]) => key !== 'vars')),
    r2_buckets: [{ binding: 'OWNER_MODEL_ARTIFACTS', bucket_name: 'worldifact-artifacts' }] })
  assert.deepEqual(config.durable_objects, base.durable_objects)
  assert.deepEqual(config.migrations, base.migrations)
  assert.equal(receipt.previous.versionId, id(2))
  assert.deepEqual(receipt.rollbackArgv, ['wrangler', 'versions', 'deploy', id(2) + '@100%', '--config', '.operator-budget-traffic.wrangler.json', '--yes'])
  assert.deepEqual(trafficConfig, { name: 'worldifact', compatibility_date: base.compatibility_date })
  assert.ok(receipt.uploadArgv.includes('--keep-vars'))
  assert.ok(receipt.uploadArgv.includes('--no-experimental-auto-create'))
  assert.ok(receipt.uploadArgv.includes('--no-experimental-provision'))
  assert.equal(receipt.productionUnchanged, true)
  assert.equal(receipt.generationStarted, false)
  assert.equal(receipt.runtimeLedgerModeVerified, false)
  assert.equal(fixture.calls.length, 5)
  const persisted = JSON.stringify({ config, receipt })
  assert.ok(!persisted.includes(UID)); assert.ok(!persisted.includes('private-value-must-not-be-copied'))
  assert.ok(!persisted.includes(env.CLOUDFLARE_API_TOKEN))
})
test('wrong reviewed commit, repository, attempt, ref or config refuses before network', async () => {
  for (const field of ['OPERATOR_RELEASE_APPROVED_SHA', 'OPERATOR_RELEASE_INTENT', 'GITHUB_REPOSITORY', 'GITHUB_RUN_ATTEMPT', 'GITHUB_REF']) {
    const fixture = metadata()
    await assert.rejects(prepareOperatorBudgetRelease(baseBytes, { ...env, [field]: 'unreviewed' }, { now, ownerHash, fetcher: fixture.fetcher }), /RELEASE_CONTEXT/)
    assert.equal(fixture.calls.length, 0)
  }
  const fixture = metadata()
  await assert.rejects(prepareOperatorBudgetRelease(Buffer.from(baseBytes + '\n'), env, { now, ownerHash, fetcher: fixture.fetcher }), /RELEASE_CONFIG_CHANGED/)
  assert.equal(fixture.calls.length, 0)
})
test('missing preview, split traffic and changed production fail without mutations', async () => {
  await assert.rejects(prepare(metadata({ changeSubdomain: value => { value.previews_enabled = false } })), /PREVIEW_NOT_ENABLED/)
  await assert.rejects(prepare(metadata({ changeDeployment: value => { value.deployments[0].versions[0].percentage = 50 } })), /TRAFFIC_UNVERIFIED/)
  await assert.rejects(prepare(metadata({ changeDeployment: (value, read) => { if (read > 1) value.deployments[0].id = id(4) } })), /PRODUCTION_CHANGED/)
})
test('wrong owner, nonlive ledger, unexpected resource or namespace drift refuses', async () => {
  for (const mutate of [
    value => { value.bindings[0].text = JSON.stringify({ accountId: id(20) }) },
    value => { value.bindings[1].text = 'sandbox' },
    value => { value.bindings.push({ name: 'UNREVIEWED', type: 'r2_bucket', bucket_name: 'private' }) },
    value => { value.bindings.find(row => row.name === 'ACCOUNT_ENTITLEMENTS').class_name = 'WrongClass' },
    value => { value.bindings.find(row => row.name === 'ACCOUNT_ENTITLEMENTS').namespace_id = '' },
    value => { value.bindings.find(row => row.name === 'GENERATION_LIMITER').simple.limit = 999 },
  ]) await assert.rejects(prepare(metadata({ changeSettings: mutate })))
})
test('HTTP failure, non-JSON and oversized settings fail before output', async () => {
  for (const response of [new Response('', { status: 403 }), new Response('{}'),
    Response.json({ success: true, result: { huge: 'x'.repeat(262145) } })]) {
    await assert.rejects(prepareOperatorBudgetRelease(baseBytes, env, { now, ownerHash, fetcher: async () => response }), /METADATA_UNAVAILABLE/)
  }
})
test('upload receipt rejects redirected host, unrelated worker, previous version and duplicates', async () => {
  const { receipt } = await prepare(metadata())
  assert.equal(readUploadedVersion(uploaded(), receipt).versionId, id(3))
  for (const changes of [{ preview_url: 'https://evil.example' }, { worker_name: 'other' }, { version_id: id(2) },
    { worker_name_overridden: true }, { wrangler_environment: 'staging' }])
    assert.throws(() => readUploadedVersion(uploaded(changes), receipt), /UPLOAD_UNVERIFIED/)
  assert.throws(() => readUploadedVersion(uploaded() + uploaded(), receipt), /UPLOAD_UNVERIFIED/)
})
test('uploaded preview verifies real HTTP response bytes while production remains unchanged', async () => {
  const dir = await mkdtemp(join(tmpdir(), 'worldifact-release-'))
  try {
    const files = new Map(), add = async (path, text, type) => {
      await mkdir(join(dir, path, '..'), { recursive: true }); await writeFile(join(dir, path), text)
      files.set('/' + path, { bytes: text, type })
    }
    await add('index.html', '<html><div id="root"></div></html>', 'text/html')
    await add('assets/app.js', 'window.synthetic = true', 'text/javascript')
    await add('assets/app.css', 'body{}', 'text/css')
    const foundation = []
    for (const path of ['apps/chess/index.html', 'apps/chess/guest.html', 'apps/iss/index.html', 'apps/terra/index.html']) {
      const bytes = '<html>synthetic foundation</html>'; await add(path, bytes, 'text/html')
      foundation.push({ path: '/' + path, bytes: Buffer.byteLength(bytes), sha256: createHash('sha256').update(bytes).digest('hex') })
    }
    await add('foundation-release.json', JSON.stringify({ files: foundation }), 'application/json')
    const fixture = metadata({ publicFiles: files, ledgerSecret: true }), { receipt } = await prepare(fixture)
    const verified = await verifyOperatorBudgetPreview(uploaded(), receipt, env, { fetcher: fixture.fetcher, now, dist: dir })
    assert.equal(verified.verifiedAssets, 8)
    assert.equal(verified.productionUnchanged, true)
    assert.equal(verified.liveOperatorRouteVerified, false)
    assert.equal(verified.runtimeLedgerModeVerified, false)
    assert.equal(verified.promoteArgv[3], id(3) + '@100%')
    assert.ok(fixture.calls.every(call => call.init.method === 'GET'))
    files.set('/assets/app.js', { bytes: 'wrong bytes', type: 'text/javascript' })
    await assert.rejects(verifyOperatorBudgetPreview(uploaded(), receipt, env, { fetcher: fixture.fetcher, now, dist: dir }), /bytes or MIME/)
  } finally { await rm(dir, { recursive: true, force: true }) }
})
test('expired or changed settings receipt cannot authorize preview promotion', async () => {
  const { receipt } = await prepare(metadata())
  await assert.rejects(verifyOperatorBudgetPreview(uploaded(), receipt, env, { now: () => now() + 1800000 }), /RECEIPT_UNVERIFIED/)
  const changed = metadata({ changeSettings: value => { value.bindings[2].text = 'changed-family-config' } })
  await assert.rejects(verifyOperatorBudgetPreview(uploaded(), receipt, env, { now, fetcher: changed.fetcher }), /PRODUCTION_CHANGED/)
  const changedRuntime = metadata({ changeVersion: value => { value.resources.script_runtime.limits = { cpu_ms: 300000 } } })
  await assert.rejects(verifyOperatorBudgetPreview(uploaded(), receipt, env, { now, fetcher: changedRuntime.fetcher }), /UPLOADED_RUNTIME_CHANGED/)
  const changedBinding = metadata({ changeVersion: value => { value.resources.bindings[2].text = 'wrong-config' } })
  await assert.rejects(verifyOperatorBudgetPreview(uploaded(), receipt, env, { now, fetcher: changedBinding.fetcher }), /UPLOADED_BINDINGS_CHANGED/)
  for (const changeVersion of [value => { delete value.metadata }, value => { value.metadata.created_on = '2026-10-20T10:00:00Z' },
    value => { value.annotations['workers/tag'] = 'operator-budget-unreviewed' }]) {
    await assert.rejects(verifyOperatorBudgetPreview(uploaded(), receipt, env, { now, fetcher: metadata({ changeVersion }).fetcher }), /PROVENANCE_UNVERIFIED/)
  }
})
test('tampered rollback/config and a deployment race cannot produce promotion commands', async () => {
  const { receipt } = await prepare(metadata())
  for (const patch of [{ rollbackArgv: ['wrangler', 'versions', 'deploy', id(9) + '@100%'] },
    { originalConfigSha256: 'a'.repeat(64) }, { preservingConfigSha256: 'a'.repeat(64) }, { migrationsSha256: 'a'.repeat(64) }]) {
    const fixture = metadata()
    await assert.rejects(verifyOperatorBudgetPreview(uploaded(), { ...receipt, ...patch }, env, { now, fetcher: fixture.fetcher }), /RECEIPT_UNVERIFIED/)
    assert.equal(fixture.calls.length, 0)
  }
  const racing = metadata({ changeDeployment: (value, read) => { if (read === 2) value.deployments[0].id = id(99) } })
  await assert.rejects(verifyOperatorBudgetPreview(uploaded(), receipt, env, { now, fetcher: racing.fetcher }), /PRODUCTION_CHANGED/)
})
test('rollback reconciliation survives receipt expiry, verifies exact version and health without writes', async () => {
  const fixture = metadata(), { receipt } = await prepare(fixture)
  const options = { now: () => now() + 1800000, fetcher: fixture.fetcher }
  const status = await inspectOperatorRelease(receipt, env, options)
  assert.equal(status.versionId, id(2)); assert.equal(status.settingsUnchanged, true)
  const verified = await verifyOperatorRelease(receipt, id(2), env, { ...options, rollback: true })
  assert.equal(verified.verified, true)
  assert.ok(fixture.calls.every(call => call.init.method === 'GET'))
  await assert.rejects(verifyOperatorRelease(receipt, id(3), env, { ...options, rollback: true }), /VERSION_INVALID/)
  const wrong = metadata({ changeDeployment: value => { value.deployments[0].versions[0].version_id = id(4) } })
  await assert.rejects(verifyOperatorRelease(receipt, id(2), env, { now, fetcher: wrong.fetcher, rollback: true }), /ACTIVE_VERSION_UNVERIFIED/)
})
test('only the exact existing private bucket binding is admitted or excluded from preserved settings hashes', async () => {
  const { receipt } = await prepare(metadata())
  assert.equal(receipt.previousLibraryBinding, false)
  const existing = await prepare(metadata({ libraryInitiallyExists: true }))
  assert.equal(existing.receipt.previousLibraryBinding, true)
  assert.equal(existing.receipt.bindingsSha256, receipt.bindingsSha256)
  assert.equal(existing.receipt.settingsSha256, receipt.settingsSha256)
  const added = metadata({ changeSettings: value => { value.bindings.unshift(clone(libraryBinding)); value.bindings.reverse() } })
  const inspected = await inspectOperatorRelease(receipt, env, { now, fetcher: added.fetcher })
  assert.equal(inspected.settingsUnchanged, true)
  assert.equal(inspected.ownerLibraryBindingPresent, true)
  for (const corrupt of [
    { ...libraryBinding, bucket_name: 'another-private-bucket' },
    { ...libraryBinding, type: 'plain_text', text: 'wrong-type' },
    { ...libraryBinding, jurisdiction: 'eu' },
    { ...libraryBinding, unknown: 'unreviewed-setting' },
  ]) {
    await assert.rejects(prepare(metadata({ changeSettings: value => { value.bindings.push(corrupt) } })), /LIBRARY_BINDING_UNVERIFIED/)
  }
  for (const changeVersion of [
    value => { value.resources.bindings = value.resources.bindings.filter(row => row.name !== libraryBinding.name) },
    value => { value.resources.bindings.find(row => row.name === libraryBinding.name).bucket_name = 'wrong-bucket' },
    value => { value.resources.bindings.push({ name: 'OTHER_BUCKET', type: 'r2_bucket', bucket_name: 'worldifact-artifacts' }) },
    value => { value.resources.bindings.find(row => row.name === 'OPENAI_API_KEY').name = 'LOST_SECRET' },
  ]) {
    await assert.rejects(verifyOperatorBudgetPreview(uploaded(), receipt, env, { now, fetcher: metadata({ changeVersion }).fetcher }), /(?:LIBRARY_BINDING_UNVERIFIED|UPLOADED_BINDINGS_CHANGED)/)
  }
})
test('secret ledger-mode metadata is preserved through release and rollback without asserting its runtime value', async () => {
  const fixture = metadata({ ledgerSecret: true }), { config, receipt } = await prepare(fixture)
  assert.equal(receipt.runtimeLedgerModeVerified, false)
  assert.ok(!JSON.stringify(config).includes('ACCOUNT_LEDGER_MODE'))
  const restored = await verifyOperatorRelease(receipt, id(2), env, { now, fetcher: fixture.fetcher, rollback: true })
  assert.equal(restored.verified, true)
  assert.equal(restored.runtimeLedgerModeVerified, false)
  const replaced = metadata({ ledgerSecret: true, changeSettings: value => { value.bindings[1] = { name: 'ACCOUNT_LEDGER_MODE', type: 'plain_text', text: 'live' } } })
  await assert.rejects(verifyOperatorRelease(receipt, id(2), env, { now, fetcher: replaced.fetcher, rollback: true }), /ACTIVE_VERSION_UNVERIFIED/)
  for (const row of [{ name: 'ACCOUNT_LEDGER_MODE', type: 'plain_text', text: 'sandbox' },
    { name: 'ACCOUNT_LEDGER_MODE', type: 'plain_text', text: 'LIVE' },
    { name: 'ACCOUNT_LEDGER_MODE', type: 'secret_key' }]) {
    await assert.rejects(prepare(metadata({ changeSettings: value => { value.bindings[1] = row } })), /LIVE_LEDGER_UNVERIFIED/)
  }
  await assert.rejects(inspectOperatorRelease({ ...receipt, runtimeLedgerModeVerified: true }, env, { now, fetcher: fixture.fetcher }), /RECEIPT_UNVERIFIED/)
})
