import test from 'node:test'
import assert from 'node:assert/strict'
import { constants, createDecipheriv, createHash, generateKeyPairSync, privateDecrypt } from 'node:crypto'
import { REPORT_FILE, OBSERVATION_MS, REQUEST_MS, BYTE_LIMIT, FRAME_LIMIT, EVENT_LIMIT, TAIL_PROTOCOL, CREATE_BODY,
  verifiedTailUrl, projectEvent, main } from '../scripts/observe-owner-file-live-outcome.mjs'

const TOKEN = 'INERT_CLOUDFLARE_LIVE_TOKEN_123456789'
const PRIVATE = 'INERT_RAW_HEADER_COOKIE_LOG_EXCEPTION_SECRET'
const TAIL = 'b'.repeat(32), ACCOUNT = 'c'.repeat(32)
const JOB = '11111111-1111-4111-8111-111111111111'
const PATH = `/api/studio/jobs/${JOB}/artifacts/original`
const NOW = Date.parse('2026-10-21T13:30:00Z')
const ENDPOINT = `https://api.cloudflare.com/client/v4/accounts/${ACCOUNT}/workers/scripts/worldifact/tails`
const WSS = `wss://tail.developers.workers.dev/${TAIL}`
const keys = generateKeyPairSync('rsa', { modulusLength: 3072 })
const env = { GITHUB_REPOSITORY: 'teslaeco/WORLDIFACT', GITHUB_REF: 'refs/heads/main', GITHUB_EVENT_NAME: 'workflow_dispatch',
  GITHUB_RUN_ATTEMPT: '1', GITHUB_RUN_ID: '40000000008', GITHUB_SHA: 'a'.repeat(40), REVIEWED_SHA: 'a'.repeat(40),
  OWNER_FILE_LIVE_OUTCOME_CONFIRMATION: 'READ-OWNER-FILE-LIVE-OUTCOME',
  CLOUDFLARE_ACCOUNT_ID: ACCOUNT, CLOUDFLARE_API_TOKEN: TOKEN,
  RECEIPT_PUBLIC_KEY_B64: Buffer.from(keys.publicKey.export({ type: 'spki', format: 'pem' })).toString('base64') }
const tail = () => ({ id: TAIL, url: WSS, expires_at: new Date(NOW + 3600000).toISOString() })
const frame = (path = PATH, outcome = 'exceededCpu') => ({ outcome, eventTimestamp: NOW,
  event: { request: { method: 'GET', url: 'https://worldifact.com' + path + '?private=' + PRIVATE,
    headers: { Authorization: TOKEN, Cookie: PRIVATE } } },
  logs: [{ message: PRIVATE }], exceptions: [{ message: PRIVATE }], cpuTime: PRIVATE, wallTime: PRIVATE })

function unseal(envelope) {
  const bytes = name => Buffer.from(envelope[name], 'base64')
  const key = privateDecrypt({ key: keys.privateKey, padding: constants.RSA_PKCS1_OAEP_PADDING, oaepHash: 'sha256' }, bytes('wrappedKey'))
  const decipher = createDecipheriv('aes-256-gcm', key, bytes('iv'))
  decipher.setAAD(bytes('aad')); decipher.setAuthTag(bytes('tag'))
  try { return JSON.parse(Buffer.concat([decipher.update(bytes('ciphertext')), decipher.final()]).toString()) }
  finally { key.fill(0) }
}

class FakeSocket extends EventTarget {
  constructor(afterOpen, protocol = TAIL_PROTOCOL) {
    super(); this.protocol = protocol; this.sent = []; this.closeCalls = 0
    queueMicrotask(() => { this.dispatchEvent(new Event('open')); afterOpen(this) })
  }
  send(value) { this.sent.push(value) }
  close(code) { assert.equal(code, 1000); this.closeCalls++ }
  message(data) { this.dispatchEvent(new MessageEvent('message', { data })) }
}

