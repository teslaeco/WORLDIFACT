/** One temporary, filtered tail of saved-artifact failures. No runtime changes.
 * Only pseudonymous event projections are sealed; raw frames are never evidence.
 */
import { createHash } from 'node:crypto'
import { writeFile } from 'node:fs/promises'
import { pathToFileURL } from 'node:url'
import { recipientKey, sealSnapshot } from './read-owner-account-preview.mjs'

export const REPORT_FILE = 'owner-file-live-outcome.sealed.json'
export const OBSERVATION_MS = 90_000
export const REQUEST_MS = 15_000
export const BYTE_LIMIT = 128 * 1024
export const FRAME_LIMIT = 100
export const EVENT_LIMIT = 3
export const TAIL_PROTOCOL = 'trace-v1'
const OUTCOMES = ['exception', 'exceededCpu', 'exceededMemory', 'unknown']
export const CREATE_BODY = JSON.stringify({ filters: [{ method: ['GET'] }, { outcome: OUTCOMES }] })
const SHA = /^[a-f0-9]{40}$/
const RUN_ID = /^[0-9]{4,20}$/
const TAIL_ID = /^[a-f0-9]{32}$/
const ARTIFACT_PATH = /^\/api\/studio\/jobs\/[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}\/artifacts\/(original|geometry|preview-2k|texture-[a-f0-9]{64})$/
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value)
const fail = code => { throw new Error(code) }
const CODES = new Set([
  'OWNER_FILE_LIVE_OUTCOME_CONTEXT_INVALID', 'OWNER_FILE_LIVE_OUTCOME_ACCESS_UNAVAILABLE',
  'OWNER_FILE_LIVE_OUTCOME_REQUEST_UNAVAILABLE', 'OWNER_FILE_LIVE_OUTCOME_REQUEST_TIMEOUT',
  'OWNER_FILE_LIVE_OUTCOME_RESPONSE_UNVERIFIED', 'OWNER_FILE_LIVE_OUTCOME_RESPONSE_TOO_LARGE',
  'OWNER_FILE_LIVE_OUTCOME_REDIRECT_REFUSED', 'OWNER_FILE_LIVE_OUTCOME_TAIL_UNVERIFIED',
  'OWNER_FILE_LIVE_OUTCOME_SOCKET_UNAVAILABLE', 'OWNER_FILE_LIVE_OUTCOME_SOCKET_CLOSED',
  'OWNER_FILE_LIVE_OUTCOME_FRAME_UNVERIFIED', 'OWNER_FILE_LIVE_OUTCOME_FRAME_TOO_LARGE',
  'OWNER_FILE_LIVE_OUTCOME_CLEANUP_UNCONFIRMED', 'OWNER_FILE_LIVE_OUTCOME_EVIDENCE_UNAVAILABLE',
])
const safeCode = (error, fallback) => CODES.has(error?.message) ? error.message : fallback
const publicStatus = value => process.stdout.write(JSON.stringify(value) + '\n')

function validContext(env) {
  return env.OWNER_FILE_LIVE_OUTCOME_CONFIRMATION === 'READ-OWNER-FILE-LIVE-OUTCOME' &&
    env.GITHUB_REPOSITORY === 'teslaeco/WORLDIFACT' && env.GITHUB_EVENT_NAME === 'workflow_dispatch' &&
    env.GITHUB_REF === 'refs/heads/main' && env.GITHUB_RUN_ATTEMPT === '1' &&
    RUN_ID.test(env.GITHUB_RUN_ID ?? '') && SHA.test(env.GITHUB_SHA ?? '') && env.GITHUB_SHA !== '0'.repeat(40) &&
    env.REVIEWED_SHA === env.GITHUB_SHA && /^[a-f0-9]{32}$/.test(env.CLOUDFLARE_ACCOUNT_ID ?? '') &&
    /^[A-Za-z0-9_-]{20,256}$/.test(env.CLOUDFLARE_API_TOKEN ?? '')
}

