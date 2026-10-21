/** Privileged operator reservation bridge, never a customer login or provider.
 * The caller supplies only an ephemeral proof. Terms and owner are fixed in the
 * reviewed temporary Worker source, and every ambiguous POST becomes GET-only.
 */
import { OWNER_SCOPE_SHA256, validPoints } from '../owner_account_read/worker.mjs'

export const RUN_ID = 'worldifact-overnight-2026-10-21'
export const APPROVAL_ID = '7dd1bdeb-c322-44dd-8b38-f8d6b1a7d082'
export const IMAGE = 'ghcr.io/teslaeco/worldifact-runpod3d@sha256:71ef1ee205d5ca4704650a73b6a463323d20b261dd578e15170a93fc9a991299'
export const TERM_FIELDS = ['runId', 'approvalId', 'jobId', 'fingerprint', 'image', 'scope', 'capCents', 'breakdown']
const COST_FIELDS = ['planningCents', 'imageCents', 'gpuCents', 'storageCents', 'transferCents']
const ROW_FIELDS = [...TERM_FIELDS, 'revision', 'fundingMode', 'pointDebit', 'pointHold', 'at', 'accountPoints']
const START = Date.parse('2026-10-21T00:00:00.000Z'), END = Date.parse('2026-11-20T00:00:00.000Z')
const UUID = /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/
const ACCOUNT = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value)
const integer = (value, max = Number.MAX_SAFE_INTEGER) => Number.isSafeInteger(value) && value >= 0 && value <= max
const exact = (value, keys) => object(value) && Object.keys(value).length === keys.length && Object.keys(value).every(key => keys.includes(key))
const fail = () => { throw new Error('OPERATOR_BUDGET_UNVERIFIED') }
const json = (value, status = 200) => Response.json(value, { status, headers: { 'Cache-Control': 'private, no-store', 'Referrer-Policy': 'no-referrer' } })

/** HTTP runtimes expose even an empty POST as a stream. Require actual EOF,
 * not a null body object, before touching the account. Never accept caller data.
 */
export async function hasEmptyBridgeBody(request, timeoutMs = 1000) {
  const length = request.headers.get('Content-Length')
  if (length !== null && length !== '0') return false
  if (request.body === null) return true
  let reader, timer
  try {
    reader = request.body.getReader()
    const first = await Promise.race([reader.read(), new Promise(resolve => { timer = setTimeout(() => resolve(null), timeoutMs) })])
    return first?.done === true
  } catch { return false }
  finally {
    clearTimeout(timer)
    if (reader) void reader.cancel().catch(() => {})
  }
}

export function same(a, b) {
  if (a === b) return true
  if (Array.isArray(a) && Array.isArray(b)) return a.length === b.length && a.every((value, index) => same(value, b[index]))
  return object(a) && object(b) && Object.keys(a).length === Object.keys(b).length && Object.keys(a).every(key => Object.hasOwn(b, key) && same(a[key], b[key]))
}

export function validTerms(value, ownerHash = OWNER_SCOPE_SHA256) {
  return exact(value, TERM_FIELDS) && value.runId === RUN_ID && value.approvalId === APPROVAL_ID && UUID.test(value.jobId ?? '') &&
    /^[a-f0-9]{64}$/.test(value.fingerprint ?? '') && value.image === IMAGE && value.scope === ownerHash &&
    integer(value.capCents, 2000) && value.capCents > 0 && exact(value.breakdown, COST_FIELDS) &&
    COST_FIELDS.every(key => integer(value.breakdown[key], 2000)) && value.breakdown.gpuCents > 0 &&
    COST_FIELDS.reduce((sum, key) => sum + value.breakdown[key], 0) === value.capCents
}

const terms = row => Object.fromEntries(TERM_FIELDS.map(key => [key, row?.[key]]))
function validRow(row, ownerHash, now) {
  if (!exact(row, ROW_FIELDS) || !validTerms(terms(row), ownerHash) || row.revision !== 1 || row.fundingMode !== 'operator-funded' ||
      row.pointDebit !== 0 || row.pointHold !== 0 || !integer(row.at) || row.at < START || row.at >= END || row.at > now ||
      !exact(row.accountPoints, ['balance', 'held', 'available', 'effectiveNewPointAllowance'])) return false
  const p = row.accountPoints
  return integer(p.balance) && integer(p.held) && integer(p.available) && p.available === p.balance - p.held &&
    integer(p.effectiveNewPointAllowance, 1200) && p.effectiveNewPointAllowance <= p.available
}

