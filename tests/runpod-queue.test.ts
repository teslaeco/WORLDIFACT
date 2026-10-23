import test from 'node:test'
import assert from 'node:assert/strict'
import { RunpodQueue, validateGpuAdmission, type GpuAdmission } from '../server/runpodQueue.ts'
import type { EntitlementStorage } from '../server/entitlements.ts'

const NOW = 1792750000000
const OWNER = 'a'.repeat(64)
const JOB = '33333333-3333-4333-8333-333333333333'
const ENDPOINT = 's461jvmhr256g3'
const SECRET = 'INERT_TEST_API_KEY_NOT_A_CREDENTIAL'
class Memory implements EntitlementStorage {
  data = new Map<string, unknown>()
  pending: Promise<void> = Promise.resolve()
  async get<T>(key: string): Promise<T | undefined> { return structuredClone(this.data.get(key)) as T | undefined }
  async put(key: string, value: unknown): Promise<void> { this.data.set(key, structuredClone(value)) }
  async transaction<T>(fn: (tx: EntitlementStorage) => Promise<T>): Promise<T> {
    const earlier = this.pending; let release!: () => void
    this.pending = new Promise<void>(r => { release = r }); await earlier
    try { return await fn(this) } finally { release() }
  }
}
function fixture() {
  const admission: GpuAdmission = { ownerScope: OWNER, jobId: JOB, expiresAt: NOW + 3_600_000,
    maximumMicroUsd: 6_000_000, remainingMicroUsd: 6_000_000, rateMicroUsdPerSecond: 1500,
    executionSeconds: 1800, coldStartSeconds: 600, idleSeconds: 5 }
  const input = { revision: 'worldifact-general-3d-pbr-v1', jobId: JOB, scope: OWNER,
    reference: { key: `jobs/${OWNER}/${JOB}/reference.png`, sha256: 'b'.repeat(64) },
    mask: { key: `jobs/${OWNER}/${JOB}/mask.png`, sha256: 'c'.repeat(64) },
    budget: { maxGpuMicroUsd: admission.maximumMicroUsd, rateMicroUsdPerSecond: admission.rateMicroUsdPerSecond,
      executionSeconds: admission.executionSeconds, coldStartAllowanceSeconds: admission.coldStartSeconds,
      idleSeconds: admission.idleSeconds, expiresAt: admission.expiresAt } }
  return { admission, input }
}
function client(fetcher: typeof fetch, store = new Memory()) {
  return new RunpodQueue({ endpointId: ENDPOINT, apiKey: SECRET, store, fetcher, now: () => NOW })
}
const ack = () => Response.json({ id: 'provider_job_12345', status: 'IN_QUEUE' })

test('one asynchronous /run POST for ten concurrent requests and repeat submissions', async () => {
  let posts = 0; const store = new Memory(); const { admission, input } = fixture()
  const queue = client(async (url, options) => {
    posts++
    assert.equal(url, `https://api.runpod.ai/v2/${ENDPOINT}/run`)
    assert.equal(options?.method, 'POST'); assert.equal(options?.redirect, 'manual')
    assert.ok(options)
    assert.equal((options.headers as Record<string, string>).Authorization, `Bearer ${SECRET}`)
    const body = JSON.parse(String(options?.body))
    assert.deepEqual(body.input, input); assert.equal(body.policy.executionTimeout, 1_800_000)
    return ack()
  }, store)
  await Promise.all(Array.from({ length: 10 }, () => queue.submit(admission, input)))
  const saved = await queue.submit(admission, input)
  assert.equal(posts, 1); assert.equal(saved.providerId, 'provider_job_12345')
  assert.equal(saved.outputVerified, false)
  assert.ok(!JSON.stringify([...store.data]).includes(SECRET))
})

test('lost acknowledgement remains durable and is never POSTed again after restart', async () => {
  const { admission, input } = fixture(); const store = new Memory(); let posts = 0
  const queue = client(async () => { posts++; throw new Error('private provider error'); }, store)
  const record = await queue.submit(admission, input)
  assert.equal(record.state, 'ACK_UNKNOWN'); assert.equal(record.providerId, null)
  const restarted = client(async () => { throw new Error('must not be called') }, store)
  assert.equal((await restarted.submit(admission, input)).state, 'ACK_UNKNOWN')
  assert.equal((await restarted.poll(OWNER, JOB)).state, 'ACK_UNKNOWN')
  assert.equal(posts, 1)
})

test('caller mutation during admission cannot change paid input or timeout', async () => {
  const { admission, input } = fixture(); const original = structuredClone(input)
  const queue = client(async (_, options) => {
    const body = JSON.parse(String(options?.body))
    assert.deepEqual(body.input, original)
    assert.equal(body.policy.executionTimeout, 1_800_000)
    return ack()
  })
  const pending = queue.submit(admission, input)
  input.reference.sha256 = 'd'.repeat(64); admission.executionSeconds = 9000
  await pending
})

