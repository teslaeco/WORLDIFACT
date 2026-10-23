/** Server-only asynchronous Runpod transport. Call only AFTER account/funding,
 * input-contract and storage admission. This module never creates an entitlement,
 * releases a reservation, retries a paid POST, or treats provider completion as
 * verified geometry. The durable store must be the existing account coordinator.
 */
import type { EntitlementStorage } from './entitlements.ts'

const ORIGIN = 'https://api.runpod.ai/v2'
const KEY = 'runpod-dispatch:v1:'
const SHA = /^[a-f0-9]{64}$/
const UUID = /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/
const ID = /^[A-Za-z0-9_-]{5,150}$/
const STATES = ['IN_QUEUE', 'IN_PROGRESS', 'COMPLETED', 'FAILED', 'CANCELLED', 'TIMED_OUT'] as const
type ProviderState = typeof STATES[number]
type JsonRecord = Record<string, unknown>
export type GpuDispatchRecord = {
  revision: 'runpod-dispatch-v1'; ownerScope: string; jobId: string;
  endpointId: string; fingerprint: string; providerId: string | null;
  state: 'DISPATCHING' | 'ACK_UNKNOWN' | ProviderState;
  admittedAt: number; updatedAt: number;
  outputVerified: false; automaticRetryAllowed: false;
}
export type GpuAdmission = {
  ownerScope: string; jobId: string; expiresAt: number;
  maximumMicroUsd: number; remainingMicroUsd: number;
  rateMicroUsdPerSecond: number; executionSeconds: number;
  coldStartSeconds: number; idleSeconds: number;
}
export class RunpodQueueError extends Error {
  constructor(code: string) { super(code); this.name = 'RunpodQueueError' }
}
function need(condition: unknown, code: string): asserts condition {
  if (!condition) throw new RunpodQueueError(code)
}
const object = (v: unknown): v is JsonRecord => !!v && typeof v === 'object' && !Array.isArray(v)
const positive = (v: number) => Number.isSafeInteger(v) && v > 0
const nonnegative = (v: number) => Number.isSafeInteger(v) && v >= 0

function canonical(value: unknown): string {
  if (Array.isArray(value)) return '[' + value.map(canonical).join(',') + ']'
  if (object(value)) return '{' + Object.keys(value).sort().map(key => JSON.stringify(key) + ':' + canonical(value[key])).join(',') + '}'
  need(value === null || typeof value === 'boolean' || typeof value === 'string' || typeof value === 'number' && Number.isFinite(value), 'INVALID_GPU_JSON')
  return JSON.stringify(value)
}
async function fingerprint(value: unknown): Promise<string> {
  return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(canonical(value)))), v => v.toString(16).padStart(2, '0')).join('')
}

