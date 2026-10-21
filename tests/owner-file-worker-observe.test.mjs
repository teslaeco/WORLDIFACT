import test from 'node:test'
import assert from 'node:assert/strict'
import { constants, createDecipheriv, createHash, generateKeyPairSync, privateDecrypt } from 'node:crypto'
import { readFile } from 'node:fs/promises'
import { GRAPHQL_ENDPOINT, WORKER_QUERY, WINDOW_START, WINDOW_END, RESPONSE_LIMIT_BYTES, REPORT_FILE,
  observationSummary, settingsSummary, main } from '../scripts/observe-owner-file-worker.mjs'

const TOKEN = 'INERT_CLOUDFLARE_OBSERVATION_TOKEN_123456'
const PRIVATE = 'INERT_UPSTREAM_PRIVATE_BODY_AND_RAW_EXCEPTION'
const SETTINGS_PRIVATE = 'INERT_SETTINGS_BINDING_AND_SECRET_SEED'
const keys = generateKeyPairSync('rsa', { modulusLength: 3072 })
const env = {
  GITHUB_REPOSITORY: 'teslaeco/WORLDIFACT', GITHUB_REF: 'refs/heads/main', GITHUB_EVENT_NAME: 'workflow_dispatch',
  GITHUB_RUN_ATTEMPT: '1', GITHUB_RUN_ID: '40000000005', GITHUB_SHA: 'a'.repeat(40), REVIEWED_SHA: 'a'.repeat(40),
  OWNER_FILE_WORKER_CONFIRMATION: 'READ-OWNER-FILE-WORKER',
  CLOUDFLARE_ACCOUNT_ID: 'b'.repeat(32), CLOUDFLARE_API_TOKEN: TOKEN,
  RECEIPT_PUBLIC_KEY_B64: Buffer.from(keys.publicKey.export({ type: 'spki', format: 'pem' })).toString('base64'),
}
const SETTINGS_ENDPOINT = `https://api.cloudflare.com/client/v4/accounts/${env.CLOUDFLARE_ACCOUNT_ID}/workers/scripts/worldifact/settings`
const row = () => ({ dimensions: { status: 'success' }, sum: { requests: 17, errors: 0, subrequests: 34 },
  quantiles: { cpuTimeP99: 206, memoryUsageBytesP99: 96 * 1024 * 1024 } })
const payload = (rows = [row()]) => ({ data: { viewer: { accounts: [{ workersInvocationsAdaptive: rows }] } }, errors: null })
const settingsPayload = () => ({ success: true, errors: [], result: {
  limits: { cpu_ms: 30000, subrequests: 50 }, compatibility_date: '2026-10-20', compatibility_flags: ['nodejs_compat'],
  bindings: [{ type: 'plain_text', name: 'PRIVATE_KEY', text: SETTINGS_PRIVATE }], vars: { PRIVATE: SETTINGS_PRIVATE }, secret: SETTINGS_PRIVATE,
} })
const publicFields = ['customerRecordsChanged', 'encryptedEvidence', 'providerCalls', 'readOnly', 'status', 'verified']
const publicStatuses = new Set([
  'OWNER_FILE_WORKER_OBSERVED', 'OWNER_FILE_WORKER_NO_DATA', 'OWNER_FILE_WORKER_CONTEXT_INVALID',
  'OWNER_FILE_WORKER_ACCESS_UNAVAILABLE', 'OWNER_FILE_WORKER_HTTP_UNAVAILABLE', 'OWNER_FILE_WORKER_GRAPHQL_UNAVAILABLE',
  'OWNER_FILE_WORKER_RESPONSE_UNVERIFIED', 'OWNER_FILE_WORKER_RESPONSE_TOO_LARGE', 'OWNER_FILE_WORKER_READ_TIMEOUT',
  'OWNER_FILE_WORKER_REQUEST_UNAVAILABLE', 'OWNER_FILE_WORKER_REDIRECT_REFUSED', 'OWNER_FILE_WORKER_EVIDENCE_UNAVAILABLE',
])