test('provider 500, redirect and malformed responses do not trigger paid retries', async () => {
  for (const response of [new Response('private error', { status: 500 }), new Response(null, { status: 302, headers: { location: 'https://untrusted.example' } }), Response.json({ status: 'IN_QUEUE' })]) {
    let calls = 0; const queue = client(async () => { calls++; return response })
    const { admission, input } = fixture()
    assert.equal((await queue.submit(admission, input)).state, 'ACK_UNKNOWN')
    await queue.submit(admission, input); assert.equal(calls, 1)
  }
})

test('reject prompt-only console example, wrong owner sources, expired budget and overspend before network', async () => {
  let calls = 0; const queue = client(async () => { calls++; return ack() })
  const { admission, input } = fixture()
  await assert.rejects(queue.submit(admission, { prompt: 'Your prompt' }), /GPU_INPUT_OWNER_MISMATCH/)
  await assert.rejects(queue.submit(admission, { ...input, reference: { ...input.reference, key: 'jobs/another-account/reference.png' } }), /GPU_PRIVATE_SOURCE_REQUIRED/)
  await assert.rejects(queue.submit({ ...admission, expiresAt: NOW }, input), /GPU_ADMISSION_EXPIRED/)
  await assert.rejects(queue.submit({ ...admission, remainingMicroUsd: 1 }, input), /GPU_BUDGET_EXCEEDED/)
  await assert.rejects(queue.submit(admission, { ...input, budget: { ...input.budget, executionSeconds: 3600 } }), /GPU_WORKER_BUDGET_MISMATCH/)
  assert.equal(calls, 0)
})

test('reject changing input under an already submitted identity', async () => {
  let calls = 0; const queue = client(async () => { calls++; return ack() }); const { admission, input } = fixture()
  await queue.submit(admission, input)
  await assert.rejects(queue.submit(admission, { ...input, reference: { ...input.reference, sha256: 'd'.repeat(64) } }), /GPU_JOB_INPUT_CHANGED/)
  assert.equal(calls, 1)
})

test('read-only polling binds provider identity and completion still requires artifact verification', async () => {
  const calls: string[] = []; const { admission, input } = fixture()
  const queue = client(async (url, options) => {
    calls.push(String(options?.method))
    if (options?.method === 'POST') return ack()
    assert.equal(url, `https://api.runpod.ai/v2/${ENDPOINT}/status/provider_job_12345`)
    return Response.json({ id: 'provider_job_12345', status: 'COMPLETED', output: { url: 'https://private.invalid/signed' } })
  })
  await queue.submit(admission, input)
  const completed = await queue.poll(OWNER, JOB)
  assert.equal(completed.state, 'COMPLETED'); assert.equal(completed.outputVerified, false)
  assert.ok(!JSON.stringify(completed).includes('signed'))
  await queue.poll(OWNER, JOB); assert.deepEqual(calls, ['POST', 'GET'])
  await assert.rejects(queue.poll('e'.repeat(64), JOB), /GPU_JOB_NOT_FOUND/)
})

test('status from a different provider job cannot change the stored result', async () => {
  const { admission, input } = fixture()
  const queue = client(async (_, options) => options?.method === 'POST' ? ack() : Response.json({ id: 'other_job_12345', status: 'COMPLETED' }))
  await queue.submit(admission, input)
  await assert.rejects(queue.poll(OWNER, JOB), /GPU_STATUS_IDENTITY_MISMATCH/)
})

test('zero workers with scale-to-zero and throttling are separate measured values', async () => {
  const queue = client(async (_, options) => {
    assert.equal(options?.method, 'GET')
    return Response.json({ workers: { running: 0, idle: 0, initializing: 0, throttled: 1 }, jobs: { inQueue: 0, inProgress: 0 } })
  })
  assert.deepEqual(await queue.health(), { running: 0, idle: 0, initializing: 0, throttled: 1, inQueue: 0, inProgress: 0 })
})

test('API origins cannot be supplied through endpoint configuration', () => {
  assert.throws(() => new RunpodQueue({ endpointId: 'https://example.org', apiKey: SECRET, store: new Memory() }), /INVALID_RUNPOD_ENDPOINT/)
})

test('nonfinite budget and unsupported worker contracts are rejected', () => {
  const { admission, input } = fixture()
  assert.throws(() => validateGpuAdmission({ ...admission, rateMicroUsdPerSecond: NaN }, input, NOW), /INVALID_GPU_BUDGET/)
  assert.throws(() => validateGpuAdmission(admission, { ...input, revision: 'arbitrary-prompt-worker' }, NOW), /GPU_IMAGE_CONTRACT_REQUIRED/)
})