function fixture({ createReply = async () => Response.json({ success: true, errors: [], result: tail() }),
  deleteReply = async () => Response.json({ success: true, errors: [], result: { id: TAIL } }),
  afterOpen = socket => { for (let i = 0; i < EVENT_LIMIT; i++) socket.message(JSON.stringify(frame())) },
  protocol = TAIL_PROTOCOL, socketFailure = false } = {}) {
  const calls = [], sockets = [], saved = [], output = []
  let ready
  const readyPromise = new Promise(resolve => { ready = resolve })
  const dependencies = {
    fetcher: async (url, init) => {
      calls.push({ url, init })
      assert.equal(init.redirect, 'error'); assert.equal(init.credentials, 'omit')
      if (init.method === 'POST') { assert.equal(url, ENDPOINT); return createReply(url, init) }
      assert.equal(init.method, 'DELETE'); assert.equal(url, ENDPOINT + '/' + TAIL)
      return deleteReply(url, init)
    },
    socketFactory: (url, selectedProtocol) => {
      assert.equal(url, WSS); assert.equal(selectedProtocol, TAIL_PROTOCOL)
      if (socketFailure) throw new Error(PRIVATE)
      const socket = new FakeSocket(afterOpen, protocol); sockets.push(socket); return socket
    },
    persist: async (name, value) => { assert.equal(name, REPORT_FILE); saved.push(value) },
    output: value => { output.push(value); if (value.status === 'OWNER_FILE_LIVE_OUTCOME_READY') ready() },
    now: () => NOW,
  }
  return { calls, sockets, saved, output, dependencies, ready: readyPromise,
    run: (changes = {}, overrides = {}) => main({ ...env, ...changes }, { ...dependencies, ...overrides }) }
}

function assertPrivate(f) {
  for (const value of [TOKEN, PRIVATE, ACCOUNT, TAIL, JOB, PATH, WSS, 'exceededCpu', 'exceededMemory', 'pathSha256'])
    assert.equal(JSON.stringify(f.output).includes(value), false, 'Public output must contain only fixed classifications and lifecycle flags')
  assert.ok(f.output.filter(value => value.status === 'OWNER_FILE_LIVE_OUTCOME_READY').length <= 1)
  for (const value of f.output) {
    if (value.status === 'OWNER_FILE_LIVE_OUTCOME_READY') assert.deepEqual(Object.keys(value), ['status'])
    else assert.deepEqual(Object.keys(value).sort(), ['customerRecordsChanged', 'encryptedEvidence', 'providerCalls', 'runtimeConfigChanged',
      'status', 'temporaryTailCreated', 'temporaryTailDeleted', 'verified'])
  }
  if (f.saved.length) {
    const report = unseal(f.saved[0]), serialized = JSON.stringify(report)
    for (const value of [TOKEN, PRIVATE, ACCOUNT, TAIL, JOB, PATH, WSS, 'Authorization', 'Cookie', 'exceptions', 'cpuTime', 'wallTime'])
      assert.equal(serialized.includes(value), false, 'Even encrypted evidence must omit raw frames, URLs and identifiers')
    for (const event of report.events) assert.deepEqual(Object.keys(event).sort(), ['outcome', 'pathKind', 'pathSha256', 'timestamp'])
  }
}