function unseal(envelope) {
  const decode = field => Buffer.from(envelope[field], 'base64')
  const key = privateDecrypt({ key: keys.privateKey, padding: constants.RSA_PKCS1_OAEP_PADDING, oaepHash: 'sha256' }, decode('wrappedKey'))
  const decipher = createDecipheriv('aes-256-gcm', key, decode('iv'))
  decipher.setAAD(decode('aad')); decipher.setAuthTag(decode('tag'))
  try { return JSON.parse(Buffer.concat([decipher.update(decode('ciphertext')), decipher.final()]).toString('utf8')) }
  finally { key.fill(0) }
}

function assertPublic(output) {
  assert.equal(output.length, 1)
  const value = output[0]
  assert.deepEqual(Object.keys(value).sort(), publicFields)
  assert.ok(publicStatuses.has(value.status))
  assert.equal(typeof value.verified, 'boolean')
  assert.equal(typeof value.encryptedEvidence, 'boolean')
  assert.equal(value.readOnly, true)
  assert.equal(value.providerCalls, 0)
  assert.equal(value.customerRecordsChanged, false)
  for (const sensitive of [TOKEN, PRIVATE, SETTINGS_PRIVATE, env.CLOUDFLARE_ACCOUNT_ID, 'cpuTimeP99', 'memoryUsageBytesP99', 'cpu_ms', 'totalRequests', 'httpStatus'])
    assert.equal(JSON.stringify(value).includes(sensitive), false)
}

function fixture({ reply = async () => Response.json(payload()), settingsReply = async () => Response.json(settingsPayload()) } = {}) {
  const calls = [], saved = [], output = []
  const dependencies = {
    fetcher: async (url, init) => { calls.push({ url: String(url), init }); return url === SETTINGS_ENDPOINT ? settingsReply(url, init) : reply(url, init) },
    persist: async (name, value) => { assert.equal(name, REPORT_FILE); saved.push(value) },
    output: value => { output.push(value) },
    now: () => Date.parse('2026-10-21T13:02:00Z'),
  }
  return { calls, saved, output, dependencies,
    run: (changes = {}, overrides = {}) => main({ ...env, ...changes }, { ...dependencies, ...overrides }) }
}

