import test from 'node:test'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { AccountEntitlements, generationFundingSnapshot, type EntitlementEnv, type EntitlementStorage } from '../server/entitlements.ts'
import { evaluateOperatorRunBudget, OPERATOR_RUN_ID, OPERATOR_RUN_APPROVAL, OPERATOR_RUN_PATH, OPERATOR_RUN_STATE,
  OPERATOR_JOB_PREFIX, OPERATOR_IMAGE, type OperatorTerms } from '../server/operatorRunBudget.ts'

const USER = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', OTHER = 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb'
const OWNER = createHash('sha256').update(USER).digest('hex')
const NOW = Date.parse('2026-10-21T06:00:00.000Z')
const POOL = 'admin-allocation:v1:' + OPERATOR_RUN_APPROVAL
function terms(jobId = crypto.randomUUID()): OperatorTerms {
  return { runId: OPERATOR_RUN_ID, approvalId: OPERATOR_RUN_APPROVAL, jobId, fingerprint: 'a'.repeat(64),
    image: OPERATOR_IMAGE, scope: OWNER, capCents: 650,
    breakdown: { planningCents: 0, imageCents: 0, gpuCents: 600, storageCents: 49, transferCents: 1 } }
}
function fixture() {
  let data = new Map<string, unknown>([['balance', 1200], ['customer-reserved-credits:v1', 50],
    ['provider-budget-cents:v1', 85], ['billingHold', false], ['grant:in_Preserved', { credits: 1200, revoked: 0 }]])
  let queue: Promise<unknown> = Promise.resolve(), failKey = '', now = NOW
  const view = (values: Map<string, unknown>): EntitlementStorage => ({
    async get<T>(key: string) { return structuredClone(values.get(key)) as T | undefined },
    async put(key, value) { if (key === failKey) throw new Error('Injected transaction storage failure'); values.set(key, structuredClone(value)) },
    async list<T>({ prefix, startAfter, limit }: { prefix: string; startAfter?: string; limit: number }) {
      return new Map([...values.entries()].filter(([key]) => key.startsWith(prefix) && (!startAfter || key > startAfter))
        .sort(([a], [b]) => a.localeCompare(b)).slice(0, limit)) as Map<string, T>
    },
    transaction<T>(callback: (storage: EntitlementStorage) => Promise<T>) {
      const pending = queue.then(async () => { const next = structuredClone(data); const result = await callback(view(next)); data = next; return result })
      queue = pending.catch(() => undefined); return pending
    },
  })
  const storage: EntitlementStorage = { get: key => view(data).get(key), put: (key, value) => view(data).put(key, value),
    list: options => view(data).list!(options), transaction: callback => view(data).transaction(callback) }
  return { storage, data: () => data, fail: (key: string) => { failKey = key }, advance: (time: number) => { now = time },
    call: (input?: unknown, user = USER, owner = OWNER) => storage.transaction(tx => evaluateOperatorRunBudget(tx, user, input, now,
      (current, account, time) => generationFundingSnapshot(current, account, time), owner)) }
}

test('operator status is a grant-neutral read and reservation never debits customer points or historical funds', async () => {
  const f = fixture(), before = structuredClone(f.data()), request = terms()
  const status = await f.call(); assert.equal(status.status, 200); assert.equal(status.body.canReserve, true)
  assert.deepEqual(f.data(), before)
  const result = await f.call(request); assert.equal(result.body.reserved, true); assert.equal(result.body.repeated, false)
  assert.equal(result.body.pointDebit, 0); assert.equal(result.body.pointHold, 0)
  assert.equal(result.body.effectiveNewPointAllowance, 1150); assert.equal(result.body.committedCents, 650)
  for (const [key, value] of before) assert.deepEqual(f.data().get(key), value, key)
  assert.equal(f.data().has('job:' + request.jobId), false)
  assert.equal((f.data().get(POOL) as { committedCents: number }).committedCents, 650)
  assert.equal((f.data().get(OPERATOR_JOB_PREFIX + request.jobId) as { fundingMode: string }).fundingMode, 'operator-funded')
})