test('one fixed filtered tail connects, emits READY once, seals route hashes and deletes only its own returned id', async () => {
  assert.equal(OBSERVATION_MS, 90000); assert.equal(REQUEST_MS, 15000)
  assert.equal(BYTE_LIMIT, 131072); assert.equal(FRAME_LIMIT, 100); assert.equal(EVENT_LIMIT, 3)
  assert.equal(TAIL_PROTOCOL, 'trace-v1'); assert.equal(REPORT_FILE, 'owner-file-live-outcome.sealed.json')
  assert.deepEqual(JSON.parse(CREATE_BODY), { filters: [{ method: ['GET'] }, { outcome: ['exception', 'exceededCpu', 'exceededMemory', 'unknown'] }] })
  const f = fixture()
  assert.equal(await f.run({ WORKER_NAME: 'other-worker', CLOUDFLARE_API_HOST: 'https://unrelated.invalid', TAIL_URL: 'wss://unrelated.invalid/' }), 0)
  assert.deepEqual(f.calls.map(call => [call.url, call.init.method]), [[ENDPOINT, 'POST'], [ENDPOINT + '/' + TAIL, 'DELETE']])
  assert.equal(f.calls[0].init.body, CREATE_BODY); assert.equal(f.calls[1].init.body, undefined)
  for (const { init } of f.calls) {
    const headers = new Headers(init.headers)
    assert.equal(headers.get('Authorization'), 'Bearer ' + TOKEN); assert.equal(headers.has('Cookie'), false)
  }
  assert.deepEqual(f.sockets[0].sent, ['{"debug":false}']); assert.equal(f.sockets[0].closeCalls, 1)
  assert.equal(f.output.length, 2); assert.equal(f.output[0].status, 'OWNER_FILE_LIVE_OUTCOME_READY')
  const report = unseal(f.saved[0])
  assert.equal(report.revision, 'worldifact-owner-file-live-outcome-v1')
  assert.equal(report.githubRunId, env.GITHUB_RUN_ID); assert.equal(report.githubSha, env.GITHUB_SHA)
  assert.deepEqual(report.window, { start: new Date(NOW).toISOString(), end: new Date(NOW).toISOString() })
  assert.equal(report.verified, true); assert.equal(report.stopReason, 'MATCH_LIMIT')
  assert.equal(report.temporaryTailCreateAttempted, true); assert.equal(report.temporaryTailCreated, true); assert.equal(report.temporaryTailDeleted, true)
  assert.equal(report.tailCreateRequests, 1); assert.equal(report.tailDeleteRequests, 1)
  assert.equal(report.runtimeConfigChanged, false); assert.equal(report.providerCalls, 0); assert.equal(report.customerRecordsChanged, false)
  assert.equal(Object.hasOwn(report, 'resourcesChanged'), false)
  assert.equal(report.noMatchDoesNotProveNoFailure, true)
  assert.equal(report.pathBinding, 'SHA-256 of URL.pathname; encrypted only')
  assert.deepEqual(report.events, Array.from({ length: 3 }, () => ({ pathKind: 'original',
    pathSha256: createHash('sha256').update(PATH).digest('hex'), outcome: 'exceededCpu', timestamp: new Date(NOW).toISOString() })))
  const modified = { ...f.saved[0] }, ciphertext = Buffer.from(modified.ciphertext, 'base64')
  ciphertext[0] ^= 1; modified.ciphertext = ciphertext.toString('base64')
  assert.throws(() => unseal(modified))
  assertPrivate(f)
})

test('exact main, first attempt, confirmation, run, recipient and existing credentials are guarded before mutation', async () => {
  const changes = [{ GITHUB_REPOSITORY: 'fork/WORLDIFACT' }, { GITHUB_REF: 'refs/heads/other' }, { GITHUB_EVENT_NAME: 'push' },
    { GITHUB_RUN_ATTEMPT: '2' }, { GITHUB_RUN_ATTEMPT: '01' }, { GITHUB_RUN_ID: '123' }, { GITHUB_RUN_ID: '1'.repeat(21) },
    { GITHUB_SHA: '0'.repeat(40), REVIEWED_SHA: '0'.repeat(40) }, { REVIEWED_SHA: 'd'.repeat(40) },
    { OWNER_FILE_LIVE_OUTCOME_CONFIRMATION: 'READ-OWNER-FILE-WORKER' }, { CLOUDFLARE_ACCOUNT_ID: '../another' },
    { CLOUDFLARE_API_TOKEN: '' }, { CLOUDFLARE_API_TOKEN: 'a'.repeat(257) }, { RECEIPT_PUBLIC_KEY_B64: 'invalid' }]
  for (const change of changes) {
    const f = fixture(); assert.equal(await f.run(change), 1)
    assert.equal(f.calls.length, 0); assert.equal(f.sockets.length, 0)
    if (f.saved.length) {
      const report = unseal(f.saved[0])
      assert.equal(report.githubRunId, null); assert.equal(report.githubSha, null)
      assert.equal(report.temporaryTailCreated, false); assert.equal(report.tailDeleteRequests, 0)
    }
    assertPrivate(f)
  }
})

