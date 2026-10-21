import test from 'node:test'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import { join, resolve } from 'node:path'
import { tmpdir } from 'node:os'
import { pathToFileURL } from 'node:url'
import { operatorStagingSource, verifyOperatorReleaseStaging } from '../scripts/verify-operator-release-staging.mjs'

const versionId = '11111111-1111-4111-8111-111111111111'
const env = { GITHUB_REPOSITORY: 'teslaeco/WORLDIFACT', GITHUB_REF: 'refs/heads/main', GITHUB_EVENT_NAME: 'workflow_dispatch', GITHUB_RUN_ATTEMPT: '1',
  GITHUB_RUN_ID: '40000000001', GITHUB_SHA: 'a'.repeat(40), OPERATOR_RELEASE_APPROVED_SHA: 'a'.repeat(40),
  OPERATOR_RELEASE_APPROVAL: 'PREPARE-OPERATOR-BUDGET-RELEASE', OPERATOR_RELEASE_INTENT: 'OPERATOR-BUDGET-AND-OWNER-PRIVATE-LIBRARY',
  CLOUDFLARE_ACCOUNT_ID: 'b'.repeat(32), CLOUDFLARE_API_TOKEN: 'synthetic-cloudflare-token-never-sent' }
const hash = value => createHash('sha256').update(value).digest('hex')
async function assetsFixture() {
  const dist = await mkdtemp(join(tmpdir(), 'worldifact-staging-test-')), files = new Map()
  async function add(path, bytes, mime) {
    await mkdir(join(dist, path, '..'), { recursive: true }); await writeFile(join(dist, path), bytes)
    files.set('/' + path, { bytes, mime })
  }
  await add('index.html', '<html><div id="root">Reviewed app</div></html>', 'text/html')
  await add('assets/app.js', 'window.reviewedBuild = true', 'text/javascript')
  await add('assets/app.css', 'body{color:black}', 'text/css')
  const foundation = []
  for (const path of ['apps/chess/index.html', 'apps/chess/guest.html', 'apps/iss/index.html', 'apps/terra/index.html']) {
    const bytes = '<html>Reviewed foundation</html>'; await add(path, bytes, 'text/html')
    foundation.push({ path: '/' + path, bytes: Buffer.byteLength(bytes), sha256: hash(bytes) })
  }
  await add('foundation-release.json', JSON.stringify({ files: foundation }), 'application/json')
  return { dist, files, cleanup: () => rm(dist, { recursive: true, force: true }) }
}
async function runner(options = {}) {
  const files = await assetsFixture(), calls = [], configs = []
  let stopped = 0, started = 0, source, entry, clock = Date.now()
  const dependencies = { dist: files.dist, versionId, now: () => clock,
    startPreview: async (path, settings) => {
      started++; entry = path
      assert.equal(settings.local, false); assert.equal(settings.logLevel, 'none')
      source = await readFile(path, 'utf8')
      const config = JSON.parse(await readFile(settings.config, 'utf8')); configs.push(config)
      const wrapper = (await import(pathToFileURL(path))).default
      const ASSETS = { async fetch(request) {
        assert.equal(request.headers.has('X-WORLDIFACT-Release-Staging-Proof'), false)
        const path = new URL(request.url).pathname, file = files.files.get(path) ?? files.files.get('/index.html')
        return new Response(options.corruptAsset && path === '/assets/app.js' ? 'changed' : file.bytes, { headers: { 'Content-Type': file.mime } })
      } }
      const privateEnv = { ASSETS, OPENAI_API_KEY: 'must-never-reach-application', ENABLE_PAID_GENERATION: 'true', PUBLIC_PILOT: 'true',
        get GENERATION_BUDGET() { throw new Error('production account was touched') }, get OWNER_MODEL_ARTIFACTS() { throw new Error('R2 was touched') } }
      return { async fetch(path, init) {
        calls.push({ path, method: init.method, headers: init.headers })
        const response = await wrapper.fetch(new Request('https://real-session.invalid' + path, init), privateEnv)
        if (options.badHealth && path === '/api/health') return Response.json({ mode: 'READY', generationReady: true })
        return response
      }, async stop() { stopped++; if (options.stopFailure) throw new Error('private stop diagnostic'); if (options.expireOnStop) clock += 480000 } }
    } }
  return { ...files, calls, configs, source: () => source, entry: () => entry, stopped: () => stopped, started: () => started,
    run: (changes = {}, extra = {}) => verifyOperatorReleaseStaging({ ...env, ...changes }, { ...dependencies, ...extra }) }
}

