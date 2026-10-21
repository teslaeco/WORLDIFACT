import { adminBudget, reserveAdminBudget, type AdminAllocation } from './adminEntitlement.ts'
import type { EntitlementEnv, EntitlementStorage } from './entitlements.ts'
import type { GenerationFundingSnapshot } from '../src/lib/generationFunding.ts'

/** A new owner approval, independent of all historical grants and customer funds. */
export const OPERATOR_RUN_ID = 'worldifact-overnight-2026-10-21'
export const OPERATOR_RUN_APPROVAL = '7dd1bdeb-c322-44dd-8b38-f8d6b1a7d082'
export const OPERATOR_RUN_PATH = '/operator-run-budget'
export const OPERATOR_RUN_STATE = `operator-run:v1:${OPERATOR_RUN_ID}`
export const OPERATOR_JOB_PREFIX = `operator-job:v1:${OPERATOR_RUN_ID}:`
export const OPERATOR_IMAGE = 'ghcr.io/teslaeco/worldifact-runpod3d@sha256:71ef1ee205d5ca4704650a73b6a463323d20b261dd578e15170a93fc9a991299'
const OWNER_SHA = '55055d5f79ce5573d5fb08fb0b0ca7295fe32385ba172872dc2843b51d5d7249'
const START = Date.parse('2026-10-21T00:00:00.000Z')
const END = Date.parse('2026-11-20T00:00:00.000Z')
const CENTS = 2000, POINTS = 1200, MAX_JOBS = 100
const POOL_KEY = 'admin-allocation:v1:' + OPERATOR_RUN_APPROVAL
const UUID = /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/
const ACCOUNT = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/
const HASH = /^[a-f0-9]{64}$/
const COST_FIELDS = ['planningCents', 'imageCents', 'gpuCents', 'storageCents', 'transferCents'] as const
const TERM_FIELDS = ['runId', 'approvalId', 'jobId', 'fingerprint', 'image', 'scope', 'capCents', 'breakdown']
const ROW_FIELDS = [...TERM_FIELDS, 'revision', 'fundingMode', 'pointDebit', 'pointHold', 'at', 'accountPoints']
type Breakdown = Record<typeof COST_FIELDS[number], number>
export type OperatorTerms = { runId: typeof OPERATOR_RUN_ID; approvalId: typeof OPERATOR_RUN_APPROVAL; jobId: string; fingerprint: string; image: typeof OPERATOR_IMAGE; scope: string; capCents: number; breakdown: Breakdown }
type PointSnapshot = { balance: number; held: number; available: number; effectiveNewPointAllowance: number }
type Reservation = OperatorTerms & { revision: 1; fundingMode: 'operator-funded'; pointDebit: 0; pointHold: 0; at: number; accountPoints: PointSnapshot }
type RunState = { revision: 1; runId: typeof OPERATOR_RUN_ID; approvalId: typeof OPERATOR_RUN_APPROVAL; createdAt: number; initialPointAllowance: number; reservations: Reservation[] }
type Result = { status: number; body: Record<string, unknown> }
export type OperatorFundingReader = (storage: EntitlementStorage, accountId: string, now: number) => Promise<GenerationFundingSnapshot>
const record = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v)
const exact = (v: Record<string, unknown>, keys: readonly string[]) => Object.keys(v).length === keys.length && Object.keys(v).every(k => keys.includes(k))
const integer = (v: unknown, max = Number.MAX_SAFE_INTEGER): v is number => typeof v === 'number' && Number.isSafeInteger(v) && v >= 0 && v <= max
const sha = async (value: string) => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(value))), b => b.toString(16).padStart(2, '0')).join('')
const same = (a: unknown, b: unknown): boolean => {
  if (a === b) return true
  if (Array.isArray(a) && Array.isArray(b)) return a.length === b.length && a.every((v, i) => same(v, b[i]))
  return record(a) && record(b) && Object.keys(a).length === Object.keys(b).length && Object.keys(a).every(k => Object.hasOwn(b, k) && same(a[k], b[k]))
}
function validTerms(v: unknown, ownerSha: string): v is OperatorTerms {
  if (!record(v) || !record(v.breakdown)) return false
  const breakdown = v.breakdown
  return exact(v, TERM_FIELDS) && v.runId === OPERATOR_RUN_ID && v.approvalId === OPERATOR_RUN_APPROVAL &&
    typeof v.jobId === 'string' && UUID.test(v.jobId) && typeof v.fingerprint === 'string' && HASH.test(v.fingerprint) &&
    v.image === OPERATOR_IMAGE && v.scope === ownerSha && integer(v.capCents, CENTS) && v.capCents > 0 &&
    exact(breakdown, COST_FIELDS) && COST_FIELDS.every(k => integer(breakdown[k], CENTS)) &&
    Number(breakdown.gpuCents) > 0 && COST_FIELDS.reduce((sum, k) => sum + Number(breakdown[k]), 0) === v.capCents
}
function terms(row: Reservation): OperatorTerms {
  return Object.fromEntries(TERM_FIELDS.map(k => [k, row[k as keyof Reservation]])) as OperatorTerms
}
function validRow(value: unknown, ownerSha: string, now: number): value is Reservation {
  if (!record(value) || !exact(value, ROW_FIELDS) || !validTerms(Object.fromEntries(TERM_FIELDS.map(k => [k, value[k]])), ownerSha) ||
    value.revision !== 1 || value.fundingMode !== 'operator-funded' || value.pointDebit !== 0 || value.pointHold !== 0 ||
    !integer(value.at) || value.at < START || value.at >= END || value.at > now || !record(value.accountPoints) ||
    !exact(value.accountPoints, ['balance', 'held', 'available', 'effectiveNewPointAllowance'])) return false
  const p = value.accountPoints
  return integer(p.balance) && integer(p.held) && integer(p.available) && p.available === p.balance - p.held &&
    integer(p.effectiveNewPointAllowance, POINTS) && p.effectiveNewPointAllowance <= p.available
}
function allocation(accountId: string): AdminAllocation {
  return { version: 1, accountId, approvalId: OPERATOR_RUN_APPROVAL, startsAt: START, expiresAt: END,
    maxProviderCents: CENTS, maxJobs: MAX_JOBS, models: ['astra', 'sol', 'luna'] }
}
async function readRun(storage: EntitlementStorage, accountId: string, ownerSha: string, now: number) {
  if (!storage.list) throw new Error('OPERATOR_RUN_SCAN_UNAVAILABLE')
  const [saved, rawPool, rows, pool] = await Promise.all([storage.get(OPERATOR_RUN_STATE), storage.get(POOL_KEY),
    storage.list({ prefix: OPERATOR_JOB_PREFIX, limit: MAX_JOBS + 1 }), adminBudget(storage, allocation(accountId))])
  if (!(rows instanceof Map) || rows.size > MAX_JOBS) throw new Error('OPERATOR_RUN_STATE_UNVERIFIED')
  if (saved === undefined) {
    if (rawPool !== undefined || rows.size) throw new Error('OPERATOR_RUN_STATE_UNVERIFIED')
    return { state: null, pool }
  }
  if (!record(saved) || !exact(saved, ['revision', 'runId', 'approvalId', 'createdAt', 'initialPointAllowance', 'reservations']) ||
    saved.revision !== 1 || saved.runId !== OPERATOR_RUN_ID || saved.approvalId !== OPERATOR_RUN_APPROVAL ||
    !integer(saved.createdAt) || saved.createdAt < START || saved.createdAt >= END || saved.createdAt > now ||
    !integer(saved.initialPointAllowance, POINTS) || !Array.isArray(saved.reservations) ||
    saved.reservations.length < 1 || saved.reservations.length > MAX_JOBS || rows.size !== saved.reservations.length || rawPool === undefined)
    throw new Error('OPERATOR_RUN_STATE_UNVERIFIED')
  const seen = new Set<string>(); let total = 0
  for (const row of saved.reservations) {
    if (!validRow(row, ownerSha, now) || row.at < saved.createdAt || seen.has(row.jobId) ||
      row.accountPoints.effectiveNewPointAllowance !== Math.min(saved.initialPointAllowance, row.accountPoints.available) || !same(rows.get(OPERATOR_JOB_PREFIX + row.jobId), row))
      throw new Error('OPERATOR_RUN_STATE_UNVERIFIED')
    seen.add(row.jobId); total += row.capCents
  }
  const first = saved.reservations[0] as Reservation
  if (saved.createdAt !== first.at || saved.initialPointAllowance !== Math.min(POINTS, first.accountPoints.available))
    throw new Error('OPERATOR_RUN_STATE_UNVERIFIED')
  if (total !== pool.committedCents || seen.size !== pool.jobs) throw new Error('OPERATOR_RUN_STATE_UNVERIFIED')
  return { state: saved as RunState, pool }
}

