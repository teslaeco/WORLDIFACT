/** One bounded, read-only analytics query for the existing production Worker.
 * These are whole-Worker aggregates, never proof about one account or request.
 * Only an encrypted response and fixed public classifications leave the runner.
 */
import { createHash } from 'node:crypto'
import { writeFile } from 'node:fs/promises'
import { pathToFileURL } from 'node:url'
import { recipientKey, sealSnapshot } from './read-owner-account-preview.mjs'

export const GRAPHQL_ENDPOINT = 'https://api.cloudflare.com/client/v4/graphql'
export const WINDOW_START = '2026-10-21T12:04:00Z'
export const WINDOW_END = '2026-10-21T12:10:00Z'
export const RESPONSE_LIMIT_BYTES = 128 * 1024
export const REPORT_FILE = 'owner-file-worker-observation.sealed.json'
// Documented fields only; no introspection, duration estimate or broader query.
// https://developers.cloudflare.com/analytics/graphql-api/tutorials/querying-workers-metrics/
export const WORKER_QUERY = `query WorldifactOutcomes($accountTag: string!) {
  viewer {
    accounts(filter: {accountTag: $accountTag}) {
      workersInvocationsAdaptive(limit: 100, filter: {
        scriptName: "worldifact",
        datetime_geq: "2026-10-21T12:04:00Z",
        datetime_leq: "2026-10-21T12:10:00Z"
      }) {
        dimensions { status }
        sum { requests errors }
        quantiles { cpuTimeP99 }
      }
    }
  }
}`
const QUERY_SHA256 = createHash('sha256').update(WORKER_QUERY).digest('hex')
const ROW_LIMIT = 100
const SHA = /^[a-f0-9]{40}$/
const RUN_ID = /^[0-9]{4,20}$/
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value)
const numeric = value => typeof value === 'number' && Number.isFinite(value) && value >= 0 && value <= Number.MAX_SAFE_INTEGER
const fail = code => { throw new Error(code) }
const SAFE_CODES = new Set([
  'OWNER_FILE_WORKER_OBSERVED', 'OWNER_FILE_WORKER_NO_DATA', 'OWNER_FILE_WORKER_CONTEXT_INVALID',
  'OWNER_FILE_WORKER_ACCESS_UNAVAILABLE', 'OWNER_FILE_WORKER_HTTP_UNAVAILABLE', 'OWNER_FILE_WORKER_GRAPHQL_UNAVAILABLE',
  'OWNER_FILE_WORKER_RESPONSE_UNVERIFIED', 'OWNER_FILE_WORKER_RESPONSE_TOO_LARGE', 'OWNER_FILE_WORKER_READ_TIMEOUT',
  'OWNER_FILE_WORKER_REQUEST_UNAVAILABLE', 'OWNER_FILE_WORKER_REDIRECT_REFUSED', 'OWNER_FILE_WORKER_EVIDENCE_UNAVAILABLE',
])
const safeCode = (error, fallback) => SAFE_CODES.has(error?.message) ? error.message : fallback
const publicStatus = value => process.stdout.write(JSON.stringify(value) + '\n')

function validContext(env) {
  return env.OWNER_FILE_WORKER_CONFIRMATION === 'READ-OWNER-FILE-WORKER' &&
    env.GITHUB_REPOSITORY === 'teslaeco/WORLDIFACT' && env.GITHUB_EVENT_NAME === 'workflow_dispatch' &&
    env.GITHUB_REF === 'refs/heads/main' && env.GITHUB_RUN_ATTEMPT === '1' &&
    RUN_ID.test(env.GITHUB_RUN_ID ?? '') && SHA.test(env.GITHUB_SHA ?? '') && env.GITHUB_SHA !== '0'.repeat(40) &&
    env.REVIEWED_SHA === env.GITHUB_SHA && /^[a-f0-9]{32}$/.test(env.CLOUDFLARE_ACCOUNT_ID ?? '') &&
    /^[A-Za-z0-9_-]{20,256}$/.test(env.CLOUDFLARE_API_TOKEN ?? '')
}