/** Validate live account data and all non-recyclable run liabilities, not just
 * the one reservation. Historical account liabilities remain in the snapshot.
 */
export function validSummary(value, ownerHash = OWNER_SCOPE_SHA256, now = Date.now()) {
  if (!object(value) || value.runId !== RUN_ID || value.approvalId !== APPROVAL_ID || value.operatorFunded !== true ||
      value.pointDebit !== 0 || value.pointHold !== 0 || value.pointsCap !== 1200 || value.maxProviderCents !== 2000 ||
      !integer(value.committedCents, 2000) || value.remainingCents !== 2000 - value.committedCents || value.actualProviderCents !== null ||
      value.liabilityBasis !== 'reserved-ceiling' || value.noRecycling !== true || value.generationStarted !== false ||
      !Array.isArray(value.blockReasons) || value.blockReasons.length > 5 || !value.blockReasons.every(code => [
        'ACCOUNT_BALANCE_UNVERIFIED', 'BILLING_REVIEW_REQUIRED', 'ACCOUNT_JOB_SCAN_INCOMPLETE', 'ACCOUNT_JOB_RECORD_UNVERIFIED', 'OPERATOR_AUTHORITY_INACTIVE',
      ].includes(code)) || !Array.isArray(value.reservations) || value.reservations.length > 100 ||
      !object(value.account) || value.account.version !== 1 || value.account.readOnly !== true || value.account.currency !== 'USD' ||
      !validPoints(value.account.customerPoints) || value.account.customerPoints.available < 0 || !object(value.account.jobs)) return false
  const p = value.account.customerPoints, jobs = value.account.jobs
  if (jobs.scanLimit !== 256 || !integer(jobs.scanned, 256) || typeof jobs.partial !== 'boolean' ||
      !['complete', 'partial', 'unavailable', 'invalid'].includes(jobs.scanStatus) || !object(jobs.states) || !object(jobs.routes) ||
      !integer(jobs.states.unknown, 256) || !integer(jobs.routes.unknown, 256)) return false
  if (value.blockReasons.length === 0 && (jobs.partial || jobs.scanStatus !== 'complete' || jobs.states.unknown !== 0 || jobs.routes.unknown !== 0 || now < START || now >= END)) return false
  let total = 0; const ids = new Set()
  for (const row of value.reservations) {
    if (!validRow(row, ownerHash, now) || ids.has(row.jobId)) return false
    ids.add(row.jobId); total += row.capCents
  }
  const first = value.reservations[0], initialAllowance = first ? Math.min(1200, first.accountPoints.available) : 1200
  if (value.reservations.some(row => row.at < first.at || row.accountPoints.effectiveNewPointAllowance !== Math.min(initialAllowance, row.accountPoints.available))) return false
  return total === value.committedCents && value.effectiveNewPointAllowance === Math.min(initialAllowance, p.available)
}

async function boundedJson(response) {
  if (![200, 400, 403, 409, 429, 503].includes(response.status) || !response.headers.get('content-type')?.includes('application/json')) fail()
  const reader = response.body?.getReader(); if (!reader) fail()
  const chunks = []; let size = 0
  try {
    for (;;) {
      const { done, value } = await reader.read(); if (done) break
      size += value.byteLength; if (size > 196608) fail(); chunks.push(value)
    }
    const bytes = new Uint8Array(size); let offset = 0
    for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.byteLength }
    return { status: response.status, body: JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes)) }
  } finally { await reader.cancel().catch(() => {}) }
}

