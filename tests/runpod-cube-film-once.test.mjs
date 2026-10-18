import test from 'node:test'
import assert from 'node:assert/strict'
import {
  IMAGE, PURPOSE, SOURCE_SHA, cleanupOwned, selectGpu, sshAddress,
  taskName, validateContext, validateOwnedPod, validatePodConfiguration, validateRuntimePrice,
} from '../scripts/runpod-cube-film-once.mjs'

const RUN_ID = '39155555555'
const BRANCH = 'refs/heads/ops/cube-film-20261018'
const readyGpu = (overrides = {}) => ({
  gpuId: 'NVIDIA GeForce RTX 4090', memoryInGb: 24,
  secureCloud: true, available: true, stockStatus: 'LOW',
  securePricePerHr: 0.59, ...overrides,
})
const ownedPod = (overrides = {}) => ({
  id: 'film-pod-12345', name: taskName(RUN_ID), imageName: IMAGE,
  gpuTypeId: 'NVIDIA GeForce RTX 4090', gpuCount: 1,
  containerDiskInGb: 30, volumeInGb: 0, costPerHr: 0.59,
  env: {
    CUBE_FILM_PURPOSE: PURPOSE,
    CUBE_FILM_RUN_ID: RUN_ID,
    CUBE_FILM_SOURCE_SHA: SOURCE_SHA,
  },
  ...overrides,
})
const trustedContext = (overrides = {}) => ({
  GITHUB_ACTIONS: 'true', GITHUB_REPOSITORY: 'teslaeco/WORLDIFACT',
  GITHUB_REF: BRANCH, GITHUB_EVENT_NAME: 'push',
  GITHUB_RUN_ATTEMPT: '1', GITHUB_RUN_ID: RUN_ID,
  RUNPOD_API_KEY: 'non-secret-test-credential', ...overrides,
})

test('rental selection refuses unverified prices, unavailable capacity and unauthorized GPUs', () => {
  for (const changed of [
    { securePricePerHr: undefined }, { securePricePerHr: null },
    { securePricePerHr: '0.59' }, { securePricePerHr: NaN },
    { securePricePerHr: Infinity }, { securePricePerHr: 0 },
    { securePricePerHr: -1 }, { securePricePerHr: 1.000001 },
    { available: false }, { stockStatus: 'NONE' },
    { secureCloud: false }, { gpuId: 'NVIDIA H100 80GB HBM3' },
    { memoryInGb: 8 },
  ]) {
    assert.throws(() => selectGpu([readyGpu(changed)]),
      /NO_AUTHORIZED_GPU_IN_STOCK_BELOW_PRICE_LIMIT/)
  }
  assert.throws(() => selectGpu({ gpus: [readyGpu()] }), /GPU_CATALOG_INVALID/)
})

test('fresh eligible fallback wins when preferred GPU is unavailable or over budget', () => {
  const l4 = readyGpu({ gpuId: 'NVIDIA L4', securePricePerHr: 0.69 })
  assert.equal(selectGpu([readyGpu({ available: false }), l4]), l4)
  assert.equal(selectGpu([readyGpu({ securePricePerHr: 1.1 }), l4]), l4)
  assert.equal(selectGpu([l4, readyGpu()]).gpuId, 'NVIDIA GeForce RTX 4090')
})

test('actual billed rate must be verified independently after creation', () => {
  for (const costPerHr of [undefined, null, '0.59', NaN, Infinity, 0, -1, 1.001]) {
    assert.throws(() => validateRuntimePrice({ costPerHr }), /ACTUAL_GPU_PRICE_REFUSED/)
  }
  assert.equal(validateRuntimePrice({ costPerHr: 1 }), 1)
})