/** Validate only the requested shape. Unknown outcome names remain encrypted. */
export function observationSummary(body) {
  if (!object(body)) fail('OWNER_FILE_WORKER_RESPONSE_UNVERIFIED')
  if (Array.isArray(body.errors) && body.errors.length) fail('OWNER_FILE_WORKER_GRAPHQL_UNAVAILABLE')
  if (body.errors !== undefined && body.errors !== null && !Array.isArray(body.errors)) fail('OWNER_FILE_WORKER_RESPONSE_UNVERIFIED')
  const accounts = body.data?.viewer?.accounts
  if (!Array.isArray(accounts) || accounts.length !== 1) fail('OWNER_FILE_WORKER_RESPONSE_UNVERIFIED')
  const source = accounts[0]?.workersInvocationsAdaptive
  if (!Array.isArray(source) || source.length > ROW_LIMIT) fail('OWNER_FILE_WORKER_RESPONSE_UNVERIFIED')
  const rows = source.map(row => {
    if (!object(row) || !object(row.dimensions) || typeof row.dimensions.status !== 'string' ||
        !/^[A-Za-z][A-Za-z0-9_-]{0,127}$/.test(row.dimensions.status) || !object(row.sum) ||
        !numeric(row.sum.requests) || !numeric(row.sum.errors) || !object(row.quantiles) ||
        row.quantiles.cpuTimeP99 !== null && !numeric(row.quantiles.cpuTimeP99)) fail('OWNER_FILE_WORKER_RESPONSE_UNVERIFIED')
    return { status: row.dimensions.status, requests: row.sum.requests, errors: row.sum.errors, cpuTimeP99: row.quantiles.cpuTimeP99 }
  })
  const totalRequests = rows.reduce((sum, row) => sum + row.requests, 0)
  const totalErrors = rows.reduce((sum, row) => sum + row.errors, 0)
  if (!numeric(totalRequests) || !numeric(totalErrors)) fail('OWNER_FILE_WORKER_RESPONSE_UNVERIFIED')
  return { rowCount: rows.length, totalRequests, totalErrors, rows, rowLimit: ROW_LIMIT, mayBeTruncated: rows.length === ROW_LIMIT }
}

function untilAbort(read, signal) {
  if (signal.aborted) return Promise.reject(new Error('OWNER_FILE_WORKER_READ_TIMEOUT'))
  return new Promise((resolve, reject) => {
    let settled = false
    const finish = (complete, value) => {
      if (settled) return
      settled = true
      signal.removeEventListener('abort', aborted)
      complete(value)
    }
    const aborted = () => finish(reject, new Error('OWNER_FILE_WORKER_READ_TIMEOUT'))
    signal.addEventListener('abort', aborted, { once: true })
    Promise.resolve().then(read).then(value => finish(resolve, value), error => finish(reject, error))
  })
}

async function boundedResponse(response, signal) {
  const contentType = response.headers.get('content-type')?.split(';', 1)[0].trim().toLowerCase()
  const declared = response.headers.get('content-length')
  const evidence = { httpStatus: response.status, contentType: contentType === 'application/json' ? 'JSON' : 'NON_JSON',
    bodyBase64: '', bytes: 0, complete: false, readFailure: null }
  if (response.redirected || response.status >= 300 && response.status < 400) {
    void response.body?.cancel().catch(() => {})
    return { ...evidence, readFailure: 'OWNER_FILE_WORKER_REDIRECT_REFUSED' }
  }
  if (declared !== null && (!/^\d+$/.test(declared) || Number(declared) > RESPONSE_LIMIT_BYTES)) {
    void response.body?.cancel().catch(() => {})
    return { ...evidence, readFailure: /^\d+$/.test(declared) ? 'OWNER_FILE_WORKER_RESPONSE_TOO_LARGE' : 'OWNER_FILE_WORKER_RESPONSE_UNVERIFIED' }
  }
  const reader = response.body?.getReader()
  if (!reader) return { ...evidence, readFailure: 'OWNER_FILE_WORKER_RESPONSE_UNVERIFIED' }
  const chunks = []
  try {
    for (;;) {
      const next = await untilAbort(() => reader.read(), signal)
      if (next.done) { evidence.complete = true; break }
      const remaining = RESPONSE_LIMIT_BYTES - evidence.bytes
      const take = Math.min(remaining, next.value.byteLength)
      if (take) { chunks.push(Buffer.from(next.value.subarray(0, take))); evidence.bytes += take }
      if (next.value.byteLength > remaining) fail('OWNER_FILE_WORKER_RESPONSE_TOO_LARGE')
    }
  } catch (error) {
    evidence.readFailure = signal.aborted ? 'OWNER_FILE_WORKER_READ_TIMEOUT'
      : safeCode(error, 'OWNER_FILE_WORKER_RESPONSE_UNVERIFIED')
  } finally {
    // Cancellation must not extend the single 25-second network deadline.
    void reader.cancel().catch(() => {})
    try { reader.releaseLock() } catch { /* A pending read is cancelled above. */ }
  }
  evidence.bodyBase64 = Buffer.concat(chunks, evidence.bytes).toString('base64')
  return evidence
}