export function validateGpuAdmission(a: GpuAdmission, input: JsonRecord, now: number): void {
  need(SHA.test(a.ownerScope) && UUID.test(a.jobId), 'INVALID_GPU_OWNER_JOB')
  need(Number.isSafeInteger(a.expiresAt) && a.expiresAt > now && a.expiresAt <= now + 3_600_000, 'GPU_ADMISSION_EXPIRED')
  need(positive(a.maximumMicroUsd) && a.maximumMicroUsd <= 6_000_000 && positive(a.remainingMicroUsd) &&
    positive(a.rateMicroUsdPerSecond) && positive(a.executionSeconds) && a.executionSeconds <= 1800 &&
    nonnegative(a.coldStartSeconds) && a.coldStartSeconds <= 600 && nonnegative(a.idleSeconds) && a.idleSeconds <= 5, 'INVALID_GPU_BUDGET')
  const modeled = (a.executionSeconds + a.coldStartSeconds + a.idleSeconds) * a.rateMicroUsdPerSecond
  need(Number.isSafeInteger(modeled) && modeled <= Math.min(a.maximumMicroUsd, a.remainingMicroUsd), 'GPU_BUDGET_EXCEEDED')
  need(input.jobId === a.jobId && input.scope === a.ownerScope, 'GPU_INPUT_OWNER_MISMATCH')
  need(['astra-runpod-blender-v1', 'astra-runpod-blender-v3', 'worldifact-general-3d-pbr-v1'].includes(String(input.revision)), 'GPU_IMAGE_CONTRACT_REQUIRED')
  const prefix = `jobs/${a.ownerScope}/${a.jobId}/`
  for (const kind of ['reference', 'mask']) {
    const file = input[kind]
    need(object(file) && file.key === prefix + kind + '.png' && typeof file.sha256 === 'string' && SHA.test(file.sha256), 'GPU_PRIVATE_SOURCE_REQUIRED')
  }
  need(object(input.budget) && input.budget.executionSeconds === a.executionSeconds &&
    input.budget.expiresAt === a.expiresAt && input.budget.maxGpuMicroUsd === a.maximumMicroUsd &&
    input.budget.rateMicroUsdPerSecond === a.rateMicroUsdPerSecond &&
    input.budget.coldStartAllowanceSeconds === a.coldStartSeconds && input.budget.idleSeconds === a.idleSeconds, 'GPU_WORKER_BUDGET_MISMATCH')
  need(new TextEncoder().encode(canonical(input)).byteLength <= 65536, 'GPU_INPUT_TOO_LARGE')
}

async function limitedJson(response: Response): Promise<JsonRecord> {
  if (!response.ok || response.redirected || !response.headers.get('content-type')?.includes('application/json')) {
    await response.body?.cancel().catch(() => {})
    throw new RunpodQueueError('RUNPOD_RESPONSE_UNVERIFIED')
  }
  const reader = response.body?.getReader()
  need(reader, 'RUNPOD_RESPONSE_UNVERIFIED')
  const chunks: Uint8Array[] = []; let size = 0
  try {
    for (;;) {
      const next = await reader.read(); if (next.done) break
      size += next.value.length; need(size <= 1_048_576, 'RUNPOD_RESPONSE_TOO_LARGE'); chunks.push(next.value)
    }
    const bytes = new Uint8Array(size); let offset = 0
    for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.length }
    const result: unknown = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes))
    need(object(result), 'RUNPOD_RESPONSE_UNVERIFIED'); return result
  } finally { await reader.cancel().catch(() => {}) }
}