test('concurrent duplicate reservations and lost acknowledgements preserve one original liability', async () => {
  const f = fixture(), request = terms()
  const results = await Promise.all(Array.from({ length: 12 }, () => f.call(request)))
  assert.equal(results.filter(result => result.body.repeated === false).length, 1)
  const before = structuredClone(f.data())
  // The caller loses the reply after commit. Read-only recovery sees the same ID.
  const status = await f.call(); assert.equal((status.body.reservations as { jobId: string }[])[0].jobId, request.jobId)
  const repeat = await f.call(request)
  assert.equal(repeat.body.readOnly, true); assert.equal(repeat.body.committedCents, 650)
  assert.deepEqual(f.data(), before)
})

test('a concurrent set of distinct jobs cannot exceed the single shared USD20 cap', async () => {
  const f = fixture()
  const results = await Promise.all(Array.from({ length: 12 }, () => f.call(terms())))
  assert.equal(results.filter(result => result.body.reserved === true).length, 3)
  assert.equal(results.filter(result => result.status === 429).length, 9)
  const status = await f.call(); assert.equal(status.body.committedCents, 1950); assert.equal(status.body.remainingCents, 50)
  assert.equal(f.data().get('balance'), 1200); assert.equal(f.data().get('customer-reserved-credits:v1'), 50)
})

test('changed paid terms and collisions with historical jobs cannot consume a second reservation', async () => {
  const f = fixture(), request = terms(); await f.call(request)
  const before = structuredClone(f.data())
  for (const changed of [{ ...request, fingerprint: 'b'.repeat(64) },
    { ...request, capCents: 700, breakdown: { ...request.breakdown, gpuCents: 650 } }]) {
    const result = await f.call(changed); assert.equal(result.status, 409); assert.equal(result.body.code, 'OPERATOR_REQUEST_TERMS_CHANGED')
  }
  assert.deepEqual(f.data(), before)
  const occupied = terms(); f.data().set('job:' + occupied.jobId, { profile: 'fast', channel: 'blueprint', state: 'failed', kind: 'credits', cost: 50, at: NOW - 1 })
  assert.equal((await f.call(occupied)).body.code, 'OPERATOR_JOB_ID_OCCUPIED')
  assert.equal((await f.call()).body.committedCents, 650)
})

test('failed storage rolls the shared budget and immutable operator job back together', async () => {
  for (const key of [POOL, OPERATOR_RUN_STATE, 'job']) {
    const f = fixture(), request = terms(), before = structuredClone(f.data())
    f.fail(key === 'job' ? OPERATOR_JOB_PREFIX + request.jobId : key)
    await assert.rejects(() => f.call(request), /Injected transaction/)
    assert.deepEqual(f.data(), before)
    f.fail(''); assert.equal((await f.call(request)).body.reserved, true)
  }
})

test('missing occupied job, index or allocation never becomes reusable capacity', async () => {
  for (const missing of ['job', OPERATOR_RUN_STATE, POOL]) {
    const f = fixture(), request = terms(); await f.call(request)
    f.data().delete(missing === 'job' ? OPERATOR_JOB_PREFIX + request.jobId : missing)
    const damaged = structuredClone(f.data())
    await assert.rejects(() => f.call(), /OPERATOR_RUN_STATE_UNVERIFIED/)
    await assert.rejects(() => f.call(terms()), /OPERATOR_RUN_STATE_UNVERIFIED/)
    assert.deepEqual(f.data(), damaged)
  }
})

test('fresh account availability lowers the point allowance without releasing or increasing the run commitment', async () => {
  const f = fixture(); await f.call(terms())
  f.data().set('balance', 300); f.data().set('customer-reserved-credits:v1', 200)
  const next = await f.call(terms()); assert.equal(next.body.effectiveNewPointAllowance, 100); assert.equal(next.body.pointDebit, 0)
  f.data().set('balance', 10000); f.data().set('customer-reserved-credits:v1', 0)
  const status = await f.call(); assert.equal(status.body.effectiveNewPointAllowance, 1150)
  assert.equal(status.body.committedCents, 1300)
})