/** ownerHash and clock are inert fixture seams, never request parameters. */
export async function operatorBudgetBridge(request, namespace, scope, { ownerHash = OWNER_SCOPE_SHA256, now = Date.now } = {}) {
  const startedAt = now(), url = new URL(request.url)
  if (!object(scope) || !ACCOUNT.test(scope.uid ?? '') || !/^[a-f0-9]{64}$/.test(scope.proof ?? '') ||
      request.headers.get('X-WORLDIFACT-Operator-Budget-Proof') !== scope.proof || !validTerms(scope.terms, ownerHash) ||
      !integer(scope.expiresAt) || startedAt >= scope.expiresAt || scope.expiresAt - startedAt > 180000 ||
      !integer(scope.jobExpiresAt) || scope.jobExpiresAt <= startedAt || scope.jobExpiresAt > startedAt + 86400000 ||
      url.search || !(['GET', 'POST'].includes(request.method)) ||
      request.method === 'GET' && url.pathname !== '/status' || request.method === 'POST' && url.pathname !== '/reserve')
    return json({ fresh: false, error: 'OPERATOR_BRIDGE_DENIED' }, 403)
  const hash = [...new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(scope.uid)))].map(byte => byte.toString(16).padStart(2, '0')).join('')
  if (hash !== ownerHash || !await hasEmptyBridgeBody(request)) return json({ fresh: false, error: 'OPERATOR_BRIDGE_DENIED' }, 403)
  let latest = null, phase = 'READ_BEFORE', postAttempted = false, repeated = false
  const envelope = (fresh = false, reservation = null) => ({ revision: 'worldifact-operator-budget-bridge-v1', ownerScopeSha256: ownerHash,
    fresh, repeated, readOnly: !fresh, postAttempted, phase, readAt: new Date(now()).toISOString(),
    ...(reservation ? { reservation } : {}), state: latest })
  try {
    const stub = namespace.get(namespace.idFromName(`account:v1:${scope.uid}`))
    async function call(method) {
      if (now() >= scope.expiresAt || now() >= scope.jobExpiresAt) fail()
      // Fixed internal route only; no external provider or caller-supplied URL.
      const result = await boundedJson(await stub.fetch(new Request('https://entitlements.internal/operator-run-budget', {
        method, redirect: 'manual', headers: { 'X-WORLDIFACT-Verified-Account': scope.uid, ...(method === 'POST' ? { 'Content-Type': 'application/json' } : {}) },
        ...(method === 'POST' ? { body: JSON.stringify(scope.terms) } : {}), signal: AbortSignal.timeout(Math.min(12000, scope.expiresAt - now())),
      })))
      latest = result.body
      return result
    }
    function readVerified(result) {
      if (result.status !== 200 || !validSummary(result.body, ownerHash, now()) || result.body.readOnly !== true || typeof result.body.canReserve !== 'boolean') fail()
      return result.body
    }
    const before = readVerified(await call('GET'))
    const existing = before.reservations.find(row => row.jobId === scope.terms.jobId)
    if (existing) { repeated = same(terms(existing), scope.terms); phase = repeated ? 'EXISTING_RESERVATION_READ_ONLY' : 'TERMS_CHANGED'; return json(envelope()) }
    if (request.method === 'GET') { phase = 'STATUS_ONLY'; return json(envelope()) }
    if (before.blockReasons.length || !before.canReserve || before.remainingCents < scope.terms.capCents) { phase = 'ADMISSION_BLOCKED'; return json(envelope()) }
    phase = 'RESERVE_ONCE'; postAttempted = true
    let answer
    try { answer = await call('POST') }
    catch {
      phase = 'POST_ACK_UNCONFIRMED'
      try { readVerified(await call('GET')) } catch { /* Never retry an ambiguous mutation. */ }
      return json(envelope())
    }
    const admitted = answer.body
    if (answer.status !== 200 || !validSummary(admitted, ownerHash, now()) || admitted.reserved !== true || admitted.repeated !== false ||
        admitted.readOnly !== false || admitted.blockReasons.length || !validRow(admitted.reservation, ownerHash, now()) ||
        !same(terms(admitted.reservation), scope.terms) || !same(admitted.reservations.find(row => row.jobId === scope.terms.jobId), admitted.reservation)) {
      repeated = admitted?.repeated === true; phase = repeated ? 'REPEATED_RESERVATION_READ_ONLY' : 'RESERVATION_UNCONFIRMED'; return json(envelope())
    }
    phase = 'READ_AFTER'
    const final = readVerified(await call('GET')), reservation = final.reservations.find(row => row.jobId === scope.terms.jobId)
    if (final.blockReasons.length || !same(reservation, admitted.reservation) || now() - reservation.at > 60000 ||
        now() >= scope.expiresAt || now() >= scope.jobExpiresAt) fail()
    phase = 'FRESH_RESERVATION_VERIFIED'
    return json(envelope(true, reservation))
  } catch { return json(envelope(), 503) }
}
