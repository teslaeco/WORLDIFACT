import test from 'node:test'
import assert from 'node:assert/strict'
import { constants, createDecipheriv, createHash, generateKeyPairSync, privateDecrypt } from 'node:crypto'
import { readFile } from 'node:fs/promises'
import { GRAPHQL_ENDPOINT, WORKER_QUERY, WINDOW_START, WINDOW_END, RESPONSE_LIMIT_BYTES, REPORT_FILE,
  observationSummary, main } from '../scripts/observe-owner-file-worker.mjs'

const TOKEN = 'INERT_CLOUDFLARE_OBSERVATION_TOKEN_123456'
const PRIVATE = 'INERT_UPSTREAM_PRIVATE_BODY_AND_RAW_EXCEPTION'
const keys = generateKeyPairSync('rsa', { modulusLength: 3072 })
const env = {
  GITHUB_REPOSITORY: 'teslaeco/WORLDIFACT', GITHUB_REF: 'refs/heads/main', GITHUB_EVENT_NAME: 'workflow_dispatch',
  GITHUB_RUN_ATTEMPT: '1', GITHUB_RUN_ID: '40000000005', GITHUB_SHA: 'a'.repeat(40), REVIEWED_SHA: 'a'.repeat(40),
  OWNER_FILE_WORKER_CONFIRMATION: 'READ-OWNER-FILE-WORKER',
  CLOUDFLARE_ACCOUNT_ID: 'b'.repeat(32), CLOUDFLARE_API_TOKEN: TOKEN,
  RECEIPT_PUBLIC_KEY_B64: Buffer.from(keys.publicKey.export({ type: 'spki', format: 'pem' })).toString('base64'),
}
const row = () => ({ dimensions: { status: 'success' }, sum: { requests: 17, errors: 0 }, quantiles: { cpuTimeP99: 206 } })
const payload = (rows = [row()]) => ({ data: { viewer: { accounts: [{ workersInvocationsAdaptive: rows }] } }, errors: null })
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
  for (const sensitive of [TOKEN, PRIVATE, env.CLOUDFLARE_ACCOUNT_ID, 'cpuTimeP99', 'totalRequests', 'httpStatus'])
    assert.equal(JSON.stringify(value).includes(sensitive), false)
}

function fixture({ reply = async () => Response.json(payload()) } = {}) {
  const calls = [], saved = [], output = []
  const dependencies = {
    fetcher: async (url, init) => { calls.push({ url: String(url), init }); return reply(url, init) },
    persist: async (name, value) => { assert.equal(name, REPORT_FILE); saved.push(value) },
    output: value => { output.push(value) },
    now: () => Date.parse('2026-10-21T12:12:00Z'),
  }
  return { calls, saved, output, dependencies,
    run: (changes = {}, overrides = {}) => main({ ...env, ...changes }, { ...dependencies, ...overrides }) }
}

test('one fixed GraphQL read seals the raw evidence and binds it to the reviewed run and whole-worker scope', async () => {
  assert.equal(GRAPHQL_ENDPOINT, 'https://api.cloudflare.com/client/v4/graphql')
  assert.equal(WINDOW_START, '2026-10-21T12:04:00Z')
  assert.equal(WINDOW_END, '2026-10-21T12:10:00Z')
  assert.equal(RESPONSE_LIMIT_BYTES, 128 * 1024)
  assert.equal(REPORT_FILE, 'owner-file-worker-observation.sealed.json')
  assert.match(WORKER_QUERY.trim(), /^query\b/)
  assert.match(WORKER_QUERY, /workersInvocationsAdaptive\s*\(\s*limit:\s*100\b/)
  assert.match(WORKER_QUERY, /scriptName:\s*"worldifact"/)
  assert.ok(WORKER_QUERY.includes(WINDOW_START) && WORKER_QUERY.includes(WINDOW_END))
  assert.doesNotMatch(WORKER_QUERY, /\b(?:mutation|subscription|__schema|__type|durationP99)\b/)
  const body = { ...payload(), extensions: { private: PRIVATE, token: TOKEN } }
  const f = fixture({ reply: async () => Response.json(body) })
  assert.equal(await f.run({
    CLOUDFLARE_API_HOST: 'https://unrelated.invalid', WORKER_NAME: 'another-worker',
    WINDOW_START: '2020-01-01T00:00:00Z', WINDOW_END: '2030-01-01T00:00:00Z', QUERY: 'mutation { forbidden }',
  }), 0)
  assert.equal(f.calls.length, 1)
  const { url, init } = f.calls[0], headers = new Headers(init.headers)
  assert.equal(url, GRAPHQL_ENDPOINT)
  assert.equal(init.method, 'POST'); assert.equal(init.redirect, 'error'); assert.equal(init.credentials, 'omit')
  assert.ok(init.signal instanceof AbortSignal)
  assert.equal(headers.get('Authorization'), 'Bearer ' + TOKEN)
  assert.equal(headers.get('Content-Type'), 'application/json')
  assert.equal(headers.get('Accept'), 'application/json')
  assert.equal(headers.has('Cookie'), false)
  assert.deepEqual(JSON.parse(init.body), { query: WORKER_QUERY, variables: { accountTag: env.CLOUDFLARE_ACCOUNT_ID } })
  assert.equal(f.saved.length, 1)
  const envelope = f.saved[0], report = unseal(envelope)
  assert.equal(envelope.schema, 'worldifact-owner-account-encrypted-v1')
  assert.equal(envelope.cipher, 'AES-256-GCM'); assert.equal(envelope.wrapping, 'RSA-OAEP-SHA256')
  assert.equal(report.githubRunId, env.GITHUB_RUN_ID); assert.equal(report.githubSha, env.GITHUB_SHA)
  assert.equal(report.query.sha256, createHash('sha256').update(WORKER_QUERY).digest('hex'))
  assert.equal(report.query.scriptName, 'worldifact')
  assert.deepEqual(report.window, { start: WINDOW_START, end: WINDOW_END })
  assert.equal(report.scope, 'whole-worker-aggregates; not per-account or per-request evidence')
  assert.equal(report.diagnosisConfirmed, false); assert.equal(report.samplingAndAggregationMayApply, true)
  assert.equal(report.response.httpStatus, 200); assert.equal(report.response.complete, true)
  assert.deepEqual(JSON.parse(Buffer.from(report.response.bodyBase64, 'base64').toString()), body)
  assert.deepEqual(report.summary, observationSummary(body))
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
  ]
  for (const body of invalid) {
    assert.throws(() => observationSummary(body))
    const f = fixture({ reply: async () => Response.json(body) })
    assert.equal(await f.run(), 1)
    assert.equal(f.calls.length, 1); assertPublic(f.output)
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
  assert.equal(await oversized.run(), 1); assert.equal(oversized.calls.length, 1)
  assertPublic(oversized.output); assert.equal(oversized.output[0].verified, false)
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
  assert.equal(oversized.calls.length, 1)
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
    assert.equal(f.calls.length, 1)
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
  assert.equal(await running, 1); assert.equal(f.calls.length, 1)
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
  assert.equal(f.calls.length, 1)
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