export class RunpodQueue {
  private readonly endpoint: string
  private readonly apiKey: string
  private readonly store: EntitlementStorage
  private readonly fetcher: typeof fetch
  private readonly now: () => number
  constructor(options: { endpointId: string; apiKey: string; store: EntitlementStorage; fetcher?: typeof fetch; now?: () => number }) {
    need(ID.test(options.endpointId) && options.endpointId.length <= 64, 'INVALID_RUNPOD_ENDPOINT')
    need(typeof options.apiKey === 'string' && options.apiKey.length >= 12 && !/[\r\n]/.test(options.apiKey), 'RUNPOD_KEY_MISSING')
    this.endpoint = options.endpointId; this.apiKey = options.apiKey; this.store = options.store
    this.fetcher = options.fetcher ?? fetch; this.now = options.now ?? Date.now
  }
  private async request(path: string, body?: JsonRecord): Promise<JsonRecord> {
    try {
      return await limitedJson(await this.fetcher(`${ORIGIN}/${this.endpoint}${path}`, {
        method: body ? 'POST' : 'GET', redirect: 'manual', signal: AbortSignal.timeout(20_000),
        headers: { Authorization: `Bearer ${this.apiKey}`, Accept: 'application/json', ...(body ? { 'Content-Type': 'application/json' } : {}) },
        ...(body ? { body: JSON.stringify(body) } : {}),
      }))
    } catch { throw new RunpodQueueError('RUNPOD_RESPONSE_UNVERIFIED') }
  }
  /** Zero workers is compatible with scale-to-zero; it is not a failed job. */
  async health(): Promise<{ running: number | null; idle: number | null; initializing: number | null; throttled: number | null; inQueue: number | null; inProgress: number | null }> {
    const data = await this.request('/health')
    need(object(data.workers) && object(data.jobs), 'RUNPOD_HEALTH_UNVERIFIED')
    const count = (v: unknown) => typeof v === 'number' && Number.isSafeInteger(v) && v >= 0 && v <= 1_000_000 ? v : null
    return { running: count(data.workers.running), idle: count(data.workers.idle), initializing: count(data.workers.initializing),
      throttled: count(data.workers.throttled), inQueue: count(data.jobs.inQueue), inProgress: count(data.jobs.inProgress) }
  }
  async submit(admission: GpuAdmission, input: JsonRecord): Promise<GpuDispatchRecord> {
    // Freeze caller-owned data before any await; a changed prompt/reference
    // must never ride under a previously admitted fingerprint or budget.
    admission = structuredClone(admission); input = structuredClone(input)
    const now = this.now(); validateGpuAdmission(admission, input, now)
    const fp = await fingerprint({ endpoint: this.endpoint, input })
    const key = KEY + admission.ownerScope + ':' + admission.jobId
    const claim = await this.store.transaction(async tx => {
      const previous = await tx.get<GpuDispatchRecord>(key)
      if (previous) {
        need(previous.fingerprint === fp && previous.endpointId === this.endpoint, 'GPU_JOB_INPUT_CHANGED')
        return { created: false, record: previous }
      }
      const record: GpuDispatchRecord = { revision: 'runpod-dispatch-v1', ownerScope: admission.ownerScope,
        jobId: admission.jobId, endpointId: this.endpoint, fingerprint: fp, providerId: null,
        state: 'DISPATCHING', admittedAt: now, updatedAt: now, outputVerified: false, automaticRetryAllowed: false }
      await tx.put(key, record); return { created: true, record }
    })
    if (!claim.created) return claim.record
    let id: string | null = null; let state: GpuDispatchRecord['state'] = 'ACK_UNKNOWN'
    try {
      const response = await this.request('/run', { input, policy: {
        executionTimeout: admission.executionSeconds * 1000,
        ttl: Math.min(3_600_000, admission.expiresAt - now),
      } })
      need(typeof response.id === 'string' && ID.test(response.id) && STATES.includes(response.status as ProviderState), 'GPU_ACK_UNVERIFIED')
      id = response.id; state = response.status as ProviderState
    } catch { /* Any uncertain POST stays claimed. A new POST could double bill. */ }
    const result = { ...claim.record, providerId: id, state, updatedAt: this.now() }
    await this.store.put(key, result)
    return result
  }
  async poll(ownerScope: string, jobId: string): Promise<GpuDispatchRecord> {
    need(SHA.test(ownerScope) && UUID.test(jobId), 'INVALID_GPU_OWNER_JOB')
    const key = KEY + ownerScope + ':' + jobId
    const prior = await this.store.get<GpuDispatchRecord>(key)
    need(prior && prior.ownerScope === ownerScope && prior.endpointId === this.endpoint, 'GPU_JOB_NOT_FOUND')
    if (!prior.providerId || ['COMPLETED', 'FAILED', 'CANCELLED', 'TIMED_OUT'].includes(prior.state)) return prior
    const data = await this.request('/status/' + prior.providerId)
    need(data.id === prior.providerId && STATES.includes(data.status as ProviderState), 'GPU_STATUS_IDENTITY_MISMATCH')
    // Avoid regressing a terminal outcome during concurrent browser polling.
    return this.store.transaction(async tx => {
      const current = await tx.get<GpuDispatchRecord>(key)
      need(current && current.providerId === prior.providerId, 'GPU_JOB_NOT_FOUND')
      if (['COMPLETED', 'FAILED', 'CANCELLED', 'TIMED_OUT'].includes(current.state)) return current
      const result = { ...current, state: data.status as ProviderState, updatedAt: this.now() }
      await tx.put(key, result); return result
    })
  }
}