function untilAbort(read, signal) {
  if (signal.aborted) return Promise.reject(new Error('OWNER_FILE_LIVE_OUTCOME_REQUEST_TIMEOUT'))
  return new Promise((resolve, reject) => {
    let settled = false
    const finish = (complete, value) => {
      if (settled) return
      settled = true; signal.removeEventListener('abort', aborted); complete(value)
    }
    const aborted = () => finish(reject, new Error('OWNER_FILE_LIVE_OUTCOME_REQUEST_TIMEOUT'))
    signal.addEventListener('abort', aborted, { once: true })
    Promise.resolve().then(read).then(value => finish(resolve, value), error => finish(reject, error))
  })
}

async function boundedJson(response, signal) {
  const contentType = response.headers.get('content-type')?.split(';', 1)[0].trim().toLowerCase()
  const declared = response.headers.get('content-length')
  if (response.redirected || response.status >= 300 && response.status < 400) {
    void response.body?.cancel().catch(() => {}); fail('OWNER_FILE_LIVE_OUTCOME_REDIRECT_REFUSED')
  }
  if (response.status === 401 || response.status === 403) {
    void response.body?.cancel().catch(() => {}); fail('OWNER_FILE_LIVE_OUTCOME_ACCESS_UNAVAILABLE')
  }
  if (!response.ok || contentType !== 'application/json') {
    void response.body?.cancel().catch(() => {}); fail('OWNER_FILE_LIVE_OUTCOME_RESPONSE_UNVERIFIED')
  }
  if (declared !== null && (!/^\d+$/.test(declared) || Number(declared) > BYTE_LIMIT)) {
    void response.body?.cancel().catch(() => {}); fail('OWNER_FILE_LIVE_OUTCOME_RESPONSE_TOO_LARGE')
  }
  const reader = response.body?.getReader()
  if (!reader) fail('OWNER_FILE_LIVE_OUTCOME_RESPONSE_UNVERIFIED')
  const chunks = []; let bytes = 0
  try {
    for (;;) {
      const next = await untilAbort(() => reader.read(), signal)
      if (next.done) break
      bytes += next.value.byteLength
      if (bytes > BYTE_LIMIT) fail('OWNER_FILE_LIVE_OUTCOME_RESPONSE_TOO_LARGE')
      chunks.push(Buffer.from(next.value))
    }
    try { return JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(Buffer.concat(chunks, bytes))) }
    catch { fail('OWNER_FILE_LIVE_OUTCOME_RESPONSE_UNVERIFIED') }
  } finally {
    void reader.cancel().catch(() => {})
    try { reader.releaseLock() } catch { /* Cancellation handles a pending read. */ }
  }
}

function successfulEnvelope(body) {
  return object(body) && body.success === true &&
    (body.errors === undefined || Array.isArray(body.errors) && body.errors.length === 0)
}

// Official Workers REST examples use 32-hex IDs. The shared tail service's
// published Pages example binds wss://tail.developers.workers.dev/<that-id>.
// https://developers.cloudflare.com/api/resources/workers/subresources/scripts/subresources/tail/methods/create/
// https://developers.cloudflare.com/api/resources/pages/subresources/projects/subresources/deployments/subresources/tails/methods/create/
export function verifiedTailUrl(result, now) {
  if (!object(result) || typeof result.id !== 'string' || !TAIL_ID.test(result.id) || typeof result.url !== 'string' || result.url.length > 256 ||
      typeof result.expires_at !== 'string' || result.expires_at.length > 40 ||
      !Number.isFinite(Date.parse(result.expires_at)) || Date.parse(result.expires_at) <= now) fail('OWNER_FILE_LIVE_OUTCOME_TAIL_UNVERIFIED')
  let url
  try { url = new URL(result.url) } catch { fail('OWNER_FILE_LIVE_OUTCOME_TAIL_UNVERIFIED') }
  if (url.protocol !== 'wss:' || url.hostname !== 'tail.developers.workers.dev' || url.port || url.username || url.password ||
      url.search || url.hash || url.pathname !== '/' + result.id || url.href !== result.url) fail('OWNER_FILE_LIVE_OUTCOME_TAIL_UNVERIFIED')
  return url.href
}

/** TailEventMessage from official Wrangler createTail.ts/printing.ts. Epoch ms;
 * CPU/wall-time fields are not in that contract and are deliberately omitted. */
