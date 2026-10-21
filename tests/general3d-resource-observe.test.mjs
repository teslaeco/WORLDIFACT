import test from 'node:test'
import assert from 'node:assert/strict'
import { constants, createDecipheriv, generateKeyPairSync, privateDecrypt } from 'node:crypto'
import { CURRENT_NAME, LEGACY_NAME, IMAGE, BILLING_START, BILLING_END, BILLING_ENDPOINTS, observeGeneral3dResources, main } from '../scripts/general3d-resource-observe.mjs'
import { GPU_CATALOG_PATH } from '../scripts/runpod-gpu-catalog-readonly.mjs'

const KEY = 'INERT_PRIVATE_RUNPOD_TOKEN_12345'
const current = { id: BILLING_ENDPOINTS[0].id, name: CURRENT_NAME, image: IMAGE, workers: { min: 0, max: 1, idleTimeout: 5 }, gpu: { count: 1 }, timeout: 1800000 }
const legacy = { ...current, id: BILLING_ENDPOINTS[1].id, name: LEGACY_NAME, image: IMAGE.replace('71ef', 'ffff') }
const workerData = { workers: [{ id: 'worker_12345', status: 'IDLE', env: { TOKEN: KEY } }], summary: { total: 1, idle: 1 }, pagination: { hasNextPage: false } }
const health = { workers: { running: 0, idle: 1 }, jobs: { inQueue: 0, inProgress: 0 } }
const catalog = { gpus: [{ name: 'NVIDIA H100 80GB', memory: 80, availability: 'HIGH', price: { serverless: 4.79 }, secret: KEY }] }
function billingFixture(endpointId) {
  const amounts = { totalAmount: 1.21, gpuAmount: 1.2, cpuAmount: 0, diskAmount: 0.01, feeAmount: 0 }
  return { records: [{ startTime: '2026-10-21T07:00:00Z', endTime: '2026-10-21T08:00:00Z', serverlessId: endpointId, ...amounts }],
    metadata: { query: { startTime: BILLING_START, endTime: BILLING_END, bucketSize: 'hour', serverlessId: endpointId }, recordCount: 1, uniqueServerlessCount: 1, totals: { ...amounts } } }
}
function fixture({ endpoints = [current, legacy], alter } = {}) {
  const calls = []
  const fetcher = async (url, options) => {
    assert.equal(options.method, 'GET'); assert.equal(options.redirect, 'error'); assert.equal('body' in options, false)
    assert.equal(options.headers.Authorization, 'Bearer ' + KEY)
    const parsed = new URL(url); assert.ok(['https://api.runpod.io', 'https://api.runpod.ai'].includes(parsed.origin))
    const path = parsed.pathname + parsed.search; calls.push({ origin: parsed.origin, path, method: options.method })
    let value
    if (path === '/v2/serverless') value = { endpoints: [...endpoints, { id: 'unrelated_endpoint', name: 'OTHER', env: { TOKEN: KEY } }], pagination: { hasNextPage: false, nextCursor: null } }
    else if (parsed.pathname === '/v2/billing/serverless') value = billingFixture(parsed.searchParams.get('serverlessId'))
    else if (path === GPU_CATALOG_PATH) value = structuredClone(catalog)
    else if (path.endsWith('/workers')) value = structuredClone(workerData)
    else if (path.endsWith('/health')) value = structuredClone(health)
    else value = structuredClone(endpoints.find(row => path.endsWith('/' + row.id)))
    if (alter) value = await alter(path, value)
    return value instanceof Response ? value : Response.json(value)
  }
  return { calls, run: () => observeGeneral3dResources(KEY, { fetcher, now: () => 1792568200000 }) }
}