test('local filtering projects only saved GET errors; no query, owner id, console, exception or undocumented timing survives', () => {
  for (const artifact of ['original', 'geometry', 'preview-2k', 'texture-' + 'f'.repeat(64)]) {
    const path = PATH.replace(/original$/, artifact), projection = projectEvent(frame(path, 'exceededMemory'))
    assert.equal(projection.pathKind, artifact.startsWith('texture-') ? 'texture' : artifact)
    assert.equal(projection.pathSha256, createHash('sha256').update(path).digest('hex'))
    assert.deepEqual(Object.keys(projection).sort(), ['outcome', 'pathKind', 'pathSha256', 'timestamp'])
  }
  const post = frame(); post.event.request.method = 'POST'
  for (const value of [post, frame(PATH, 'ok'), frame(PATH, 'canceled'), frame('/api/studio/generate'),
    frame(PATH + '/suffix'), frame(PATH.replace(JOB, 'REDACTED')), { outcome: 'exceededCpu', eventTimestamp: NOW }])
    assert.equal(projectEvent(value), null)
  assert.throws(() => projectEvent({ ...frame(), eventTimestamp: 'not milliseconds' }), /FRAME_UNVERIFIED/)
  assert.throws(() => projectEvent([frame()]), /FRAME_UNVERIFIED/)
})

test('untrusted tail URLs and expiry are refused before opening a socket but valid own ids are still deleted', async () => {
  const changes = [{ url: WSS.replace('wss:', 'ws:') }, { url: 'wss://unrelated.invalid/' + TAIL },
    { url: WSS + '?token=' + TOKEN }, { url: WSS + '#' + PRIVATE },
    { url: WSS.replace('wss://', 'wss://user:password@') }, { url: WSS.replace('.dev/', '.dev:8443/') },
    { url: WSS.replace(TAIL, 'd'.repeat(32)) }, { expires_at: new Date(NOW).toISOString() }]
  for (const change of changes) {
    const f = fixture({ createReply: async () => Response.json({ success: true, result: { ...tail(), ...change } }) })
    assert.equal(await f.run(), 1); assert.equal(f.sockets.length, 0); assert.equal(f.calls.length, 2)
    const report = unseal(f.saved[0])
    assert.equal(report.status, 'OWNER_FILE_LIVE_OUTCOME_TAIL_UNVERIFIED'); assert.equal(report.temporaryTailDeleted, true)
    assertPrivate(f)
  }
  assert.throws(() => verifiedTailUrl({ ...tail(), id: [TAIL] }, NOW), /TAIL_UNVERIFIED/)
  const unknownId = fixture({ createReply: async () => Response.json({ success: true, result: { ...tail(), id: '../someone-elses-tail' } }) })
  assert.equal(await unknownId.run(), 1); assert.equal(unknownId.calls.length, 1); assert.equal(unknownId.sockets.length, 0)
  assert.equal(unseal(unknownId.saved[0]).status, 'OWNER_FILE_LIVE_OUTCOME_CLEANUP_UNCONFIRMED')
  assertPrivate(unknownId)
})

test('socket construction, protocol, error, close and malformed frames all trigger deletion without reconnecting', async () => {
  const cases = [{ socketFailure: true }, { protocol: 'other-protocol' },
    { afterOpen: socket => socket.dispatchEvent(new Event('error')) },
    { afterOpen: socket => socket.dispatchEvent(new Event('close')) },
    { afterOpen: socket => socket.message('{"secret":"' + PRIVATE) },
    { afterOpen: socket => socket.message(new Uint8Array([255])) }]
  for (const options of cases) {
    const f = fixture(options); assert.equal(await f.run(), 1)
    assert.equal(f.calls.length, 2); assert.ok(f.sockets.length <= 1)
    const report = unseal(f.saved[0])
    assert.equal(report.temporaryTailCreated, true); assert.equal(report.temporaryTailDeleted, true); assert.equal(report.verified, false)
    assertPrivate(f)
  }
})

test('all received frames count toward 100 and matched failures stop at three without accepting a 101st frame', async () => {
  const f = fixture({ afterOpen: socket => { for (let i = 0; i < FRAME_LIMIT + 1; i++) socket.message(JSON.stringify(frame('/unmatched'))) } })
  assert.equal(await f.run(), 0)
  const report = unseal(f.saved[0])
  assert.equal(report.frames, 100); assert.equal(report.events.length, 0); assert.equal(report.stopReason, 'FRAME_LIMIT')
  assert.equal(report.status, 'OWNER_FILE_LIVE_OUTCOME_NO_MATCH'); assert.equal(report.temporaryTailDeleted, true)
  assertPrivate(f)
  const burst = fixture({ afterOpen: socket => { for (let i = 0; i < 7; i++) socket.message(JSON.stringify(frame())) } })
  assert.equal(await burst.run(), 0); assert.equal(unseal(burst.saved[0]).events.length, 3)
})