export function projectEvent(frame) {
  if (!object(frame)) fail('OWNER_FILE_LIVE_OUTCOME_FRAME_UNVERIFIED')
  if (!OUTCOMES.includes(frame.outcome) || frame.event?.request?.method !== 'GET') return null
  const rawUrl = frame.event.request.url
  if (typeof rawUrl !== 'string' || rawUrl.length > 8192) return null
  let url
  try { url = new URL(rawUrl) } catch { return null }
  if (!['https:', 'http:'].includes(url.protocol)) return null
  const match = ARTIFACT_PATH.exec(url.pathname)
  if (!match) return null
  if (!Number.isSafeInteger(frame.eventTimestamp) || frame.eventTimestamp < 0 || frame.eventTimestamp > 8_640_000_000_000_000)
    fail('OWNER_FILE_LIVE_OUTCOME_FRAME_UNVERIFIED')
  return { pathKind: match[1].startsWith('texture-') ? 'texture' : match[1],
    pathSha256: createHash('sha256').update(url.pathname).digest('hex'), outcome: frame.outcome,
    timestamp: new Date(frame.eventTimestamp).toISOString() }
}

function admitFrame(data) {
  let bytes
  if (typeof data === 'string') {
    if (data.length > BYTE_LIMIT) fail('OWNER_FILE_LIVE_OUTCOME_FRAME_TOO_LARGE')
    bytes = Buffer.byteLength(data)
  } else if (data instanceof Blob) bytes = data.size
  else if (data instanceof ArrayBuffer || ArrayBuffer.isView(data)) bytes = data.byteLength
  else fail('OWNER_FILE_LIVE_OUTCOME_FRAME_UNVERIFIED')
  if (bytes > BYTE_LIMIT) fail('OWNER_FILE_LIVE_OUTCOME_FRAME_TOO_LARGE')
}

async function frameText(data, signal) {
  admitFrame(data)
  if (typeof data === 'string') return data
  if (data instanceof Blob) {
    data = await untilAbort(() => data.arrayBuffer(), signal)
  }
  const bytes = data instanceof ArrayBuffer ? new Uint8Array(data)
    : ArrayBuffer.isView(data) ? new Uint8Array(data.buffer, data.byteOffset, data.byteLength) : null
  if (!bytes) fail('OWNER_FILE_LIVE_OUTCOME_FRAME_UNVERIFIED')
  if (bytes.byteLength > BYTE_LIMIT) fail('OWNER_FILE_LIVE_OUTCOME_FRAME_TOO_LARGE')
  try { return new TextDecoder('utf-8', { fatal: true }).decode(bytes) }
  catch { fail('OWNER_FILE_LIVE_OUTCOME_FRAME_UNVERIFIED') }
}