test('fixed endpoints receive only identity-bound GETs and safe observations, never mutation or logs', async () => {
  const f = fixture(), report = await f.run()
  assert.equal(report.verified, true); assert.equal(report.resourcesChanged, 0); assert.equal(report.paidInference, 0)
  assert.equal(f.calls.length, 10); assert.ok(f.calls.every(row => row.method === 'GET' && !row.path.includes('/logs') && !row.path.endsWith('/run')))
  assert.equal(report.endpoints[0].configuration.minimumWorkers, 0)
  assert.equal(report.endpoints[0].configuration.executionTimeoutMs, 1800000)
  assert.equal(report.endpoints[1].workerObservation.summary.idle, 1)
  assert.equal(report.endpoints[1].health.jobs.inQueue, 0)
  assert.equal(report.quote.rates[0].priceUsdPerGpuHour, 4.79)
  assert.equal(report.quote.rates[0].fiveMinutesPerGpuUsd, 4.79 / 12)
  assert.equal(report.quote.actualInvoiceUsd, null)
  for (const secret of [KEY, 'unrelated_endpoint', 'TOKEN']) assert.equal(JSON.stringify(report).includes(secret), false)
})

test('complete inventory absence after cleanup is valid and never fabricates worker count or invoice', async () => {
  const f = fixture({ endpoints: [legacy] }), report = await f.run()
  assert.equal(report.verified, true); assert.equal(report.endpoints[0].status, 'ABSENT')
  assert.equal('workerObservation' in report.endpoints[0], false)
  assert.equal(f.calls.some(row => row.path.startsWith('/v2/serverless/' + current.id)), false)
})

test('changed names, IDs and images refuse before workers or health; unrelated endpoints remain untouched', async () => {
  for (const change of [row => { row.image = IMAGE.replace('71ef', 'eeee') }, row => { row.name = LEGACY_NAME }, row => { row.id = 'foreign_endpoint' }]) {
    const f = fixture({ alter: (path, value) => { if (path === '/v2/serverless/' + current.id) change(value); return value } })
    const report = await f.run(); assert.equal(report.verified, false); assert.equal(report.reason, 'OBSERVE_IDENTITY_UNVERIFIED')
    assert.equal(f.calls.some(row => row.path.endsWith('/workers') || row.path.endsWith('/health')), false)
  }
  for (const image of ['attacker.example/image', IMAGE.replace('71ef', 'eeee')]) {
    const f = fixture({ endpoints: [{ ...current, image }] }); assert.equal((await f.run()).verified, false); assert.equal(f.calls.length, 3)
  }
})

test('missing or contradictory pagination cannot establish endpoint absence', async () => {
  for (const pagination of [undefined, { hasNextPage: true }, { hasNextPage: false, nextCursor: 'private-next' }, { hasNextPage: 'false' }]) {
    const f = fixture({ alter: (path, value) => path === '/v2/serverless' ? { ...value, pagination } : value })
    const report = await f.run(); assert.equal(report.inventoryComplete, false); assert.deepEqual(report.endpoints, []); assert.equal(f.calls.length, 3)
    assert.equal(JSON.stringify(report).includes('private-next'), false)
  }
  const duplicate = fixture({ endpoints: [current, { ...current, id: 'duplicate_endpoint' }] }); assert.equal((await duplicate.run()).reason, 'OBSERVE_DUPLICATE_ENDPOINT_IDENTITY')
})

test('malformed or repeated inventory identities cannot establish verified absence', async () => {
  for (const endpoints of [[null], [{}], [{ id: 'valid_id', name: '' }], [{ id: '../foreign', name: 'OTHER' }], [legacy, legacy]]) {
    const f = fixture({ endpoints }), report = await f.run()
    assert.equal(report.verified, false); assert.equal(report.inventoryComplete, false); assert.deepEqual(report.endpoints, [])
    assert.equal(f.calls.length, 3)
  }
})