export async function main(env = process.env, {
  fetcher = fetch,
  persist = async (name, value) => writeFile(name, JSON.stringify(value) + '\n', { flag: 'wx', mode: 0o600 }),
  output = publicStatus, now = Date.now,
} = {}) {
  let recipient, contextVerified = false, observedAt = null, response = null, summary = null, analyticsRequests = 0
  let status = 'OWNER_FILE_WORKER_CONTEXT_INVALID', verified = false
  try {
    recipient = recipientKey(env.RECEIPT_PUBLIC_KEY_B64)
    if (!validContext(env)) fail('OWNER_FILE_WORKER_CONTEXT_INVALID')
    const time = now()
    if (!Number.isSafeInteger(time) || time < Date.parse(WINDOW_END)) fail('OWNER_FILE_WORKER_CONTEXT_INVALID')
    observedAt = new Date(time).toISOString()
    contextVerified = true
    status = 'OWNER_FILE_WORKER_REQUEST_UNAVAILABLE'
    const signal = AbortSignal.timeout(25_000)
    const fetched = await untilAbort(() => {
      analyticsRequests++
      return fetcher(GRAPHQL_ENDPOINT, {
        method: 'POST', redirect: 'error', credentials: 'omit', signal,
        headers: { Authorization: 'Bearer ' + env.CLOUDFLARE_API_TOKEN, Accept: 'application/json', 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: WORKER_QUERY, variables: { accountTag: env.CLOUDFLARE_ACCOUNT_ID } }),
      })
    }, signal)
    response = await boundedResponse(fetched, signal)
    if (response.httpStatus === 401 || response.httpStatus === 403) fail('OWNER_FILE_WORKER_ACCESS_UNAVAILABLE')
    if (response.readFailure) fail(response.readFailure)
    if (response.httpStatus !== 200) fail('OWNER_FILE_WORKER_HTTP_UNAVAILABLE')
    if (!response.complete || response.contentType !== 'JSON') fail('OWNER_FILE_WORKER_RESPONSE_UNVERIFIED')
    let body
    try { body = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(Buffer.from(response.bodyBase64, 'base64'))) }
    catch { fail('OWNER_FILE_WORKER_RESPONSE_UNVERIFIED') }
    summary = observationSummary(body)
    status = summary.rowCount ? 'OWNER_FILE_WORKER_OBSERVED' : 'OWNER_FILE_WORKER_NO_DATA'
    // Verified means a bounded, valid analytics response, not a proven cause.
    verified = true
  } catch (error) {
    status = recipient ? safeCode(error, status) : 'OWNER_FILE_WORKER_EVIDENCE_UNAVAILABLE'
  }
  const report = { revision: 'worldifact-owner-file-worker-observation-v1', status, verified, readOnly: true,
    scope: 'whole-worker-aggregates; not per-account or per-request evidence',
    diagnosisConfirmed: false, samplingAndAggregationMayApply: true,
    githubRepository: 'teslaeco/WORLDIFACT', githubRunId: contextVerified ? env.GITHUB_RUN_ID : null,
    githubSha: contextVerified ? env.GITHUB_SHA : null, observedAt,
    window: { start: WINDOW_START, end: WINDOW_END }, query: { name: 'WorldifactOutcomes', sha256: QUERY_SHA256, scriptName: 'worldifact' },
    analyticsRequests, providerCalls: 0, customerRecordsChanged: false, resourcesChanged: false, response, summary }
  let encryptedEvidence = false
  try {
    if (!recipient) fail('OWNER_FILE_WORKER_EVIDENCE_UNAVAILABLE')
    await persist(REPORT_FILE, sealSnapshot(report, recipient))
    encryptedEvidence = true
  } catch { status = 'OWNER_FILE_WORKER_EVIDENCE_UNAVAILABLE'; verified = false }
  output({ status, verified, readOnly: true, providerCalls: 0, customerRecordsChanged: false, encryptedEvidence })
  return verified && encryptedEvidence ? 0 : 1
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().then(code => { process.exitCode = code }).catch(() => {
    publicStatus({ status: 'OWNER_FILE_WORKER_EVIDENCE_UNAVAILABLE', verified: false, readOnly: true,
      providerCalls: 0, customerRecordsChanged: false, encryptedEvidence: false })
    process.exitCode = 1
  })
}
