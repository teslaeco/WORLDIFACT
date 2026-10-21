/** Two bounded, read-only observations of the existing production Worker.
 * These are whole-Worker aggregates, never proof about one account or request.
 * Only an encrypted response and fixed public classifications leave the runner.
 */
import { createHash } from 'node:crypto'
import { writeFile } from 'node:fs/promises'
import { pathToFileURL } from 'node:url'
import { recipientKey, sealSnapshot } from './read-owner-account-preview.mjs'

export const GRAPHQL_ENDPOINT = 'https://api.cloudflare.com/client/v4/graphql'
export const WINDOW_START = '2026-10-21T12:57:00Z'
export const WINDOW_END = '2026-10-21T13:01:00Z'
export const RESPONSE_LIMIT_BYTES = 128 * 1024
export const REPORT_FILE = 'owner-file-worker-observation.sealed.json'
// Documented fields only; no introspection, duration estimate or broader query.
// https://developers.cloudflare.com/analytics/graphql-api/tutorials/querying-workers-metrics/
// https://developers.cloudflare.com/changelog/post/2026-06-30-memory-usage-metrics/
export const WORKER_QUERY = `query WorldifactOutcomes($accountTag: string!) {
  viewer {
    accounts(filter: {accountTag: $accountTag}) {
      workersInvocationsAdaptive(limit: 100, filter: {
        scriptName: "worldifact",
        datetime_geq: "2026-10-21T12:57:00Z",
        datetime_leq: "2026-10-21T13:01:00Z"
      }) {
        dimensions { status }
        sum { requests errors subrequests }
        quantiles { cpuTimeP99 memoryUsageBytesP99 }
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
        !numeric(row.sum.requests) || !numeric(row.sum.errors) || !numeric(row.sum.subrequests) || !object(row.quantiles) ||
        row.quantiles.cpuTimeP99 !== null && !numeric(row.quantiles.cpuTimeP99) ||
        row.quantiles.memoryUsageBytesP99 !== null && !numeric(row.quantiles.memoryUsageBytesP99)) fail('OWNER_FILE_WORKER_RESPONSE_UNVERIFIED')
    return { status: row.dimensions.status, requests: row.sum.requests, errors: row.sum.errors, subrequests: row.sum.subrequests,
      cpuTimeP99: row.quantiles.cpuTimeP99, memoryUsageBytesP99: row.quantiles.memoryUsageBytesP99 }
  })
  const totalRequests = rows.reduce((sum, row) => sum + row.requests, 0)
  const totalErrors = rows.reduce((sum, row) => sum + row.errors, 0)
  if (!numeric(totalRequests) || !numeric(totalErrors)) fail('OWNER_FILE_WORKER_RESPONSE_UNVERIFIED')
  return { rowCount: rows.length, totalRequests, totalErrors, rows, rowLimit: ROW_LIMIT, mayBeTruncated: rows.length === ROW_LIMIT }
}

const unavailableSettings = status => ({ status, verified: false,
  limits: { cpu_ms: { status: 'UNAVAILABLE', value: null }, subrequests: { status: 'UNAVAILABLE', value: null } },
  compatibility_date: null, compatibility_flags: null })

/** Project only known settings fields. Raw settings, bindings and variables are never evidence. */
export function settingsSummary(body) {
  if (!object(body) || body.success !== true || !object(body.result) ||
      body.errors !== undefined && (!Array.isArray(body.errors) || body.errors.length)) fail('OWNER_FILE_WORKER_RESPONSE_UNVERIFIED')
  const source = body.result
  const limit = name => {
    if (source.limits === undefined || object(source.limits) && !Object.hasOwn(source.limits, name)) return { status: 'NOT_EXPLICIT', value: null }
    const value = object(source.limits) ? source.limits[name] : undefined
    return Number.isSafeInteger(value) && value >= 0 ? { status: 'EXPLICIT', value } : { status: 'INVALID', value: null }
  }
  const limits = { cpu_ms: limit('cpu_ms'), subrequests: limit('subrequests') }
  const date = source.compatibility_date, flags = source.compatibility_flags
  const validDate = date === undefined || typeof date === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(date) &&
    Number.isFinite(Date.parse(date)) && new Date(date).toISOString().slice(0, 10) === date
  const validFlags = flags === undefined || Array.isArray(flags) && flags.length <= 128 &&
    flags.every(flag => typeof flag === 'string' && /^[a-z][a-z0-9_]{0,127}$/.test(flag))
  const verified = validDate && validFlags && Object.values(limits).every(value => value.status !== 'INVALID')
  return { status: verified ? 'OWNER_FILE_WORKER_OBSERVED' : 'OWNER_FILE_WORKER_RESPONSE_UNVERIFIED', verified, limits,
    compatibility_date: validDate && date !== undefined ? date : null,
    compatibility_flags: validFlags && flags !== undefined ? [...flags] : null }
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

function responseJson(response) {
  if (response.httpStatus === 401 || response.httpStatus === 403) fail('OWNER_FILE_WORKER_ACCESS_UNAVAILABLE')
  if (response.readFailure) fail(response.readFailure)
  if (response.httpStatus !== 200) fail('OWNER_FILE_WORKER_HTTP_UNAVAILABLE')
  if (!response.complete || response.contentType !== 'JSON') fail('OWNER_FILE_WORKER_RESPONSE_UNVERIFIED')
  try { return JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(Buffer.from(response.bodyBase64, 'base64'))) }
  catch { fail('OWNER_FILE_WORKER_RESPONSE_UNVERIFIED') }
}

async function readAnalytics(env, fetcher, signal) {
  let response = null
  try {
    const fetched = await untilAbort(() => fetcher(GRAPHQL_ENDPOINT, {
      method: 'POST', redirect: 'error', credentials: 'omit', signal,
      headers: { Authorization: 'Bearer ' + env.CLOUDFLARE_API_TOKEN, Accept: 'application/json', 'Content-Type': 'application/json' },
      body: JSON.stringify({ query: WORKER_QUERY, variables: { accountTag: env.CLOUDFLARE_ACCOUNT_ID } }),
    }), signal)
    response = await boundedResponse(fetched, signal)
    const summary = observationSummary(responseJson(response))
    return { status: summary.rowCount ? 'OWNER_FILE_WORKER_OBSERVED' : 'OWNER_FILE_WORKER_NO_DATA', verified: true, response, summary }
  } catch (error) {
    return { status: safeCode(error, 'OWNER_FILE_WORKER_REQUEST_UNAVAILABLE'), verified: false, response, summary: null }
  }
}

async function readSettings(env, fetcher, signal) {
  try {
    const fetched = await untilAbort(() => fetcher(`https://api.cloudflare.com/client/v4/accounts/${env.CLOUDFLARE_ACCOUNT_ID}/workers/scripts/worldifact/settings`, {
      method: 'GET', redirect: 'error', credentials: 'omit', signal,
      headers: { Authorization: 'Bearer ' + env.CLOUDFLARE_API_TOKEN, Accept: 'application/json' },
    }), signal)
    // This bounded raw body is transient: only settingsSummary may enter the report.
    return settingsSummary(responseJson(await boundedResponse(fetched, signal)))
  } catch (error) { return unavailableSettings(safeCode(error, 'OWNER_FILE_WORKER_REQUEST_UNAVAILABLE')) }
}