test('one fixed GraphQL POST and settings GET seal only allowed evidence bound to the reviewed run', async () => {
  assert.equal(GRAPHQL_ENDPOINT, 'https://api.cloudflare.com/client/v4/graphql')
  assert.equal(WINDOW_START, '2026-10-21T12:57:00Z')
  assert.equal(WINDOW_END, '2026-10-21T13:01:00Z')
  assert.equal(RESPONSE_LIMIT_BYTES, 128 * 1024)
  assert.equal(REPORT_FILE, 'owner-file-worker-observation.sealed.json')
  assert.match(WORKER_QUERY.trim(), /^query\b/)
  assert.match(WORKER_QUERY, /workersInvocationsAdaptive\s*\(\s*limit:\s*100\b/)
  assert.match(WORKER_QUERY, /scriptName:\s*"worldifact"/)
  assert.match(WORKER_QUERY, /sum\s*\{\s*requests errors subrequests\s*\}/)
  assert.match(WORKER_QUERY, /quantiles\s*\{\s*cpuTimeP99 memoryUsageBytesP99\s*\}/)
  assert.ok(WORKER_QUERY.includes(WINDOW_START) && WORKER_QUERY.includes(WINDOW_END))
  assert.doesNotMatch(WORKER_QUERY, /\b(?:mutation|subscription|__schema|__type|durationP99)\b/)
  const body = { ...payload(), extensions: { private: PRIVATE, token: TOKEN } }
  const f = fixture({ reply: async () => Response.json(body) })
  assert.equal(await f.run({
    CLOUDFLARE_API_HOST: 'https://unrelated.invalid', WORKER_NAME: 'another-worker',
    WINDOW_START: '2020-01-01T00:00:00Z', WINDOW_END: '2030-01-01T00:00:00Z', QUERY: 'mutation { forbidden }',
  }), 0)
  assert.equal(f.calls.length, 2)
  const { url, init } = f.calls[0], headers = new Headers(init.headers)
  assert.equal(url, GRAPHQL_ENDPOINT)
  assert.equal(init.method, 'POST'); assert.equal(init.redirect, 'error'); assert.equal(init.credentials, 'omit')
  assert.ok(init.signal instanceof AbortSignal)
  assert.equal(headers.get('Authorization'), 'Bearer ' + TOKEN)
  assert.equal(headers.get('Content-Type'), 'application/json')
  assert.equal(headers.get('Accept'), 'application/json')
  assert.equal(headers.has('Cookie'), false)
  assert.deepEqual(JSON.parse(init.body), { query: WORKER_QUERY, variables: { accountTag: env.CLOUDFLARE_ACCOUNT_ID } })
  const settingsRequest = f.calls[1]
  assert.equal(settingsRequest.url, SETTINGS_ENDPOINT)
  assert.equal(settingsRequest.init.method, 'GET'); assert.equal(settingsRequest.init.redirect, 'error')
  assert.equal(settingsRequest.init.credentials, 'omit'); assert.equal(settingsRequest.init.body, undefined)
  assert.equal(settingsRequest.init.signal, init.signal, 'Both complete responses share one 25-second deadline')
  assert.deepEqual([...new Headers(settingsRequest.init.headers)], [['accept', 'application/json'], ['authorization', 'Bearer ' + TOKEN]])
  assert.equal(f.saved.length, 1)
  const envelope = f.saved[0], report = unseal(envelope)
  assert.equal(report.revision, 'worldifact-owner-file-worker-observation-v2')
  assert.equal(envelope.schema, 'worldifact-owner-account-encrypted-v1')
  assert.equal(envelope.cipher, 'AES-256-GCM'); assert.equal(envelope.wrapping, 'RSA-OAEP-SHA256')
  assert.equal(report.githubRunId, env.GITHUB_RUN_ID); assert.equal(report.githubSha, env.GITHUB_SHA)
  assert.equal(report.query.sha256, createHash('sha256').update(WORKER_QUERY).digest('hex'))
  assert.equal(report.query.scriptName, 'worldifact')
  assert.deepEqual(report.window, { start: WINDOW_START, end: WINDOW_END })
  assert.equal(report.scope, 'whole-worker-aggregates; not per-account or per-request evidence')
  assert.equal(report.diagnosisConfirmed, false); assert.equal(report.samplingAndAggregationMayApply, true)
  assert.equal(report.resourceCause, 'NOT_ESTABLISHED')
  assert.equal(report.cpuTimeP99Unit, 'NOT_CONFIRMED')
  assert.equal(report.memoryMetricScope, 'shared-isolate memory; not per-request evidence')
  assert.equal(report.settingsScope, 'script-settings; active-version identity not verified')
  assert.equal(report.analyticsRequests, 1); assert.equal(report.settingsRequests, 1)
  assert.equal(report.response.httpStatus, 200); assert.equal(report.response.complete, true)
  assert.deepEqual(JSON.parse(Buffer.from(report.response.bodyBase64, 'base64').toString()), body)
  assert.deepEqual(report.summary, observationSummary(body))
  assert.deepEqual(report.settings, { status: 'OWNER_FILE_WORKER_OBSERVED', verified: true,
    limits: { cpu_ms: { status: 'EXPLICIT', value: 30000 }, subrequests: { status: 'EXPLICIT', value: 50 } },
    compatibility_date: '2026-10-20', compatibility_flags: ['nodejs_compat'] })
  for (const value of [SETTINGS_PRIVATE, 'bindings', 'vars', 'PRIVATE_KEY']) assert.equal(JSON.stringify(report).includes(value), false)
  for (const value of [TOKEN, PRIVATE, env.GITHUB_SHA, env.GITHUB_RUN_ID, 'bodyBase64', 'cpuTimeP99'])
    assert.equal(JSON.stringify(envelope).includes(value), false)
  const tampered = { ...envelope }, ciphertext = Buffer.from(envelope.ciphertext, 'base64')
  ciphertext[0] ^= 1; tampered.ciphertext = ciphertext.toString('base64')
  assert.throws(() => unseal(tampered), 'The run/SHA and private payload must be authenticated, not merely encoded')
  assertPublic(f.output)
  assert.equal(f.output[0].status, 'OWNER_FILE_WORKER_OBSERVED')
})

test('context, first attempt, reviewed main, credentials and recipient are checked before any fetch', async () => {
  const changes = [
    { GITHUB_REPOSITORY: 'fork/WORLDIFACT' }, { GITHUB_REF: 'refs/heads/unreviewed' },
    { GITHUB_EVENT_NAME: 'push' }, { GITHUB_RUN_ATTEMPT: '2' }, { GITHUB_RUN_ATTEMPT: '01' },
    { GITHUB_RUN_ID: '' }, { GITHUB_RUN_ID: '123' }, { GITHUB_RUN_ID: 'x'.repeat(12) },
    { GITHUB_RUN_ID: '1'.repeat(21) }, { GITHUB_SHA: 'bad', REVIEWED_SHA: 'bad' },
    { GITHUB_SHA: '0'.repeat(40), REVIEWED_SHA: '0'.repeat(40) },
    { REVIEWED_SHA: 'c'.repeat(40) }, { OWNER_FILE_WORKER_CONFIRMATION: '' },
    { CLOUDFLARE_ACCOUNT_ID: '' }, { CLOUDFLARE_ACCOUNT_ID: '../another-account' },
    { CLOUDFLARE_API_TOKEN: '' }, { CLOUDFLARE_API_TOKEN: 'a'.repeat(19) },
    { CLOUDFLARE_API_TOKEN: 'a'.repeat(257) }, { RECEIPT_PUBLIC_KEY_B64: 'invalid' },
    { RECEIPT_PUBLIC_KEY_B64: Buffer.from('not a public key').toString('base64') },
  ]
  for (const change of changes) {
    const f = fixture()
    assert.equal(await f.run(change), 1, Object.keys(change).join(', '))
    assert.equal(f.calls.length, 0)
    if (f.saved.length) {
      assert.equal(f.saved.length, 1)
      const report = unseal(f.saved[0])
      assert.equal(report.githubRunId, null); assert.equal(report.githubSha, null)
      assert.equal(report.analyticsRequests, 0); assert.equal(report.response, null)
      assert.equal(report.settingsRequests, 0); assert.equal(report.settings, null)
    }
    assertPublic(f.output); assert.equal(f.output[0].verified, false)
  }
  const future = fixture()
  assert.equal(await future.run({}, { now: () => Date.parse(WINDOW_END) - 1 }), 1)
  assert.equal(future.calls.length, 0)
})

test('HTTP 200 errors, missing account scope and malformed aggregates cannot prove a healthy Worker', async () => {
  const invalid = [
    { ...payload(), errors: [{ message: PRIVATE, extensions: { token: TOKEN } }] },
    { data: { viewer: { accounts: [] } }, errors: null },
    { data: { viewer: { accounts: [{ workersInvocationsAdaptive: [] }, { workersInvocationsAdaptive: [] }] } }, errors: null },
    { data: { viewer: { accounts: [{}] } }, errors: null },
    payload([{ ...row(), sum: { requests: '17', errors: 0 } }]),
    payload([{ ...row(), sum: { requests: 17, errors: -1 } }]),
    payload([{ ...row(), dimensions: { status: PRIVATE + '\n' } }]),
    payload([{ ...row(), sum: { ...row().sum, subrequests: false } }]),
    payload([{ ...row(), quantiles: { ...row().quantiles, memoryUsageBytesP99: -1 } }]),
    payload([{ ...row(), quantiles: { cpuTimeP99: 206 } }]),
  ]
  for (const body of invalid) {
    assert.throws(() => observationSummary(body))
    const f = fixture({ reply: async () => Response.json(body) })
    assert.equal(await f.run(), 1)
    assert.equal(f.calls.length, 2); assertPublic(f.output)
    assert.equal(f.output[0].verified, false)
  }
})

test('empty data is explicit NO_DATA and exactly 100 rows remains potentially truncated; a 101st row is refused', async () => {
  const empty = fixture({ reply: async () => Response.json(payload([])) })
  assert.equal(await empty.run(), 0); assertPublic(empty.output)
  assert.equal(empty.output[0].status, 'OWNER_FILE_WORKER_NO_DATA')
  const emptyReport = unseal(empty.saved[0])
  assert.equal(emptyReport.summary.rowCount, 0)
  assert.equal(emptyReport.diagnosisConfirmed, false)
  assert.equal(emptyReport.samplingAndAggregationMayApply, true)
  const hundred = payload(Array.from({ length: 100 }, row))
  const summary = observationSummary(hundred)
  assert.equal(summary.rowCount, 100); assert.equal(summary.rowLimit, 100); assert.equal(summary.mayBeTruncated, true)
  const oversized = fixture({ reply: async () => Response.json(payload(Array.from({ length: 101 }, row))) })
  assert.equal(await oversized.run(), 1); assert.equal(oversized.calls.length, 2)
  assertPublic(oversized.output); assert.equal(oversized.output[0].verified, false)
  const unavailableQuantiles = observationSummary(payload([{ ...row(), quantiles: { cpuTimeP99: null, memoryUsageBytesP99: null } }]))
  assert.equal(unavailableQuantiles.rows[0].cpuTimeP99, null)
  assert.equal(unavailableQuantiles.rows[0].memoryUsageBytesP99, null)
})

test('settings project only explicit limits and compatibility fields without inventing defaults or accepting invalid counters', () => {
  const absent = settingsSummary({ success: true, result: {} })
  assert.equal(absent.verified, true)
  assert.deepEqual(absent.limits, { cpu_ms: { status: 'NOT_EXPLICIT', value: null }, subrequests: { status: 'NOT_EXPLICIT', value: null } })
  assert.equal(absent.compatibility_date, null); assert.equal(absent.compatibility_flags, null)
  const zero = settingsSummary({ success: true, result: { limits: { cpu_ms: 0, subrequests: 0 }, compatibility_flags: [] } })
  assert.equal(zero.verified, true)
  assert.deepEqual(zero.limits, { cpu_ms: { status: 'EXPLICIT', value: 0 }, subrequests: { status: 'EXPLICIT', value: 0 } })
  assert.deepEqual(zero.compatibility_flags, [])
  for (const name of ['cpu_ms', 'subrequests']) for (const value of [null, false, '30000', -1, 1.5, Number.MAX_SAFE_INTEGER + 1]) {
    const projected = settingsSummary({ success: true, result: { limits: { [name]: value } } })
    assert.equal(projected.verified, false)
    assert.equal(projected.status, 'OWNER_FILE_WORKER_RESPONSE_UNVERIFIED')
    assert.deepEqual(projected.limits[name], { status: 'INVALID', value: null })
  }
  assert.equal(settingsSummary({ success: true, result: { limits: null } }).verified, false)
  assert.equal(settingsSummary({ success: true, result: { compatibility_date: '2026-02-30' } }).verified, false)
  assert.equal(settingsSummary({ success: true, result: { compatibility_flags: [SETTINGS_PRIVATE] } }).verified, false)
})

test('settings refusal, malformed bodies and redirects preserve analytics but never persist raw settings or request broader access', async () => {
  const cases = [
    () => new Response(SETTINGS_PRIVATE, { status: 403 }),
    () => new Response(SETTINGS_PRIVATE, { status: 503 }),
    () => new Response(SETTINGS_PRIVATE, { status: 302, headers: { Location: 'https://unrelated.invalid/' + TOKEN } }),
    () => { const response = Response.json(settingsPayload()); Object.defineProperty(response, 'redirected', { value: true }); return response },
    () => new Response('{"private":"' + SETTINGS_PRIVATE, { headers: { 'Content-Type': 'application/json' } }),
    () => Response.json({ success: false, errors: [{ message: SETTINGS_PRIVATE }] }),
    () => Response.json({ success: true, errors: [], result: { limits: { cpu_ms: SETTINGS_PRIVATE }, bindings: [SETTINGS_PRIVATE] } }),
  ]
  for (const settingsReply of cases) {
    const f = fixture({ settingsReply })
    assert.equal(await f.run(), 1)
    assert.deepEqual(f.calls.map(call => [call.url, call.init.method]), [[GRAPHQL_ENDPOINT, 'POST'], [SETTINGS_ENDPOINT, 'GET']])
    const report = unseal(f.saved[0])
    assert.deepEqual(report.summary, observationSummary(payload()))
    assert.equal(report.verified, false); assert.equal(report.settings.verified, false)
    assert.equal(report.diagnosisConfirmed, false); assert.equal(report.resourceCause, 'NOT_ESTABLISHED')
    assert.deepEqual(Object.keys(report.settings).sort(), ['compatibility_date', 'compatibility_flags', 'limits', 'status', 'verified'])
    assert.equal(JSON.stringify(report).includes(SETTINGS_PRIVATE), false)
    assertPublic(f.output)
  }
})

test('settings bodies have the same 128 KiB cap and discard even the encrypted raw payload', async () => {
  const raw = JSON.stringify(settingsPayload()), exact = raw + ' '.repeat(RESPONSE_LIMIT_BYTES - Buffer.byteLength(raw))
  const bounded = fixture({ settingsReply: async () => new Response(exact, { headers: { 'Content-Type': 'application/json' } }) })
  assert.equal(await bounded.run(), 0)
  const report = unseal(bounded.saved[0])
  assert.deepEqual(report.settings, settingsSummary(settingsPayload()))
  assert.equal(JSON.stringify(report).includes(SETTINGS_PRIVATE), false)
  assert.equal(JSON.stringify(report).includes(Buffer.from(exact).toString('base64')), false)
  for (const declared of [false, true]) {
    let cancelled = 0
    const oversized = fixture({ settingsReply: async () => new Response(new ReadableStream({
      start(controller) { controller.enqueue(new TextEncoder().encode(exact + ' ')) },
      cancel() { cancelled++ },
    }), { headers: { 'Content-Type': 'application/json', ...(declared ? { 'Content-Length': String(RESPONSE_LIMIT_BYTES + 1) } : {}) } }) })
    assert.equal(await oversized.run(), 1)
    assert.equal(oversized.calls.length, 2); assert.equal(cancelled, 1)
    const refused = unseal(oversized.saved[0])
    assert.equal(refused.settings.status, 'OWNER_FILE_WORKER_RESPONSE_TOO_LARGE')
    assert.equal(refused.settings.verified, false)
    assert.equal(JSON.stringify(refused).includes(SETTINGS_PRIVATE), false)
    assert.equal(Object.hasOwn(refused.settings, 'bodyBase64'), false)
    assertPublic(oversized.output)
  }
})

test('one shared deadline bounds a stalled settings request or partial body without persisting its contents', async t => {
  for (const phase of ['request', 'body']) {
    const controller = new AbortController()
    const timeout = t.mock.method(AbortSignal, 'timeout', milliseconds => { assert.equal(milliseconds, 25000); return controller.signal })
    let started
    const ready = new Promise(resolve => { started = resolve })
    const f = fixture({ settingsReply: async (_url, init) => {
      if (phase === 'request') {
        started()
        return new Promise((_resolve, reject) => init.signal.addEventListener('abort', () => reject(new Error(SETTINGS_PRIVATE)), { once: true }))
      }
      return new Response(new ReadableStream({
        start(stream) { stream.enqueue(new TextEncoder().encode('{"bindings":"' + SETTINGS_PRIVATE)) },
        pull() { started(); return new Promise(() => {}) },
      }), { headers: { 'Content-Type': 'application/json' } })
    } })
    try {
      const running = f.run(); await ready
      await new Promise(resolve => setImmediate(resolve))
      controller.abort(new DOMException(SETTINGS_PRIVATE, 'TimeoutError'))
      assert.equal(await running, 1); assert.equal(f.calls.length, 2)
      assert.equal(timeout.mock.callCount(), 1)
      const report = unseal(f.saved[0])
      assert.equal(report.settings.status, 'OWNER_FILE_WORKER_READ_TIMEOUT')
      assert.equal(JSON.stringify(report).includes(SETTINGS_PRIVATE), false)
      assertPublic(f.output)
    } finally { timeout.mock.restore() }
  }
})

test('the response body is limited to 128 KiB even with no Content-Length and overflow cancels the source', async () => {
  const raw = JSON.stringify(payload()), exact = raw + ' '.repeat(RESPONSE_LIMIT_BYTES - Buffer.byteLength(raw))
  const bounded = fixture({ reply: async () => new Response(exact, { headers: { 'Content-Type': 'application/json' } }) })
  assert.equal(await bounded.run(), 0)
  assert.equal(Buffer.from(unseal(bounded.saved[0]).response.bodyBase64, 'base64').length, RESPONSE_LIMIT_BYTES)
  let pulls = 0, cancelled = 0
  const excess = new TextEncoder().encode(exact + ' ')
  const oversized = fixture({ reply: async () => new Response(new ReadableStream({
    pull(controller) {
      pulls++
      if (pulls === 1) controller.enqueue(excess.subarray(0, 65536))
      else if (pulls === 2) controller.enqueue(excess.subarray(65536))
      else return new Promise(() => {})
    },
    cancel() { cancelled++ },
  }), { headers: { 'Content-Type': 'application/json' } }) })
  assert.equal(await oversized.run(), 1)
  assertPublic(oversized.output)
  assert.equal(oversized.output[0].status, 'OWNER_FILE_WORKER_RESPONSE_TOO_LARGE')
  assert.equal(cancelled, 1)
  const report = unseal(oversized.saved[0])
  assert.equal(report.response.complete, false)
  assert.ok(Buffer.from(report.response.bodyBase64, 'base64').length <= RESPONSE_LIMIT_BYTES)
  assert.equal(oversized.calls.length, 2)
  const advertised = fixture({ reply: async () => new Response(PRIVATE, {
    headers: { 'Content-Type': 'application/json', 'Content-Length': String(RESPONSE_LIMIT_BYTES + 1) },
  }) })
  assert.equal(await advertised.run(), 1)
  assertPublic(advertised.output)
  assert.equal(advertised.output[0].status, 'OWNER_FILE_WORKER_RESPONSE_TOO_LARGE')
  const refused = unseal(advertised.saved[0]).response
  assert.equal(refused.complete, false); assert.equal(refused.bodyBase64, '')
})

test('403, GraphQL refusal and redirects make no fallback, retry, provider call or permission-changing request', async () => {
  const cases = [
    () => new Response(PRIVATE, { status: 403, headers: { 'Content-Type': 'text/plain' } }),
    () => Response.json({ errors: [{ message: PRIVATE }] }),
    () => new Response(PRIVATE, { status: 302, headers: { Location: 'https://unrelated.invalid/?token=' + TOKEN } }),
    () => { const response = Response.json(payload()); Object.defineProperty(response, 'redirected', { value: true }); return response },
  ]
  for (const reply of cases) {
    const f = fixture({ reply })
    assert.equal(await f.run(), 1)
    assert.equal(f.calls.length, 2)
    assert.equal(f.calls[0].url, GRAPHQL_ENDPOINT)
    assert.equal(f.calls[0].init.method, 'POST')
    assert.equal(f.calls[0].init.redirect, 'error')
    assert.equal(JSON.parse(f.calls[0].init.body).query, WORKER_QUERY)
    assertPublic(f.output); assert.equal(f.output[0].verified, false)
    assert.equal(JSON.stringify(f.output).includes('unrelated.invalid'), false)
  }
})

test('the fixed timeout aborts a stalled request without retrying or exposing its raw error', async t => {
  const controller = new AbortController()
  t.mock.method(AbortSignal, 'timeout', milliseconds => { assert.equal(milliseconds, 25000); return controller.signal })
  let started
  const ready = new Promise(resolve => { started = resolve })
  const f = fixture({ reply: async (_url, init) => {
    started()
    return new Promise((_resolve, reject) => init.signal.addEventListener('abort', () => reject(new Error(PRIVATE)), { once: true }))
  } })
  const running = f.run(); await ready
  controller.abort(new DOMException(PRIVATE, 'TimeoutError'))
  assert.equal(await running, 1); assert.equal(f.calls.length, 2)
  assertPublic(f.output); assert.equal(f.output[0].status, 'OWNER_FILE_WORKER_READ_TIMEOUT')
})

test('timeout also bounds an unfinished response body and preserves only encrypted partial evidence', async t => {
  const controller = new AbortController()
  t.mock.method(AbortSignal, 'timeout', milliseconds => { assert.equal(milliseconds, 25000); return controller.signal })
  let started
  const ready = new Promise(resolve => { started = resolve })
  const f = fixture({ reply: async (_url, init) => new Response(new ReadableStream({
    start(stream) {
      stream.enqueue(new TextEncoder().encode('{"private":"' + PRIVATE))
      init.signal.addEventListener('abort', () => stream.error(new DOMException(PRIVATE, 'TimeoutError')), { once: true })
    },
    pull() { started(); return new Promise(() => {}) },
  }), { headers: { 'Content-Type': 'application/json' } }) })
  const running = f.run(); await ready
  controller.abort(new DOMException(PRIVATE, 'TimeoutError'))
  assert.equal(await running, 1)
  assertPublic(f.output); assert.equal(f.output[0].status, 'OWNER_FILE_WORKER_READ_TIMEOUT')
  assert.equal(unseal(f.saved[0]).response.complete, false)
  assert.equal(f.calls.length, 2)
})

test('the actual stdout writer emits only the static public result, including reflected secrets and persistence failure', async t => {
  const writes = [], write = t.mock.method(process.stdout, 'write', chunk => { writes.push(String(chunk)); return true })
  const body = { ...payload(), extensions: { secret: TOKEN, raw: PRIVATE } }
  const f = fixture({ reply: async () => Response.json(body) })
  let code
  try {
    const { output: _output, ...dependencies } = f.dependencies
    code = await main(env, dependencies)
  } finally { write.mock.restore() }
  assert.equal(code, 0)
  const lines = writes.join('').trim().split('\n').filter(line => line.startsWith('{')).map(line => JSON.parse(line))
  assertPublic(lines)
  for (const value of [TOKEN, PRIVATE, 'success', '"requests"', '"cpuTimeP99"']) assert.equal(writes.join('').includes(value), false)
  const failed = fixture()
  assert.equal(await failed.run({}, { persist: async () => { throw new Error(PRIVATE + TOKEN) } }), 1)
  assertPublic(failed.output)
  assert.equal(failed.output[0].status, 'OWNER_FILE_WORKER_EVIDENCE_UNAVAILABLE')
  assert.equal(failed.output[0].encryptedEvidence, false)
})

test('the workflow pins exact reviewed main, tests before secrets, read permissions and encrypted artifacts only', async () => {
  const workflow = await readFile(new URL('../.github/workflows/owner-file-worker-observe.yml', import.meta.url), 'utf8')
  assert.match(workflow, /workflow_dispatch:/)
  const jobGuards = [...workflow.matchAll(/^ {4}if: (.+)$/gm)].map(match => match[1])
  assert.equal(jobGuards.length, 2)
  for (const guard of jobGuards) {
    assert.match(guard, /github\.repository == 'teslaeco\/WORLDIFACT'/)
    assert.match(guard, /github\.ref == 'refs\/heads\/main'/)
    assert.match(guard, /github\.run_attempt == 1/)
    assert.match(guard, /inputs\.reviewed_sha == github\.sha/)
    assert.match(guard, /inputs\.confirmation == 'READ-OWNER-FILE-WORKER'/)
  }
  assert.match(workflow, /permissions:\s*\n\s+contents: read\s*\n\s+actions: read/)
  assert.doesNotMatch(workflow, /^\s*(?:contents|actions|id-token): write\s*$/m)
  assert.doesNotMatch(workflow, /\b(?:write-all|pull_request_target|wrangler deploy|workflow_run)\b/)
  for (const prerequisite of ['scripts/require-reviewed-ci-head.mjs', 'tests/owner-file-worker-observe.test.mjs']) {
    assert.ok(workflow.includes(prerequisite))
    assert.ok(workflow.indexOf(prerequisite) < workflow.indexOf('secrets.CLOUDFLARE_API_TOKEN'))
  }
  assert.match(workflow, /path: owner-file-worker-observation\.sealed\.json/)
  assert.doesNotMatch(workflow, /\b(?:RUNPOD_API_KEY|OPENAI_API_KEY|ORACLE_API_TOKEN|SUPABASE_SERVICE_ROLE_KEY)\b/)
  for (const [, action] of workflow.matchAll(/uses:\s*(\S+)/g)) assert.match(action, /^actions\/[a-z-]+@[a-f0-9]{40}$/)
})