/** Caller holds the native account transaction. The test authority is usable only
 * here; the production route always supplies the fixed reviewed owner commitment. */
export async function evaluateOperatorRunBudget(storage: EntitlementStorage, accountId: string, input: unknown | undefined,
  now: number, funding: OperatorFundingReader, ownerSha: string): Promise<Result> {
  if (!ACCOUNT.test(accountId) || !HASH.test(ownerSha) || await sha(accountId) !== ownerSha || !integer(now))
    return { status: 403, body: { reserved: false, code: 'OPERATOR_OWNER_NOT_AUTHORIZED' } }
  if (input !== undefined && !validTerms(input, ownerSha)) return { status: 400, body: { reserved: false, code: 'OPERATOR_TERMS_INVALID' } }
  const { state, pool } = await readRun(storage, accountId, ownerSha, now)
  const [account, rawBalance, rawHeld, billingHold] = await Promise.all([funding(storage, accountId, now),
    storage.get('balance'), storage.get('customer-reserved-credits:v1'), storage.get('billingHold')])
  const p = account.customerPoints, reasons: string[] = []
  if (!integer(rawBalance) || rawHeld !== undefined && !integer(rawHeld) || p.status !== 'known' || !integer(p.available) ||
    p.balance !== rawBalance || p.held !== (rawHeld ?? 0) || p.available !== rawBalance - Number(rawHeld ?? 0)) reasons.push('ACCOUNT_BALANCE_UNVERIFIED')
  if (billingHold !== undefined && billingHold !== false) reasons.push('BILLING_REVIEW_REQUIRED')
  if (account.jobs.scanStatus !== 'complete' || account.jobs.partial) reasons.push('ACCOUNT_JOB_SCAN_INCOMPLETE')
  if (account.jobs.states.unknown > 0 || account.jobs.routes.unknown > 0) reasons.push('ACCOUNT_JOB_RECORD_UNVERIFIED')
  // Historical unknown provider amounts stay visible in the unchanged snapshot.
  // They are not costs of this newly approved operator run or refundable funds.
  if (now < START || now >= END) reasons.push('OPERATOR_AUTHORITY_INACTIVE')
  const effective = integer(p.available) ? Math.min(POINTS, state?.initialPointAllowance ?? POINTS, p.available) : null
  const summary = { runId: OPERATOR_RUN_ID, approvalId: OPERATOR_RUN_APPROVAL, operatorFunded: true, pointDebit: 0, pointHold: 0,
    pointsCap: POINTS, effectiveNewPointAllowance: effective, maxProviderCents: CENTS, committedCents: pool.committedCents,
    remainingCents: CENTS - pool.committedCents, actualProviderCents: null, liabilityBasis: 'reserved-ceiling', noRecycling: true,
    generationStarted: false, account, reservations: state?.reservations ?? [], blockReasons: reasons }
  if (input === undefined) return { status: 200, body: { ...summary, readOnly: true, canReserve: reasons.length === 0 && pool.jobs < MAX_JOBS && pool.committedCents < CENTS } }
  const request = input as OperatorTerms, existing = state?.reservations.find(row => row.jobId === request.jobId)
  if (existing) return same(terms(existing), request)
    ? { status: 200, body: { ...summary, reserved: true, repeated: true, readOnly: true, reservation: existing } }
    : { status: 409, body: { ...summary, reserved: false, code: 'OPERATOR_REQUEST_TERMS_CHANGED' } }
  if (reasons.length) return { status: 409, body: { ...summary, reserved: false, code: reasons[0] } }
  for (const prefix of ['job:', 'paid-points-job:v2:', 'admin-job:v1:']) {
    if (await storage.get(prefix + request.jobId) !== undefined) return { status: 409, body: { ...summary, reserved: false, code: 'OPERATOR_JOB_ID_OCCUPIED' } }
  }
  if (!await reserveAdminBudget(storage, allocation(accountId), request.capCents))
    return { status: 429, body: { ...summary, reserved: false, code: 'OPERATOR_RUN_BUDGET_EXHAUSTED' } }
  const reservation: Reservation = { ...request, revision: 1, fundingMode: 'operator-funded', pointDebit: 0, pointHold: 0, at: now,
    accountPoints: { balance: p.balance!, held: p.held!, available: p.available!, effectiveNewPointAllowance: effective! } }
  await storage.put(OPERATOR_JOB_PREFIX + request.jobId, reservation)
  await storage.put(OPERATOR_RUN_STATE, { revision: 1, runId: OPERATOR_RUN_ID, approvalId: OPERATOR_RUN_APPROVAL,
    createdAt: state?.createdAt ?? now, initialPointAllowance: state?.initialPointAllowance ?? effective!,
    reservations: [...(state?.reservations ?? []), reservation] } satisfies RunState)
  return { status: 200, body: { ...summary, reserved: true, repeated: false, readOnly: false, reservation,
    committedCents: pool.committedCents + request.capCents, remainingCents: CENTS - pool.committedCents - request.capCents,
    reservations: [...(state?.reservations ?? []), reservation] } }
}