async function observe(socket, signal, output, observation) {
  return new Promise((resolve, reject) => {
    let finished = false, queue = Promise.resolve()
    const finish = (error, reason) => {
      if (finished) return
      finished = true
      for (const [name, handler] of listeners) socket.removeEventListener(name, handler)
      signal.removeEventListener('abort', aborted)
      try { socket.close(1000) } catch { /* REST cleanup remains mandatory. */ }
      if (error) reject(error)
      else { observation.stopReason = reason; resolve() }
    }
    const aborted = () => observation.connected ? finish(null, 'DEADLINE') : finish(new Error('OWNER_FILE_LIVE_OUTCOME_REQUEST_TIMEOUT'))
    const opened = () => {
      if (finished || observation.connected) return
      try {
        if (socket.protocol !== TAIL_PROTOCOL) fail('OWNER_FILE_LIVE_OUTCOME_TAIL_UNVERIFIED')
        socket.send(JSON.stringify({ debug: false }))
        observation.connected = true
        output({ status: 'OWNER_FILE_LIVE_OUTCOME_READY' })
      } catch (error) { finish(new Error(safeCode(error, 'OWNER_FILE_LIVE_OUTCOME_SOCKET_UNAVAILABLE'))) }
    }
    const message = event => {
      if (finished) return
      if (!observation.connected) { finish(new Error('OWNER_FILE_LIVE_OUTCOME_FRAME_UNVERIFIED')); return }
      if (observation.frames >= FRAME_LIMIT) return
      const frameNumber = ++observation.frames
      if (frameNumber === FRAME_LIMIT) socket.removeEventListener('message', message)
      // Admission happens before the queue can retain a burst behind a slow Blob.
      try { admitFrame(event.data) }
      catch (error) { finish(new Error(safeCode(error, 'OWNER_FILE_LIVE_OUTCOME_FRAME_UNVERIFIED'))); return }
      queue = queue.then(async () => {
        if (finished) return
        const text = await frameText(event.data, signal)
        if (finished) return
        let frame
        try { frame = JSON.parse(text) } catch { fail('OWNER_FILE_LIVE_OUTCOME_FRAME_UNVERIFIED') }
        const projected = projectEvent(frame)
        if (projected) observation.events.push(projected)
        if (observation.events.length >= EVENT_LIMIT) finish(null, 'MATCH_LIMIT')
        else if (frameNumber >= FRAME_LIMIT) finish(null, 'FRAME_LIMIT')
      }).catch(error => finish(new Error(safeCode(error, 'OWNER_FILE_LIVE_OUTCOME_FRAME_UNVERIFIED'))))
    }
    const failed = () => finish(new Error('OWNER_FILE_LIVE_OUTCOME_SOCKET_UNAVAILABLE'))
    const closed = () => finish(new Error('OWNER_FILE_LIVE_OUTCOME_SOCKET_CLOSED'))
    const listeners = [['open', opened], ['message', message], ['error', failed], ['close', closed]]
    for (const [name, handler] of listeners) socket.addEventListener(name, handler)
    signal.addEventListener('abort', aborted, { once: true })
    if (signal.aborted) aborted()
  })
}