export async function main(env = process.env, {
  fetcher = fetch,
  persist = async (name, value) => writeFile(name, JSON.stringify(value) + '\n', { flag: 'wx', mode: 0o600 }),
  output = publicStatus, now = Date.now,
} = {}) {
  let recipient, contextVerified = false, observedAt = null, response = null, summary = null, settings = null
  let analyticsRequests = 0, settingsRequests = 0
  let status = 'OWNER_FILE_WORKER_CONTEXT_INVALID', verified = false
  try {
    recipient = recipientKey(env.RECEIPT_PUBLIC_KEY_B64)
    if (!validContext(env)) fail('OWNER_FILE_WORKER_CONTEXT_INVALID')
    const time = now()
    if (!Number.isSafeInteger(time) || time < Date.parse(WINDOW_END)) fail('OWNER_FILE_WORKER_CONTEXT_INVALID')
    observedAt = new Date(time).toISOString()
    contextVerified = true
    status = 'OWNER_FILE_WORKER_REQUEST_UNAVAILABLE'
    // One shared deadline bounds both requests and their complete response bodies.
    const signal = AbortSignal.timeout(25_000)
    const [analytics, projectedSettings] = await Promise.all([
      readAnalytics(env, (url, init) => { analyticsRequests++; return fetcher(url, init) }, signal),
      readSettings(env, (url, init) => { settingsRequests++; return fetcher(url, init) }, signal),
    ])
    response = analytics.response; summary = analytics.summary; settings = projectedSettings
    status = !analytics.verified ? analytics.status : !settings.verified ? settings.status : analytics.status
    // Verified means both bounded responses were valid, not a proven cause.
    verified = analytics.verified && settings.verified
  } catch (error) {
    status = recipient ? safeCode(error, status) : 'OWNER_FILE_WORKER_EVIDENCE_UNAVAILABLE'
  }
  const report = { revision: 'worldifact-owner-file-worker-observation-v2', status, verified, readOnly: true,
    scope: 'whole-worker-aggregates; not per-account or per-request evidence',
    diagnosisConfirmed: false, resourceCause: 'NOT_ESTABLISHED', samplingAndAggregationMayApply: true,
    memoryMetricScope: 'shared-isolate memory; not per-request evidence', cpuTimeP99Unit: 'NOT_CONFIRMED',
    settingsScope: 'script-settings; active-version identity not verified',
    githubRepository: 'teslaeco/WORLDIFACT', githubRunId: contextVerified ? env.GITHUB_RUN_ID : null,
    githubSha: contextVerified ? env.GITHUB_SHA : null, observedAt,
    window: { start: WINDOW_START, end: WINDOW_END }, query: { name: 'WorldifactOutcomes', sha256: QUERY_SHA256, scriptName: 'worldifact' },
    analyticsRequests, settingsRequests, providerCalls: 0, customerRecordsChanged: false, resourcesChanged: false, response, summary, settings }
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