test('frame byte limits cover text, Blob and views before parsing and only the selected view bytes are decoded', async () => {
  for (const data of ['x'.repeat(BYTE_LIMIT + 1), new Blob(['x'.repeat(BYTE_LIMIT + 1)]), new Uint8Array(BYTE_LIMIT + 1)]) {
    const f = fixture({ afterOpen: socket => socket.message(data) })
    assert.equal(await f.run(), 1)
    const report = unseal(f.saved[0])
    assert.equal(report.status, 'OWNER_FILE_LIVE_OUTCOME_FRAME_TOO_LARGE'); assert.equal(report.temporaryTailDeleted, true)
    assert.equal(report.frames, 1); assertPrivate(f)
  }
  const text = JSON.stringify(frame()), exact = text + ' '.repeat(BYTE_LIMIT - Buffer.byteLength(text))
  const backing = new Uint8Array(BYTE_LIMIT + 40); backing.fill(255); backing.set(new TextEncoder().encode(exact), 20)
  const admitted = fixture({ afterOpen: socket => {
    socket.message(backing.subarray(20, 20 + BYTE_LIMIT)); socket.message(new Blob([text])); socket.message(text)
  } })
  assert.equal(await admitted.run(), 0); assert.equal(unseal(admitted.saved[0]).events.length, 3)
  assertPrivate(admitted)
})

test('oversized bursts are refused synchronously even while an earlier Blob conversion is pending', async () => {
  let started, release
  const ready = new Promise(resolve => { started = resolve })
  const blocked = new Promise(resolve => { release = resolve })
  class PendingBlob extends Blob {
    arrayBuffer() { started(); return blocked }
  }
  const f = fixture({ afterOpen: socket => socket.message(new PendingBlob(['{}'])) })
  const running = f.run()
  try {
    await ready
    const oversized = 'x'.repeat(BYTE_LIMIT + 1)
    for (let i = 0; i < FRAME_LIMIT; i++) f.sockets[0].message(oversized)
    assert.equal(f.sockets[0].closeCalls, 1, 'Admission must close immediately without waiting for Blob conversion')
    assert.equal(await running, 1)
    const report = unseal(f.saved[0])
    assert.equal(report.frames, 2, 'Only the pending Blob and first refused frame may be admitted to the handler')
    assert.equal(report.status, 'OWNER_FILE_LIVE_OUTCOME_FRAME_TOO_LARGE')
    assert.equal(report.temporaryTailDeleted, true); assert.equal(report.events.length, 0)
    assertPrivate(f)
  } finally {
    release(new TextEncoder().encode('{}').buffer)
    await running
  }
})

test('90-second observation timeout closes the socket and DELETE uses its own unexpired deadline', async t => {
  const signals = []
  t.mock.method(AbortSignal, 'timeout', ms => { const controller = new AbortController(); signals.push({ ms, controller }); return controller.signal })
  const f = fixture({ afterOpen() {}, deleteReply: async (_url, init) => {
    assert.equal(init.signal.aborted, false)
    return Response.json({ success: true, errors: [] })
  } })
  const running = f.run(); await f.ready
  assert.equal(signals[0].ms, OBSERVATION_MS); assert.equal(signals[1].ms, REQUEST_MS)
  signals[0].controller.abort(new DOMException(PRIVATE, 'TimeoutError'))
  assert.equal(await running, 0)
  assert.equal(signals.at(-1).ms, REQUEST_MS)
  assert.equal(signals.at(-1).controller.signal.aborted, false)
  const report = unseal(f.saved[0])
  assert.equal(report.stopReason, 'DEADLINE'); assert.equal(report.temporaryTailDeleted, true)
  assert.equal(f.sockets[0].closeCalls, 1); assertPrivate(f)
})

