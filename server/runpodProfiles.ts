/** Server-side routing after engine qualification and account admission.
 * Profiles describe reviewed GPU deployments, never a promise that an arbitrary
 * image works on a smaller card. This does not allocate pods or grant funds.
 */
import type { EntitlementStorage } from './entitlements.ts'

export type GpuWorkload = 'single-object' | 'detailed-object' | 'composed-scene'
export type QualifiedGpuProfile = {
  id: string; endpointId: string; imageDigest: string; engineRevision: string;
  workloads: GpuWorkload[]; vramGiB: number; gpuCount: number;
  rateMicroUsdPerSecond: number; quoteObservedAt: number; quoteExpiresAt: number;
  executionSeconds: number; coldStartSeconds: number; idleSeconds: number;
  minimumWorkers: 0; maximumWorkers: number;
  acceptingJobs: boolean; capacity: 'available' | 'low' | 'unavailable';
}
export type GpuRoutingRequest = {
  ownerScope: string; jobId: string; inputSha256: string;
  workload: GpuWorkload; engineRevision: string; imageDigest: string;
  minimumVramGiBPerGpu: number; gpuCount: number;
  maximumMicroUsd: number; remainingMicroUsd: number;
}
export type GpuProfileBinding = {
  revision: 'runpod-profile-binding-v1'; request: GpuRoutingRequest;
  profile: QualifiedGpuProfile; modeledMicroUsd: number; boundAt: number;
}
const ID = /^[A-Za-z0-9_-]{1,64}$/
const SHA = /^[a-f0-9]{64}$/
const UUID = /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/
const WORKLOADS: readonly GpuWorkload[] = ['single-object', 'detailed-object', 'composed-scene']
const integer = (n: number, min: number, max: number) => Number.isSafeInteger(n) && n >= min && n <= max
function need(condition: unknown, code: string): asserts condition { if (!condition) throw new Error(code) }
function validateRequest(r: GpuRoutingRequest) {
  need(SHA.test(r.ownerScope) && UUID.test(r.jobId) && SHA.test(r.inputSha256) &&
    WORKLOADS.includes(r.workload) && ID.test(r.engineRevision) && /^sha256:[a-f0-9]{64}$/.test(r.imageDigest) &&
    integer(r.minimumVramGiBPerGpu, 1, 1024) && integer(r.gpuCount, 1, 8) &&
    integer(r.maximumMicroUsd, 1, 6_000_000) && integer(r.remainingMicroUsd, 1, 30_000_000), 'INVALID_GPU_ROUTING_REQUEST')
}
function validProfile(p: QualifiedGpuProfile, now: number) {
  return ID.test(p.id) && ID.test(p.endpointId) && p.endpointId.length >= 5 &&
    /^sha256:[a-f0-9]{64}$/.test(p.imageDigest) && ID.test(p.engineRevision) &&
    Array.isArray(p.workloads) && p.workloads.length > 0 && p.workloads.every(w => WORKLOADS.includes(w)) &&
    integer(p.vramGiB, 1, 1024) && integer(p.gpuCount, 1, 8) &&
    integer(p.rateMicroUsdPerSecond, 1, 6_000_000) &&
    integer(p.executionSeconds, 1, 1800) && integer(p.coldStartSeconds, 0, 600) && integer(p.idleSeconds, 0, 5) &&
    p.minimumWorkers === 0 && integer(p.maximumWorkers, 1, 20) && p.acceptingJobs === true &&
    ['available', 'low', 'unavailable'].includes(p.capacity) &&
    integer(p.quoteObservedAt, now - 300_000, now) && integer(p.quoteExpiresAt, now + 1, p.quoteObservedAt + 300_000)
}
/** Select compatible, quoted capacity. VRAM is per GPU: 2x24GB is not 48GB.
 * Rate is for the entire worker (all GPUs), quoted by the trusted caller.
 * Capacity changes can affect selection only BEFORE the durable binding.
 */
export function selectRunpodProfile(request: GpuRoutingRequest, profiles: readonly QualifiedGpuProfile[], now: number): GpuProfileBinding {
  validateRequest(request)
  need(Number.isSafeInteger(now) && profiles.length <= 32, 'INVALID_GPU_PROFILE_CATALOG')
  need(new Set(profiles.map(p => p.id)).size === profiles.length &&
    new Set(profiles.map(p => p.endpointId)).size === profiles.length, 'DUPLICATE_GPU_PROFILE')
  const candidates = profiles.filter(p => validProfile(p, now) && p.capacity !== 'unavailable' &&
    p.engineRevision === request.engineRevision && p.imageDigest === request.imageDigest &&
    p.workloads.includes(request.workload) && p.vramGiB >= request.minimumVramGiBPerGpu && p.gpuCount === request.gpuCount)
    .map(profile => ({ profile, cost: profile.rateMicroUsdPerSecond *
      (profile.executionSeconds + profile.coldStartSeconds + profile.idleSeconds) }))
    .filter(p => Number.isSafeInteger(p.cost) && p.cost <= Math.min(request.maximumMicroUsd, request.remainingMicroUsd))
    .sort((a, b) => Number(a.profile.capacity === 'low') - Number(b.profile.capacity === 'low') ||
      a.cost - b.cost || a.profile.id.localeCompare(b.profile.id))
  need(candidates.length > 0, 'NO_QUALIFIED_GPU_CAPACITY_WITHIN_BUDGET')
  const selected = candidates[0]
  return structuredClone({ revision: 'runpod-profile-binding-v1', request, profile: selected.profile, modeledMicroUsd: selected.cost, boundAt: now })
}
/** Use the SAME durable account coordinator as RunpodQueue and funding.
 * A binding is retained across restart/uncertain POST; never fail over a claimed
 * job to another endpoint. Only a separately reconciled new request may reroute.
 * This binding is not a budget or storage reservation.
 */
export async function bindRunpodProfile(store: EntitlementStorage, request: GpuRoutingRequest,
  profiles: readonly QualifiedGpuProfile[], now: number): Promise<GpuProfileBinding> {
  request = structuredClone(request); profiles = structuredClone(profiles)
  validateRequest(request)
  const key = `runpod-profile:v1:${request.ownerScope}:${request.jobId}`
  return store.transaction(async tx => {
    const previous = await tx.get<GpuProfileBinding>(key)
    if (previous) {
      // Price and remaining balance may change, but identity/requirements cannot.
      const fields = ['ownerScope', 'jobId', 'inputSha256', 'workload', 'engineRevision', 'imageDigest',
        'minimumVramGiBPerGpu', 'gpuCount', 'maximumMicroUsd'] as const
      need(fields.every(k => previous.request[k] === request[k]), 'GPU_ROUTING_IDENTITY_CHANGED')
      return previous
    }
    const binding = selectRunpodProfile(request, profiles, now)
    await tx.put(key, binding)
    return binding
  })
}