test('expired authority preserves recovery and liabilities while refusing a new admission', async () => {
  const f = fixture(), request = terms(); await f.call(request)
  f.advance(Date.parse('2026-11-20T00:00:00.000Z'))
  const before = structuredClone(f.data()), status = await f.call()
  assert.equal(status.body.canReserve, false); assert.deepEqual(status.body.blockReasons, ['OPERATOR_AUTHORITY_INACTIVE'])
  assert.equal((await f.call(request)).body.readOnly, true)
  assert.equal((await f.call(terms())).body.reserved, false); assert.deepEqual(f.data(), before)
})

test('historical unknown provider costs stay unknown without being charged to the new operator run', async () => {
  const f = fixture()
  f.data().set('job:' + crypto.randomUUID(), { profile: 'fast', channel: 'blueprint', state: 'failed', kind: 'credits', cost: 50, at: NOW - 1 })
  const response = await f.call(terms()), account = response.body.account as { jobs: { fundingEvidence: { unknownAmountRecords: number } } }
  assert.equal(account.jobs.fundingEvidence.unknownAmountRecords, 1)
  assert.equal(response.body.reserved, true); assert.equal(response.body.committedCents, 650)
})

test('unknown balance, billing review, partial scans and malformed historical rows produce clear NO-GO without writes', async () => {
  for (const fault of ['missing-balance', 'invalid-held', 'billing', 'partial', 'unknown-job']) {
    const f = fixture()
    if (fault === 'missing-balance') f.data().delete('balance')
    if (fault === 'invalid-held') f.data().set('customer-reserved-credits:v1', '50')
    if (fault === 'billing') f.data().set('billingHold', true)
    if (fault === 'unknown-job') f.data().set('job:' + crypto.randomUUID(), {})
    if (fault === 'partial') for (let i = 0; i < 256; i++) f.data().set('job:' + crypto.randomUUID(), { profile: 'fast', channel: 'blueprint', state: 'failed', kind: 'credits', cost: 50, at: NOW - 1 })
    const before = structuredClone(f.data()), status = await f.call(), denied = await f.call(terms())
    assert.equal(status.body.canReserve, false, fault); assert.equal(denied.body.reserved, false, fault)
    assert.ok((denied.body.blockReasons as string[]).length); assert.deepEqual(f.data(), before)
  }
})

test('exact terms reject wrong run, owner, image, unbounded or incomplete cost breakdowns', async () => {
  const f = fixture(), request = terms(), before = structuredClone(f.data())
  for (const input of [{ ...request, runId: 'new-run' }, { ...request, scope: 'b'.repeat(64) },
    { ...request, image: 'ghcr.io/teslaeco/worldifact-runpod3d:latest' }, { ...request, capCents: 2001 },
    { ...request, breakdown: { gpuCents: 650 } }, { ...request, breakdown: { ...request.breakdown, transferCents: -1 } },
    { ...request, pointDebit: 1200 }]) assert.equal((await f.call(input)).status, 400)
  assert.equal((await f.call(request, OTHER)).status, 403)
  assert.deepEqual(f.data(), before)
})

test('production DO hook binds both live namespace and hardcoded owner; fixture authority cannot enter through HTTP', async () => {
  const f = fixture(), env: EntitlementEnv = { ACCOUNT_LEDGER_MODE: 'live', ACCOUNT_ENTITLEMENTS: { idFromName: name => name, get: () => { throw new Error('No network') } } }
  const request = () => new Request('https://entitlements.internal' + OPERATOR_RUN_PATH, { headers: { 'X-WORLDIFACT-Verified-Account': USER } })
  const wrong = new AccountEntitlements({ storage: f.storage, id: { toString: () => 'account:v1:' + OTHER } }, env, () => NOW)
  assert.equal((await wrong.fetch(request())).status, 403)
  const correct = new AccountEntitlements({ storage: f.storage, id: { toString: () => 'account:v1:' + USER } }, env, () => NOW)
  assert.equal((await correct.fetch(request())).status, 403, 'Synthetic owner never matches production commitment')
  env.ACCOUNT_LEDGER_MODE = 'sandbox'
  assert.equal((await correct.fetch(request())).status, 403)
  assert.equal(f.data().has(OPERATOR_RUN_STATE), false)
})