test('legacy images and tags remain observable by matching identity, with only their hash projected', async () => {
  for (const image of ['ghcr.io/teslaeco/legacy-worker:reviewed', 'docker.io/example/older-worker:v1', KEY]) {
    const f = fixture({ endpoints: [{ ...legacy, image }] }), report = await f.run()
    assert.equal(report.verified, true); const observed = report.endpoints[1]
    assert.equal(observed.name, LEGACY_NAME); assert.equal(observed.imageIdentityBasis, 'matching-inventory-and-detail')
    assert.match(observed.imageSha256, /^[a-f0-9]{64}$/); assert.equal(Object.hasOwn(observed, 'image'), false)
    assert.equal(JSON.stringify(report).includes(image), false)
  }
})

test('worker lists without pagination remain explicitly incomplete, not inferred from summary counters', async () => {
  const f = fixture({ alter: (path, value) => {
    if (path.endsWith('/workers')) { delete value.pagination; value.summary.total = 12; value.summary.ready = 1 }
    return value
  } }), report = await f.run()
  assert.equal(report.endpoints[0].workerObservation.complete, null)
  assert.equal(report.endpoints[0].workerObservation.observedCount, 1)
  assert.equal(report.endpoints[0].workerObservation.summary.total, 12)
  assert.equal(report.endpoints[0].workerObservation.summary.idle, 1)
  assert.equal(report.endpoints[0].workerObservation.summary.ready, 1)
})

test('worker pagination ambiguity is explicit while independent health stays readable', async () => {
  const f = fixture({ alter: (path, value) => path.endsWith('/workers') ? { ...value, pagination: { hasNextPage: true } } : value })
  const report = await f.run(); assert.equal(report.verified, false)
  assert.equal(report.endpoints[0].workerObservation, null); assert.equal(report.endpoints[0].workerReason, 'OBSERVE_WORKER_PAGINATION_UNVERIFIED')
  assert.equal(report.endpoints[0].health.jobs.inProgress, 0)
})

test('missing, malformed and string numbers stay unknown, including quote and worker statuses', async () => {
  const f = fixture({ alter: (path, value) => {
    if (path === '/v2/serverless/' + current.id) { value.workers = { min: '0', max: -1 }; value.gpu = {} }
    if (path.endsWith('/workers')) return { workers: [{ id: KEY, status: KEY }], summary: {}, pagination: { hasNextPage: false } }
    if (path.endsWith('/health')) return { workers: {}, jobs: { inQueue: '0', inProgress: -1 } }
    if (path === GPU_CATALOG_PATH) value.gpus[0].price.serverless = '4.79'
    return value
  } })
  const report = await f.run(), row = report.endpoints[0]
  assert.equal(row.configuration.minimumWorkers, null); assert.equal(row.configuration.maximumWorkers, null); assert.equal(row.configuration.gpuCountPerWorker, null)
  assert.equal(row.workerObservation.summary.idle, null); assert.equal(row.workerObservation.workers[0].status, 'UNKNOWN')
  assert.equal(row.health.jobs.inQueue, null); assert.equal(report.quote.rates[0].priceUsdPerGpuHour, null)
  assert.equal(report.quote.rates[0].fiveMinutesPerGpuUsd, null); assert.equal(JSON.stringify(report).includes(KEY), false)
})

test('redirects, reflected secrets, oversized JSON and invalid UTF8 fail with fixed diagnostics only', async () => {
  for (const response of [new Response(KEY, { status: 302, headers: { location: 'https://evil.invalid/?secret=' + KEY } }),
    new Response(KEY, { status: 403 }), Response.json({ secret: KEY + 'x'.repeat(2000001) }),
    new Response(new Uint8Array([255]), { headers: { 'content-type': 'application/json' } })]) {
    const f = fixture({ alter: () => response }), report = await f.run()
    assert.equal(report.verified, false); assert.equal(f.calls.length, 3)
    assert.equal(JSON.stringify(report).includes(KEY), false); assert.equal(JSON.stringify(report).includes('evil.invalid'), false)
  }
  const response = Response.json({}); Object.defineProperty(response, 'redirected', { value: true })
  const f = fixture({ alter: () => response }); assert.equal((await f.run()).reason, 'OBSERVE_REDIRECT_REFUSED')
})

