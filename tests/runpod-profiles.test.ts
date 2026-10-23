import test from 'node:test'
import assert from 'node:assert/strict'
import { bindRunpodProfile, selectRunpodProfile, type GpuRoutingRequest, type QualifiedGpuProfile } from '../server/runpodProfiles.ts'
import type { EntitlementStorage } from '../server/entitlements.ts'

const NOW = 1792750000000
const request: GpuRoutingRequest = { ownerScope: 'a'.repeat(64), jobId: '33333333-3333-4333-8333-333333333333',
  inputSha256: 'b'.repeat(64), workload: 'detailed-object', engineRevision: 'reviewed-fixture-v1',
  imageDigest: 'sha256:' + 'c'.repeat(64), minimumVramGiBPerGpu: 48, gpuCount: 1,
  maximumMicroUsd: 6_000_000, remainingMicroUsd: 30_000_000 }
// Fictional qualification records and prices: never production configuration.
function profile(id: string, vramGiB: number, rateMicroUsdPerSecond: number): QualifiedGpuProfile {
  return { id, endpointId: 'fixture_' + id, imageDigest: request.imageDigest, engineRevision: request.engineRevision,
    workloads: ['single-object', 'detailed-object'], vramGiB, gpuCount: 1, rateMicroUsdPerSecond,
    quoteObservedAt: NOW, quoteExpiresAt: NOW + 300_000, executionSeconds: 1200, coldStartSeconds: 300,
    idleSeconds: 5, minimumWorkers: 0, maximumWorkers: 2, acceptingJobs: true, capacity: 'available' }
}
const catalog = [profile('small', 24, 200), profile('medium', 48, 500), profile('large', 80, 1500)]
class Memory implements EntitlementStorage {
  data = new Map<string, unknown>(); pending = Promise.resolve()
  async get<T>(key: string) { return structuredClone(this.data.get(key)) as T | undefined }
  async put(key: string, value: unknown) { this.data.set(key, structuredClone(value)) }
  async transaction<T>(f: (s: EntitlementStorage) => Promise<T>): Promise<T> {
    const before = this.pending; let release!: () => void
    this.pending = new Promise<void>(r => { release = r }); await before
    try { return await f(this) } finally { release() }
  }
}
test('routes reviewed requirements to compatible GPU without treating several cards as pooled VRAM', () => {
  assert.equal(selectRunpodProfile(request, catalog, NOW).profile.id, 'medium')
  assert.equal(selectRunpodProfile({ ...request, minimumVramGiBPerGpu: 80 }, catalog, NOW).profile.id, 'large')
  assert.equal(selectRunpodProfile({ ...request, minimumVramGiBPerGpu: 24 }, catalog, NOW).profile.id, 'small')
  assert.throws(() => selectRunpodProfile({ ...request, gpuCount: 2 }, [{ ...catalog[0], gpuCount: 2 }], NOW), /NO_QUALIFIED/)
})
test('no unsupported scene, stale quote, wrong image, unavailable supply or unfunded job is admitted', () => {
  for (const change of [{ workload: 'composed-scene' as const }, { remainingMicroUsd: 1 }, { imageDigest: 'sha256:' + 'd'.repeat(64) }]) {
    assert.throws(() => selectRunpodProfile({ ...request, ...change }, catalog, NOW), /NO_QUALIFIED/)
  }
  for (const change of [{ quoteExpiresAt: NOW }, { quoteObservedAt: NOW + 1 }, { capacity: 'unavailable' as const }, { acceptingJobs: false }, { minimumWorkers: 1 }]) {
    assert.throws(() => selectRunpodProfile(request, catalog.map(p => ({ ...p, ...change })) as QualifiedGpuProfile[], NOW), /NO_QUALIFIED/)
  }
  assert.throws(() => selectRunpodProfile(request, [...catalog, catalog[0]], NOW), /DUPLICATE_GPU_PROFILE/)
})
test('available capacity is preferred within budget; low supply is still usable before dispatch', () => {
  const profiles = catalog.map(p => ({ ...p, capacity: p.id === 'medium' ? 'low' as const : p.capacity }))
  assert.equal(selectRunpodProfile(request, profiles, NOW).profile.id, 'large')
  assert.equal(selectRunpodProfile({ ...request, remainingMicroUsd: 1_000_000 }, profiles, NOW).profile.id, 'medium')
})
test('ten concurrent selections and a process restart cannot reroute the same paid identity', async () => {
  const store = new Memory()
  const choices = await Promise.all(Array.from({ length: 10 }, (_, i) => bindRunpodProfile(store, request,
    i % 2 ? [catalog[2]] : catalog, NOW)))
  assert.equal(new Set(choices.map(c => c.profile.endpointId)).size, 1)
  const restart = await bindRunpodProfile(store, request, [catalog[2]], NOW + 600_000)
  assert.equal(restart.profile.endpointId, choices[0].profile.endpointId)
  assert.equal(store.data.size, 1)
  await assert.rejects(bindRunpodProfile(store, { ...request, inputSha256: 'd'.repeat(64) }, catalog, NOW), /IDENTITY_CHANGED/)
  await assert.rejects(bindRunpodProfile(store, { ...request, engineRevision: 'other' }, catalog, NOW), /IDENTITY_CHANGED/)
})
test('stored bindings and caller changes cannot alter a selected quote or owner', async () => {
  const store = new Memory(), mutable = structuredClone(catalog), input = structuredClone(request)
  const pending = bindRunpodProfile(store, input, mutable, NOW)
  input.ownerScope = 'd'.repeat(64); mutable[1].rateMicroUsdPerSecond = 1
  const result = await pending
  assert.equal(result.request.ownerScope, request.ownerScope)
  assert.equal(result.profile.rateMicroUsdPerSecond, 500)
  result.profile.endpointId = 'altered'
  assert.equal((await bindRunpodProfile(store, request, catalog, NOW)).profile.endpointId, 'fixture_medium')
})