test('real application default plus exact built HTTP assets passes staging only after preview shutdown', async () => {
  const r = await runner()
  try {
    const evidence = await r.run()
    assert.equal(r.stopped(), 1); assert.equal(evidence.previewStopped, true)
    assert.equal(evidence.verifiedAssets, 8); assert.ok(evidence.htmlRoutes > 5)
    assert.equal(evidence.mode, 'DEMO'); assert.equal(evidence.generationReady, false)
    assert.equal(evidence.versionId, versionId); assert.equal(evidence.uploadedVersionHttpVerified, false)
    assert.equal(evidence.liveOperatorRouteVerified, false); assert.equal(evidence.productionBindings, false)
    assert.equal(evidence.providerCalls, 0); assert.equal(evidence.githubSha, env.GITHUB_SHA)
    assert.match(evidence.sourceWorkerSha256, /^[a-f0-9]{64}$/)
    assert.ok(r.calls.every(call => call.method === 'GET'))
    assert.ok(r.calls.every(call => !call.path.startsWith('/api/') || call.path === '/api/health'))
    const config = r.configs[0]
    assert.equal(config.name, 'worldifact-release-staging-' + env.GITHUB_RUN_ID)
    assert.deepEqual(Object.keys(config).sort(), ['assets', 'compatibility_date', 'main', 'name', 'observability'])
    assert.equal(config.assets.directory, r.dist); assert.equal(config.assets.run_worker_first, true)
    assert.equal(r.source().includes(env.CLOUDFLARE_API_TOKEN), false)
    assert.equal(r.source().includes('export {'), false)
    assert.equal(JSON.stringify(evidence).includes(r.calls[0].headers['X-WORLDIFACT-Release-Staging-Proof']), false)
    await assert.rejects(readFile(r.entry()), { code: 'ENOENT' })
  } finally { await r.cleanup() }
})

test('staging wrapper denies wrong proof, mutations, other APIs, queries and expired capabilities', async () => {
  const directory = await mkdtemp(join(tmpdir(), 'worldifact-staging-wrapper-')), proof = 'd'.repeat(64)
  try {
    const path = join(directory, 'guard.mjs')
    await writeFile(path, operatorStagingSource(resolve('server/worker.ts'), proof, Date.now() + 60000))
    const app = (await import(pathToFileURL(path))).default
    const bindings = new Proxy({}, { get() { throw new Error('Denied request accessed a binding') } })
    for (const [method, path, currentProof] of [['POST', '/', proof], ['GET', '/api/studio', proof], ['GET', '/api', proof],
      ['GET', '/api/health?force=1', proof], ['GET', '/', 'wrong']]) {
      const response = await app.fetch(new Request('https://staging.invalid' + path, { method, headers: { 'X-WORLDIFACT-Release-Staging-Proof': currentProof } }), bindings)
      assert.equal(response.status, 403)
    }
    const expired = join(directory, 'expired.mjs')
    await writeFile(expired, operatorStagingSource(resolve('server/worker.ts'), proof, Date.now() - 1))
    const expiredApp = (await import(pathToFileURL(expired))).default
    assert.equal((await expiredApp.fetch(new Request('https://staging.invalid/', { headers: { 'X-WORLDIFACT-Release-Staging-Proof': proof } }), bindings)).status, 403)
  } finally { await rm(directory, { recursive: true, force: true }) }
})

test('remote transport adapter cannot send non-GET requests, foreign origins, queries or unrelated APIs', async () => {
  for (const [url, method] of [['https://other.invalid/', 'GET'], ['https://worldifact.xodobrox.workers.dev/', 'POST'],
    ['https://worldifact.xodobrox.workers.dev/api/studio', 'GET'], ['https://worldifact.xodobrox.workers.dev/?token=x', 'GET'],
    ['https://worldifact.xodobrox.workers.dev/#fragment', 'GET']]) {
    const r = await runner()
    try {
      await assert.rejects(r.run({}, { checkRelease: async (_, { fetcher }) => fetcher(url, { method }) }), /RELEASE_STAGING_ROUTE_REFUSED/)
      assert.equal(r.calls.length, 0); assert.equal(r.stopped(), 1)
    } finally { await r.cleanup() }
  }
})

test('mismatched asset bytes, fabricated readiness and failed shutdown never authorize promotion', async () => {
  for (const options of [{ corruptAsset: true }, { badHealth: true }, { stopFailure: true }, { expireOnStop: true }]) {
    const r = await runner(options)
    try { await assert.rejects(r.run(), /RELEASE_STAGING_/); assert.equal(r.stopped(), 1) }
    finally { await r.cleanup() }
  }
  const r = await runner()
  try {
    await assert.rejects(r.run({}, { checkRelease: async () => ({ origin: 'https://worldifact.xodobrox.workers.dev', versionId, verifiedAssets: 8, htmlRoutes: 10 }) }), /CHECK_UNCONFIRMED/)
    assert.equal(r.stopped(), 1)
  } finally { await r.cleanup() }
})

test('verification timeout aborts further requests and stops the preview', async () => {
  const r = await runner()
  try {
    await assert.rejects(r.run({}, { checkTimeoutMs: 10, checkRelease: async () => new Promise(() => {}) }), /CHECK_UNCONFIRMED/)
    assert.equal(r.stopped(), 1)
  } finally { await r.cleanup() }
})

test('unreviewed context or candidate identity fails before starting a remote session', async () => {
  for (const change of [{ GITHUB_REF: 'refs/heads/test' }, { GITHUB_RUN_ATTEMPT: '2' }, { OPERATOR_RELEASE_APPROVED_SHA: 'b'.repeat(40) },
    { GITHUB_EVENT_NAME: 'push' }, { OPERATOR_RELEASE_INTENT: 'other' }]) {
    const r = await runner()
    try { await assert.rejects(r.run(change), /CONTEXT_UNVERIFIED/); assert.equal(r.started(), 0) }
    finally { await r.cleanup() }
  }
  const r = await runner()
  try { await assert.rejects(r.run({}, { versionId: 'fabricated' }), /CONTEXT_UNVERIFIED/); assert.equal(r.started(), 0) }
  finally { await r.cleanup() }
})