test('CLI requires reviewed first-attempt main context before consulting secret or making a GET', async () => {
  const keys = generateKeyPairSync('rsa', { modulusLength: 3072 })
  const env = { GITHUB_REPOSITORY: 'teslaeco/WORLDIFACT', GITHUB_REF: 'refs/heads/main', GITHUB_EVENT_NAME: 'workflow_dispatch', GITHUB_RUN_ATTEMPT: '1',
    GITHUB_SHA: 'a'.repeat(40), REVIEWED_SHA: 'a'.repeat(40), GENERAL3D_RESOURCE_CONFIRMATION: 'OBSERVE-GENERAL3D-RESOURCES-GET-ONLY',
    RECEIPT_PUBLIC_KEY_B64: Buffer.from(keys.publicKey.export({ type: 'spki', format: 'pem' })).toString('base64') }
  let calls = 0, saved
  const dependencies = { observe: async () => { calls++; return { verified: true, readOnly: true } }, persist: async value => { saved = value }, output: () => {} }
  for (const change of [{ GITHUB_REF: 'refs/heads/branch' }, { GITHUB_RUN_ATTEMPT: '2' }, { REVIEWED_SHA: 'b'.repeat(40) }, { GITHUB_EVENT_NAME: 'push' }, { GENERAL3D_RESOURCE_CONFIRMATION: '' }])
    assert.equal(await main({ ...env, ...change }, dependencies), 1)
  assert.equal(calls, 0)
  assert.equal(await main({ ...env, RECEIPT_PUBLIC_KEY_B64: 'invalid' }, dependencies), 1)
  assert.equal(calls, 0)
  assert.equal(await main(env, dependencies), 0); assert.equal(calls, 1)
  assert.equal(saved.schema, 'worldifact-owner-account-encrypted-v1')
  assert.equal(Object.hasOwn(saved, 'verified'), false)
  const decode = field => Buffer.from(saved[field], 'base64')
  const key = privateDecrypt({ key: keys.privateKey, padding: constants.RSA_PKCS1_OAEP_PADDING, oaepHash: 'sha256' }, decode('wrappedKey'))
  const decipher = createDecipheriv('aes-256-gcm', key, decode('iv'))
  decipher.setAAD(decode('aad')); decipher.setAuthTag(decode('tag'))
  assert.deepEqual(JSON.parse(Buffer.concat([decipher.update(decode('ciphertext')), decipher.final()])), { verified: true, readOnly: true })
})

test('billing reads are limited to the two receipt-bound endpoints and one fixed day', async () => {
  const f = fixture(), report = await f.run()
  const reads = f.calls.filter(row => row.path.startsWith('/v2/billing/'))
  assert.equal(reads.length, 2)
  for (const [index, read] of reads.entries()) {
    const url = new URL(read.path, read.origin)
    assert.equal(url.pathname, '/v2/billing/serverless')
    assert.deepEqual(Object.fromEntries(url.searchParams), {
      startTime: BILLING_START, endTime: BILLING_END, bucketSize: 'hour', serverlessId: BILLING_ENDPOINTS[index].id,
    })
    const result = report.billing[index]
    assert.equal(result.verified, true)
    assert.equal(result.recordedEndpointCostUsd, 1.21)
    assert.equal(result.finalInvoiceUsd, null)
    assert.equal(result.provisional, true)
    assert.equal(result.reservationReleased, false)
    assert.equal(result.settlementPerformed, false)
    assert.equal(result.missingBucketsAreZero, false)
  }
  assert.notEqual(report.billing[0].scope, report.billing[1].scope)
})

test('empty billing, even with zero metadata, preserves unknown exposure and worker evidence', async () => {
  const f = fixture({ alter: (path, value) => {
    if (path.startsWith('/v2/billing/')) {
      value.records = []; value.metadata.recordCount = 0; value.metadata.uniqueServerlessCount = 0
      for (const key of Object.keys(value.metadata.totals)) value.metadata.totals[key] = 0
    }
    return value
  } }), report = await f.run()
  assert.equal(report.verified, false)
  assert.equal(report.endpoints[1].verified, true)
  assert.equal(report.endpoints[1].health.jobs.inProgress, 0)
  for (const row of report.billing) {
    assert.equal(row.reason, 'OBSERVE_BILLING_EMPTY')
    assert.equal(row.recordedEndpointCostUsd, null)
    assert.equal(row.reservationReleased, false)
  }
})