test('rental is admitted only on this task branch, original attempt and authenticated workflow context', () => {
  assert.doesNotThrow(() => validateContext(trustedContext()))
  for (const changed of [
    { GITHUB_ACTIONS: 'false' }, { GITHUB_REPOSITORY: 'someone/WORLDIFACT' },
    { GITHUB_REF: 'refs/heads/main' }, { GITHUB_REF: 'refs/heads/unreviewed' },
    { GITHUB_EVENT_NAME: 'pull_request' }, { GITHUB_EVENT_NAME: 'workflow_dispatch' },
    { GITHUB_RUN_ATTEMPT: '2' }, { GITHUB_RUN_ID: '39155;echo unsafe' },
    { RUNPOD_API_KEY: '' },
  ]) assert.throws(() => validateContext(trustedContext(changed)))
  assert.doesNotThrow(() => validateContext(trustedContext({ GITHUB_RUN_ATTEMPT: '2' }), true))
  assert.throws(() => validateContext(trustedContext({ GITHUB_REF: 'refs/heads/unreviewed' }), true))
})

test('ownership cannot be inferred from a matching name without all task provenance tags', () => {
  assert.equal(validateOwnedPod(ownedPod(), RUN_ID).id, 'film-pod-12345')
  for (const change of [
    { name: 'customer-existing-pod' }, { id: '../another-pod' },
    { env: {} },
    { env: { ...ownedPod().env, CUBE_FILM_RUN_ID: '39156666666' } },
    { env: { ...ownedPod().env, CUBE_FILM_SOURCE_SHA: '0'.repeat(40) } },
    { env: { ...ownedPod().env, CUBE_FILM_PURPOSE: 'unrelated-work' } },
  ]) assert.throws(() => validateOwnedPod(ownedPod(change), RUN_ID), /POD_IDENTITY_REFUSED/)
})

test('execution rejects changed provider image, GPU or storage while retaining cleanup provenance', () => {
  assert.doesNotThrow(() => validatePodConfiguration(ownedPod()))
  for (const changed of [
    { imageName: 'unreviewed/image:latest' }, { gpuCount: 2 },
    { gpuTypeId: 'NVIDIA H100 80GB HBM3' },
    { volumeInGb: 20 }, { networkVolumeId: 'existing-private-volume' },
  ]) {
    const pod = ownedPod(changed)
    assert.throws(() => validatePodConfiguration(pod), /POD_CONFIGURATION_REFUSED/)
    assert.equal(validateOwnedPod(pod, RUN_ID), pod)
  }
})

test('SSH target must be an IP and numeric port, never option or shell syntax', () => {
  assert.deepEqual(sshAddress({ ssh: { ip: '203.0.113.20', port: 22345 } }),
    { ip: '203.0.113.20', port: 22345 })
  assert.deepEqual(sshAddress({ ssh: { ip: '2001:db8::20', port: 22345 } }),
    { ip: '2001:db8::20', port: 22345 })
  for (const ssh of [null, {}, { ip: '-oProxyCommand=unsafe', port: 22 },
    { ip: '203.0.113.20;echo unsafe', port: 22 },
    { ip: '203.0.113.20', port: '22' }, { ip: '203.0.113.20', port: 0 },
    { ip: '203.0.113.20', port: 65536 }]) {
    assert.throws(() => sshAddress({ ssh }), /SSH_NOT_READY/)
  }
})

// Provider state transitions are injected so no network, credential or real
// waiting is involved. Every unexpected operation is refused by this fake.
function fakeProvider({ pods, pod, emptyReads = 0, deleteResponseError = false, presentAfterDelete = false }) {
  let deleted = false, readCount = 0
  const calls = [], waits = []
  return {
    calls, waits,
    async cliCall(args) {
      calls.push(args)
      assert.equal(args[0], 'pod')
      if (args[1] === 'list') {
        readCount += 1
        return deleted && !presentAfterDelete || readCount <= emptyReads ? [] : pods
      }
      if (args[1] === 'get') return pod
      if (args[1] === 'delete') {
        deleted = true
        if (deleteResponseError) throw Error('RUNPOD_RESPONSE_NOT_JSON')
        return { deleted: true, id: args[2] }
      }
      throw Error('UNEXPECTED_PROVIDER_OPERATION')
    },
    async wait(ms) { waits.push(ms) },
  }
}