export async function main(env = process.env, {
  fetcher = fetch, socketFactory = (url, protocol) => new WebSocket(url, protocol),
  persist = async (name, value) => writeFile(name, JSON.stringify(value) + '\n', { flag: 'wx', mode: 0o600 }),
  output = publicStatus, now = Date.now,
} = {}) {
  let recipient, contextVerified = false, startedAt = null, finishedAt = null, ownTailId = null
  let temporaryTailCreateAttempted = false, temporaryTailCreated = false, temporaryTailDeleted = false
  let tailCreateRequests = 0, tailDeleteRequests = 0, status = 'OWNER_FILE_LIVE_OUTCOME_CONTEXT_INVALID', verified = false
  const observation = { connected: false, frames: 0, events: [], stopReason: null }
  const endpoint = `https://api.cloudflare.com/client/v4/accounts/${env.CLOUDFLARE_ACCOUNT_ID}/workers/scripts/worldifact/tails`
  const headers = { Authorization: 'Bearer ' + env.CLOUDFLARE_API_TOKEN, Accept: 'application/json', 'Content-Type': 'application/json' }
  try {
    recipient = recipientKey(env.RECEIPT_PUBLIC_KEY_B64)
    const time = now()
    if (!validContext(env) || !Number.isSafeInteger(time) || time < 0 || time > 8_640_000_000_000_000) fail('OWNER_FILE_LIVE_OUTCOME_CONTEXT_INVALID')
    startedAt = new Date(time).toISOString(); contextVerified = true
    const deadline = AbortSignal.timeout(OBSERVATION_MS), createSignal = AbortSignal.any([deadline, AbortSignal.timeout(REQUEST_MS)])
    status = 'OWNER_FILE_LIVE_OUTCOME_REQUEST_UNAVAILABLE'
    const response = await untilAbort(() => {
      temporaryTailCreateAttempted = true; temporaryTailCreated = null; tailCreateRequests++
      return fetcher(endpoint, { method: 'POST', redirect: 'error', credentials: 'omit', signal: createSignal, headers, body: CREATE_BODY })
    }, createSignal)
    if (response.status === 401 || response.status === 403) temporaryTailCreated = false
    const body = await boundedJson(response, createSignal)
    if (!successfulEnvelope(body)) { if (body?.success === false) temporaryTailCreated = false; fail('OWNER_FILE_LIVE_OUTCOME_RESPONSE_UNVERIFIED') }
    temporaryTailCreated = true
    if (object(body.result) && typeof body.result.id === 'string' && TAIL_ID.test(body.result.id)) ownTailId = body.result.id
    const url = verifiedTailUrl(body.result, now())
    const lifetime = Math.min(OBSERVATION_MS, Math.max(1, Date.parse(body.result.expires_at) - now()))
    const signal = AbortSignal.any([deadline, AbortSignal.timeout(lifetime)])
    await observe(socketFactory(url, TAIL_PROTOCOL), signal, output, observation)
    status = observation.events.length ? 'OWNER_FILE_LIVE_OUTCOME_OBSERVED' : 'OWNER_FILE_LIVE_OUTCOME_NO_MATCH'
    verified = true
  } catch (error) {
    status = recipient ? safeCode(error, status) : 'OWNER_FILE_LIVE_OUTCOME_EVIDENCE_UNAVAILABLE'
  } finally {
    if (ownTailId) {
      try {
        const signal = AbortSignal.timeout(REQUEST_MS)
        const response = await untilAbort(() => {
          tailDeleteRequests++
          return fetcher(endpoint + '/' + ownTailId, { method: 'DELETE', redirect: 'error', credentials: 'omit', signal, headers })
        }, signal)
        if (!successfulEnvelope(await boundedJson(response, signal))) fail('OWNER_FILE_LIVE_OUTCOME_CLEANUP_UNCONFIRMED')
        temporaryTailDeleted = true
      } catch { status = 'OWNER_FILE_LIVE_OUTCOME_CLEANUP_UNCONFIRMED'; verified = false }
    } else if (temporaryTailCreated !== false) {
      status = 'OWNER_FILE_LIVE_OUTCOME_CLEANUP_UNCONFIRMED'; verified = false
    }
    if (contextVerified) finishedAt = new Date(now()).toISOString()
  }
  const report = { revision: 'worldifact-owner-file-live-outcome-v1', status, verified,
    githubRepository: 'teslaeco/WORLDIFACT', githubRunId: contextVerified ? env.GITHUB_RUN_ID : null,
    githubSha: contextVerified ? env.GITHUB_SHA : null, window: { start: startedAt, end: finishedAt },
    scope: 'saved-artifact GET error outcomes; pseudonymous pathname binding',
    pathBinding: 'SHA-256 of URL.pathname; encrypted only', noMatchDoesNotProveNoFailure: true,
    temporaryTailCreateAttempted, temporaryTailCreated, temporaryTailDeleted, tailCreateRequests, tailDeleteRequests,
    runtimeConfigChanged: false, providerCalls: 0, customerRecordsChanged: false,
    limits: { observationMs: OBSERVATION_MS, requestMs: REQUEST_MS, responseBytes: BYTE_LIMIT, frameBytes: BYTE_LIMIT,
      frames: FRAME_LIMIT, matchedEvents: EVENT_LIMIT }, ...observation }
  let encryptedEvidence = false
  try {
    if (!recipient) fail('OWNER_FILE_LIVE_OUTCOME_EVIDENCE_UNAVAILABLE')
    await persist(REPORT_FILE, sealSnapshot(report, recipient)); encryptedEvidence = true
  } catch { status = 'OWNER_FILE_LIVE_OUTCOME_EVIDENCE_UNAVAILABLE'; verified = false }
  output({ status, verified, temporaryTailCreated, temporaryTailDeleted, runtimeConfigChanged: false,
    providerCalls: 0, customerRecordsChanged: false, encryptedEvidence })
  return verified && encryptedEvidence ? 0 : 1
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().then(code => { process.exitCode = code }).catch(() => {
    publicStatus({ status: 'OWNER_FILE_LIVE_OUTCOME_EVIDENCE_UNAVAILABLE', verified: false,
      temporaryTailCreated: null, temporaryTailDeleted: false, runtimeConfigChanged: false,
      providerCalls: 0, customerRecordsChanged: false, encryptedEvidence: false })
    process.exitCode = 1
  })
}