test('billing rejects wrong identities, partial metadata, unbounded windows and inconsistent amounts', async () => {
  const mutations = [
    value => { value.records[0].serverlessId = 'unrelated_endpoint' },
    value => { delete value.metadata.query.serverlessId },
    value => { value.metadata.query.bucketSize = 'day' },
    value => { value.metadata.query.startTime = '2026-10-20T00:00:00Z' },
    value => { value.metadata.recordCount = 2 },
    value => { value.metadata.uniqueServerlessCount = 2 },
    value => { delete value.metadata.totals },
    value => { value.records[0].gpuAmount = -1 },
    value => { value.records[0].totalAmount = '1.21' },
    value => { value.records[0].totalAmount = null },
    value => { value.records[0].totalAmount = 1000001 },
    value => { value.records[0].feeAmount = 1 },
    value => { value.records[0].totalAmount = 2 },
    value => { value.metadata.totals.totalAmount = 2 },
    value => { value.records[0].startTime = '2026-10-20T23:00:00Z' },
    value => { value.records[0].endTime = '2026-10-22T01:00:00Z' },
    value => { value.records[0].endTime = value.records[0].startTime },
    value => { value.records[0].endTime = '2026-10-21T09:00:00Z' },
    value => { value.records.push({ ...value.records[0] }); value.metadata.recordCount = 2 },
    value => { value.records = Array.from({ length: 49 }, () => ({ ...value.records[0] })); value.metadata.recordCount = 49 },
  ]
  for (const mutate of mutations) {
    const f = fixture({ alter: (path, value) => { if (path.startsWith('/v2/billing/')) mutate(value); return value } })
    const report = await f.run()
    assert.equal(report.verified, false)
    assert.equal(report.endpoints[0].verified, true)
    for (const row of report.billing) {
      assert.equal(row.verified, false)
      assert.equal(row.recordedEndpointCostUsd, null)
      assert.equal(row.finalInvoiceUsd, null)
    }
    assert.equal(JSON.stringify(report).includes('unrelated_endpoint'), false)
  }
})

test('billing authentication failures cannot discard successful inventory or reveal raw errors', async () => {
  const f = fixture({ alter: (path, value) => path.startsWith('/v2/billing/') ? new Response(KEY, { status: 403 }) : value })
  const report = await f.run()
  assert.equal(report.inventoryComplete, true)
  assert.equal(report.endpoints[0].verified, true)
  assert.equal(report.quote.verified, true)
  assert.equal(report.billing[0].reason, 'OBSERVE_HTTP_NOT_OK')
  assert.equal(report.billing[1].recordedEndpointCostUsd, null)
  assert.equal(JSON.stringify(report).includes(KEY), false)
})

test('safe worker timing is optional and does not equate API IDLE with no billing', async () => {
  const f = fixture({ alter: (path, value) => {
    if (path.endsWith('/workers')) Object.assign(value.workers[0], {
      gpuCount: 1, uptimeSeconds: 47, startedAt: '2026-10-21T07:00:00Z', isStale: false, privateAddress: KEY,
    })
    return value
  } }), report = await f.run(), observation = report.endpoints[0].workerObservation
  assert.equal(observation.workers[0].gpuCount, 1)
  assert.equal(observation.workers[0].uptimeSeconds, 47)
  assert.equal(observation.workers[0].startedAt, '2026-10-21T07:00:00.000Z')
  assert.equal(observation.workers[0].isStale, false)
  assert.match(observation.idleBillingInterpretation, /UNKNOWN/)
  assert.equal(JSON.stringify(report).includes(KEY), false)
})