test('cleanup deletes only exactly identified owned pod, then independently reads absence', async () => {
  const pod = ownedPod()
  const provider = fakeProvider({ pods: [{ id: pod.id }], pod })
  const result = await cleanupOwned(RUN_ID, provider)
  assert.equal(result.verifiedAbsent, true)
  assert.equal(result.resourcesDeleted, 1)
  assert.deepEqual(provider.calls.map(c => c.slice(0, 2)),
    [['pod', 'list'], ['pod', 'get'], ['pod', 'delete'], ['pod', 'list']])
  assert.equal(provider.calls.find(c => c[1] === 'delete')[2], pod.id)
})

test('ambiguous or foreign resources can never be selected for deletion', async () => {
  const pod = ownedPod()
  for (const scenario of [
    { pods: [{ id: pod.id }, { id: 'another-pod-123' }], pod },
    { pods: [{ id: pod.id }], pod: ownedPod({ env: {} }) },
  ]) {
    const provider = fakeProvider(scenario)
    await assert.rejects(cleanupOwned(RUN_ID, provider))
    assert.equal(provider.calls.some(c => c[1] === 'delete'), false)
  }
})

test('proven task-owned resource is removed even if provider execution configuration was rejected', async () => {
  const pod = ownedPod({ gpuCount: 2, costPerHr: 2 })
  const provider = fakeProvider({ pods: [{ id: pod.id }], pod })
  const result = await cleanupOwned(RUN_ID, provider)
  assert.equal(result.verifiedAbsent, true)
  assert.equal(provider.calls.filter(c => c[1] === 'delete').length, 1)
})

test('ambiguous create is reconciled until late visible owned pod is removed without another create', async () => {
  const pod = ownedPod()
  const provider = fakeProvider({ pods: [{ id: pod.id }], pod, emptyReads: 3 })
  const result = await cleanupOwned(RUN_ID, { ...provider, reconcileAbsent: true })
  assert.equal(result.verifiedAbsent, true)
  assert.equal(result.resourcesDeleted, 1)
  assert.equal(provider.waits.length, 3)
  assert.equal(provider.calls.some(c => c[1] === 'create'), false)
  assert.equal(provider.calls.filter(c => c[1] === 'delete').length, 1)
})

test('ambiguous create needs full bounded absence reconciliation before claiming no resource exists', async () => {
  const provider = fakeProvider({ pods: [], pod: null })
  const result = await cleanupOwned(RUN_ID, { ...provider, reconcileAbsent: true })
  assert.deepEqual(result, { verifiedAbsent: true, resourcesDeleted: 0, reconciledAbsent: true })
  assert.ok(provider.calls.length > 1)
  assert.ok(provider.waits.reduce((sum, ms) => sum + ms, 0) >= 60_000)
  assert.equal(provider.calls.every(c => c[1] === 'list'), true)
})

test('ambiguous delete acknowledgement is accepted only after independent absence readback', async () => {
  const pod = ownedPod()
  const provider = fakeProvider({ pods: [{ id: pod.id }], pod, deleteResponseError: true })
  const result = await cleanupOwned(RUN_ID, provider)
  assert.equal(result.verifiedAbsent, true)
  assert.equal(provider.calls.at(-1)[1], 'list')
  assert.equal(provider.calls.filter(c => c[1] === 'delete').length, 1)
})

test('delete acknowledgement never becomes a cleanup success while provider still reports the pod', async () => {
  const pod = ownedPod()
  const provider = fakeProvider({ pods: [{ id: pod.id }], pod, presentAfterDelete: true })
  await assert.rejects(cleanupOwned(RUN_ID, provider), /CLEANUP_NOT_VERIFIED/)
  assert.equal(provider.calls.filter(c => c[1] === 'delete').length, 1)
  assert.ok(provider.calls.filter(c => c[1] === 'list').length > 1)
})