test('create refusal or transport failure never retries or guesses a tail id and preserves unknown creation state', async () => {
  for (const createReply of [async () => new Response(PRIVATE, { status: 403 }),
    async () => { throw new Error(PRIVATE) }, async () => new Response(PRIVATE, { status: 302, headers: { Location: 'https://unrelated.invalid/' + TOKEN } })]) {
    const f = fixture({ createReply }); assert.equal(await f.run(), 1)
    assert.equal(f.calls.length, 1); assert.equal(f.sockets.length, 0)
    const report = unseal(f.saved[0])
    assert.equal(report.temporaryTailCreateAttempted, true); assert.equal(report.temporaryTailDeleted, false)
    assert.equal(report.tailDeleteRequests, 0)
    if (report.status === 'OWNER_FILE_LIVE_OUTCOME_ACCESS_UNAVAILABLE') assert.equal(report.temporaryTailCreated, false)
    else { assert.equal(report.temporaryTailCreated, null); assert.equal(report.status, 'OWNER_FILE_LIVE_OUTCOME_CLEANUP_UNCONFIRMED') }
    assertPrivate(f)
  }
})

test('bounded create and cleanup bodies never enter the sealed report; failed cleanup cannot report verification', async () => {
  const raw = JSON.stringify({ success: true, errors: [], result: tail(), secret: PRIVATE })
  const exact = raw + ' '.repeat(BYTE_LIMIT - Buffer.byteLength(raw))
  const admitted = fixture({ createReply: async () => new Response(exact, { headers: { 'Content-Type': 'application/json' } }) })
  assert.equal(await admitted.run(), 0); assertPrivate(admitted)
  for (const declared of [false, true]) {
    const f = fixture({ createReply: async () => new Response(exact + ' ', { headers: { 'Content-Type': 'application/json',
      ...(declared ? { 'Content-Length': String(BYTE_LIMIT + 1) } : {}) } }) })
    assert.equal(await f.run(), 1); assert.equal(f.calls.length, 1); assert.equal(f.sockets.length, 0)
    assert.equal(unseal(f.saved[0]).temporaryTailCreated, null); assertPrivate(f)
  }
  for (const deleteReply of [async () => new Response(PRIVATE, { status: 404 }),
    async () => Response.json({ success: false, errors: [{ message: PRIVATE }] }),
    async () => new Response('x'.repeat(BYTE_LIMIT + 1), { headers: { 'Content-Type': 'application/json' } })]) {
    const f = fixture({ deleteReply }); assert.equal(await f.run(), 1); assert.equal(f.calls.length, 2)
    const report = unseal(f.saved[0])
    assert.equal(report.status, 'OWNER_FILE_LIVE_OUTCOME_CLEANUP_UNCONFIRMED'); assert.equal(report.temporaryTailDeleted, false)
    assert.equal(report.verified, false); assertPrivate(f)
  }
})

test('request and response deadlines also bound creation and deletion, including stalled streams', async t => {
  const signals = []
  t.mock.method(AbortSignal, 'timeout', ms => { const controller = new AbortController(); signals.push({ ms, controller }); return controller.signal })
  for (const operation of ['create', 'delete']) for (const phase of ['request', 'body']) {
    let started
    const ready = new Promise(resolve => { started = resolve })
    const reply = async () => {
      if (phase === 'request') { started(); return new Promise(() => {}) }
      return new Response(new ReadableStream({
        start(controller) { controller.enqueue(new TextEncoder().encode('{"private":"' + PRIVATE)) },
        pull() { started(); return new Promise(() => {}) },
      }), { headers: { 'Content-Type': 'application/json' } })
    }
    const f = fixture(operation === 'create' ? { createReply: reply } : { deleteReply: reply })
    const running = f.run(); await ready
    signals.at(-1).controller.abort(new DOMException(PRIVATE, 'TimeoutError'))
    assert.equal(await running, 1)
    assert.equal(f.calls.length, operation === 'create' ? 1 : 2)
    assert.equal(unseal(f.saved[0]).status, 'OWNER_FILE_LIVE_OUTCOME_CLEANUP_UNCONFIRMED')
    assertPrivate(f)
  }
})

test('persistence failure follows cleanup and never exposes a raw filesystem exception', async () => {
  const f = fixture()
  assert.equal(await f.run({}, { persist: async () => { assert.equal(f.calls.at(-1).init.method, 'DELETE'); throw new Error(PRIVATE) } }), 1)
  assert.equal(f.output.at(-1).status, 'OWNER_FILE_LIVE_OUTCOME_EVIDENCE_UNAVAILABLE')
  assert.equal(f.output.at(-1).temporaryTailDeleted, true); assert.equal(f.output.at(-1).encryptedEvidence, false)
  assertPrivate(f)
})