/** Internal DO binding only; no public HTTP route, provider call or credit grant. */
export async function operatorRunBudgetRoute(request: Request, storage: EntitlementStorage, env: EntitlementEnv,
  namespaceMatches: boolean, funding: OperatorFundingReader, clock: () => number): Promise<Response> {
  const reply = (body: unknown, status: number) => Response.json(body, { status, headers: { 'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff' } })
  if (!namespaceMatches || env.ACCOUNT_LEDGER_MODE !== 'live') return reply({ reserved: false, code: 'OPERATOR_ACCOUNT_NAMESPACE_INVALID' }, 403)
  if (!['GET', 'POST'].includes(request.method) || new URL(request.url).search) return reply({ reserved: false, code: 'OPERATOR_METHOD_INVALID' }, 405)
  let input: unknown
  if (request.method === 'POST') {
    if (!/^application\/json(?:\s*;\s*charset=utf-8)?$/i.test(request.headers.get('Content-Type') ?? '')) return reply({ reserved: false, code: 'OPERATOR_TERMS_INVALID' }, 400)
    const reader = request.body?.getReader(); if (!reader) return reply({ reserved: false, code: 'OPERATOR_TERMS_INVALID' }, 400)
    try {
      const chunks: Uint8Array[] = []; let bytes = 0
      for (;;) { const next = await reader.read(); if (next.done) break; bytes += next.value.byteLength; if (bytes > 4096) { await reader.cancel(); return reply({ reserved: false, code: 'OPERATOR_TERMS_INVALID' }, 400) }; chunks.push(next.value) }
      const raw = new Uint8Array(bytes); let offset = 0; for (const chunk of chunks) { raw.set(chunk, offset); offset += chunk.byteLength }
      input = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(raw))
    } catch { return reply({ reserved: false, code: 'OPERATOR_TERMS_INVALID' }, 400) }
  }
  try {
    const result = await storage.transaction(tx => evaluateOperatorRunBudget(tx,
      request.headers.get('X-WORLDIFACT-Verified-Account') ?? '', input, clock(), funding, OWNER_SHA))
    return reply(result.body, result.status)
  } catch { return reply({ reserved: false, code: 'OPERATOR_ACCOUNT_OR_RUN_UNAVAILABLE', noRecycling: true }, 503) }
}
