/** Fixed-scope Runpod observation. No resource mutation, inference or log reads. */
import { writeFile } from 'node:fs/promises'
import { createHash } from 'node:crypto'
import { pathToFileURL } from 'node:url'
import { RUNPOD_ORIGIN } from './runpod-readonly-preflight.mjs'
import { GPU_CATALOG_PATH } from './runpod-gpu-catalog-readonly.mjs'

export const RUN_ID = '39560615327'
export const CURRENT_NAME = 'WORLDIFACT-GENERAL3D-' + RUN_ID
export const LEGACY_NAME = 'WORLDIFACT-3D-FLEX'
export const IMAGE = 'ghcr.io/teslaeco/worldifact-runpod3d@sha256:71ef1ee205d5ca4704650a73b6a463323d20b261dd578e15170a93fc9a991299'
export const REPORT_FILE = 'general3d-resource-observation.json'
const RUNTIME = 'https://api.runpod.ai'
const STATUS = new Set(['RUNNING', 'IDLE', 'READY', 'BUSY', 'INITIALIZING', 'STARTING', 'THROTTLED', 'UNHEALTHY', 'STOPPED', 'EXITED', 'TERMINATED'])
const COUNTS = ['total', 'running', 'idle', 'ready', 'initializing', 'throttled', 'unhealthy']
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value)
const count = (value, maximum = 1000000) => Number.isSafeInteger(value) && value >= 0 && value <= maximum ? value : null
const boundedString = (value, maximum) => typeof value === 'string' && value.length > 0 && value.length <= maximum && [...value].every(char => char.codePointAt(0) >= 32 && char.codePointAt(0) !== 127)
const safeId = (value, secret) => typeof value === 'string' && /^[A-Za-z0-9_-]{5,100}$/.test(value) && !value.includes(secret)
const failure = code => { throw new Error(code) }
const completePage = value => object(value) && value.hasNextPage === false && (value.nextCursor === null || value.nextCursor === undefined || value.nextCursor === '')
const unknownCounts = value => Object.fromEntries(COUNTS.map(key => [key, count(value?.[key])]))
const ERROR_CODES = new Set(['OBSERVE_REDIRECT_REFUSED', 'OBSERVE_HTTP_NOT_OK', 'OBSERVE_NOT_JSON', 'OBSERVE_BODY_UNAVAILABLE',
  'OBSERVE_RESPONSE_TOO_LARGE', 'OBSERVE_IDENTITY_UNVERIFIED', 'OBSERVE_PATH_REFUSED', 'OBSERVE_READ_TIMEOUT',
  'OBSERVE_WORKERS_UNVERIFIED', 'OBSERVE_WORKER_PAGINATION_UNVERIFIED', 'OBSERVE_CATALOG_UNVERIFIED',
  'OBSERVE_CATALOG_PAGINATION_UNVERIFIED', 'OBSERVE_INVENTORY_INCOMPLETE', 'OBSERVE_DUPLICATE_ENDPOINT_IDENTITY', 'OBSERVE_HEALTH_UNVERIFIED'])
const safeError = error => ERROR_CODES.has(error?.message) ? error.message : 'OBSERVE_READ_FAILED'

async function boundedJson(response) {
  if (response.redirected || response.status >= 300 && response.status < 400) failure('OBSERVE_REDIRECT_REFUSED')
  if (response.status !== 200) failure('OBSERVE_HTTP_NOT_OK')
  if (!response.headers.get('content-type')?.toLowerCase().includes('application/json')) failure('OBSERVE_NOT_JSON')
  const reader = response.body?.getReader(); if (!reader) failure('OBSERVE_BODY_UNAVAILABLE')
  const chunks = []; let size = 0
  try {
    for (;;) {
      const next = await reader.read(); if (next.done) break
      size += next.value.byteLength; if (size > 2000000) failure('OBSERVE_RESPONSE_TOO_LARGE')
      chunks.push(next.value)
    }
    return JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(Buffer.concat(chunks)))
  } finally { void reader.cancel().catch(() => {}) }
}

function readClient(apiKey, fetcher) {
  const allowed = new Set([RUNPOD_ORIGIN + '/v2/serverless', RUNPOD_ORIGIN + GPU_CATALOG_PATH])
  return {
    allowEndpoint(id) {
      if (!safeId(id, apiKey)) failure('OBSERVE_IDENTITY_UNVERIFIED')
      for (const suffix of ['', '/workers']) allowed.add(RUNPOD_ORIGIN + '/v2/serverless/' + id + suffix)
      allowed.add(RUNTIME + '/v2/' + id + '/health')
    },
    async get(url) {
      if (!allowed.has(url)) failure('OBSERVE_PATH_REFUSED')
      const abort = new AbortController(); let timer
      try {
        return await Promise.race([
          (async () => boundedJson(await fetcher(url, { method: 'GET', redirect: 'error', signal: abort.signal,
            headers: { Authorization: 'Bearer ' + apiKey, Accept: 'application/json' } })))(),
          new Promise((_, reject) => { timer = setTimeout(() => { abort.abort(); reject(new Error('OBSERVE_READ_TIMEOUT')) }, 12000) }),
        ])
      } finally { clearTimeout(timer); abort.abort() }
    },
  }
}

function workersProjection(value, secret) {
  if (!object(value) || !Array.isArray(value.workers) || value.workers.length > 1000) failure('OBSERVE_WORKERS_UNVERIFIED')
  if (value.pagination !== undefined && !completePage(value.pagination)) failure('OBSERVE_WORKER_PAGINATION_UNVERIFIED')
  const workers = value.workers.map(row => ({ id: safeId(row?.id, secret) ? row.id : null,
    status: typeof row?.status === 'string' && STATUS.has(row.status.toUpperCase()) ? row.status.toUpperCase() : 'UNKNOWN' }))
  // This API may omit pagination. A summary total is not proof that every
  // worker was returned; reported idle/ready counters can also overlap.
  return { complete: value.pagination === undefined ? null : true, observedCount: workers.length, summary: unknownCounts(value.summary), workers }
}

function catalogProjection(value) {
  if (!object(value) || !Array.isArray(value.gpus) || value.gpus.length > 300) failure('OBSERVE_CATALOG_UNVERIFIED')
  if (value.pagination !== undefined && !completePage(value.pagination)) failure('OBSERVE_CATALOG_PAGINATION_UNVERIFIED')
  const rates = []
  for (const row of value.gpus) {
    const kind = typeof row?.name === 'string' ? ['A100', 'H100', 'L4', '4090'].find(name => new RegExp('(?:^|[^a-z0-9])' + name + '(?:$|[^a-z0-9])', 'i').test(row.name)) : null
    if (!kind) continue
    const rate = row.price?.serverless
    const hourly = typeof rate === 'number' && Number.isFinite(rate) && rate > 0 && rate <= 20 ? rate : null
    rates.push({ kind, memoryGB: typeof row.memory === 'number' && row.memory > 0 && row.memory <= 200 ? row.memory : null,
      availability: ['HIGH', 'MEDIUM', 'LOW', 'NONE'].includes(row.availability) ? row.availability : 'UNKNOWN',
      priceUsdPerGpuHour: hourly, fiveMinutesPerGpuUsd: hourly === null ? null : hourly / 12,
      basis: 'current-serverless-catalog-quote-not-invoice' })
  }
  return { verified: true, rates, actualInvoiceUsd: null, storageAndOtherChargesUsd: null,
    fiveMinuteCalculation: 'priceUsdPerGpuHour * 5 / 60; one GPU; quote only' }
}

export async function observeGeneral3dResources(apiKey, { fetcher = fetch, now = Date.now } = {}) {
  const report = { revision: 'worldifact-general3d-resource-observation-v1', observedAt: new Date(now()).toISOString(),
    paidRunId: RUN_ID, readOnly: true, verified: false, paidInference: 0, resourcesChanged: 0,
    inventoryComplete: false, endpoints: [], quote: { verified: false, actualInvoiceUsd: null } }
  if (typeof apiKey !== 'string' || apiKey.length < 12 || apiKey.length > 512 || /\s/.test(apiKey)) return { ...report, reason: 'OBSERVE_SECRET_UNAVAILABLE' }
  const client = readClient(apiKey, fetcher)
  try {
    const inventory = await client.get(RUNPOD_ORIGIN + '/v2/serverless')
    if (!object(inventory) || !Array.isArray(inventory.endpoints) || inventory.endpoints.length > 5000 || !completePage(inventory.pagination)) failure('OBSERVE_INVENTORY_INCOMPLETE')
    const ids = new Set()
    for (const row of inventory.endpoints) {
      if (!object(row) || !safeId(row.id, apiKey) || !boundedString(row.name, 200) || ids.has(row.id)) failure('OBSERVE_INVENTORY_INCOMPLETE')
      ids.add(row.id)
    }
    report.inventoryComplete = true
    for (const name of [CURRENT_NAME, LEGACY_NAME]) {
      const matches = inventory.endpoints.filter(row => row?.name === name)
      if (matches.length > 1) failure('OBSERVE_DUPLICATE_ENDPOINT_IDENTITY')
      if (!matches.length) { report.endpoints.push({ name, status: 'ABSENT', verified: true, reason: 'complete-inventory-no-matching-endpoint' }); continue }
      const row = matches[0]
      if (!boundedString(row.image, 512) || name === CURRENT_NAME && row.image !== IMAGE) failure('OBSERVE_IDENTITY_UNVERIFIED')
      client.allowEndpoint(row.id)
      const detail = await client.get(RUNPOD_ORIGIN + '/v2/serverless/' + row.id)
      if (!object(detail) || detail.id !== row.id || detail.name !== name || detail.image !== row.image) failure('OBSERVE_IDENTITY_UNVERIFIED')
      const endpoint = { id: row.id, name, ...(name === CURRENT_NAME ? { image: IMAGE } : {
        imageSha256: createHash('sha256').update(row.image).digest('hex'), imageIdentityBasis: 'matching-inventory-and-detail' }), status: 'PRESENT', verified: false,
        configuration: { minimumWorkers: count(detail.workers?.min), maximumWorkers: count(detail.workers?.max), idleTimeoutSeconds: count(detail.workers?.idleTimeout),
          gpuCountPerWorker: count(detail.gpu?.count), executionTimeoutMs: count(detail.timeout, 86400000) },
        workerObservation: null, health: null }
      report.endpoints.push(endpoint)
      try { endpoint.workerObservation = workersProjection(await client.get(RUNPOD_ORIGIN + '/v2/serverless/' + row.id + '/workers'), apiKey) }
      catch (error) { endpoint.workerReason = safeError(error) }
      try {
        const health = await client.get(RUNTIME + '/v2/' + row.id + '/health')
        if (!object(health) || !object(health.workers) || !object(health.jobs)) failure('OBSERVE_HEALTH_UNVERIFIED')
        endpoint.health = { workers: unknownCounts(health.workers), jobs: { inQueue: count(health.jobs.inQueue), inProgress: count(health.jobs.inProgress) } }
      } catch (error) { endpoint.healthReason = safeError(error) }
      endpoint.verified = endpoint.workerObservation !== null && endpoint.health !== null
    }
    try { report.quote = catalogProjection(await client.get(RUNPOD_ORIGIN + GPU_CATALOG_PATH)) }
    catch (error) { report.quote.reason = safeError(error) }
    report.verified = report.endpoints.every(row => row.verified) && report.quote.verified
  } catch (error) { report.reason = safeError(error) }
  return report
}

export async function main(env = process.env, { observe = observeGeneral3dResources,
  persist = value => writeFile(REPORT_FILE, JSON.stringify(value, null, 2) + '\n', { flag: 'wx', mode: 0o600 }),
  output = value => process.stdout.write(JSON.stringify(value) + '\n') } = {}) {
  if (env.GITHUB_REPOSITORY !== 'teslaeco/WORLDIFACT' || env.GITHUB_REF !== 'refs/heads/main' || env.GITHUB_EVENT_NAME !== 'workflow_dispatch' ||
      env.GITHUB_RUN_ATTEMPT !== '1' || !/^[a-f0-9]{40}$/.test(env.GITHUB_SHA ?? '') || /^0+$/.test(env.GITHUB_SHA) ||
      env.REVIEWED_SHA !== env.GITHUB_SHA || env.GENERAL3D_RESOURCE_CONFIRMATION !== 'OBSERVE-GENERAL3D-RESOURCES-GET-ONLY') {
    output({ verified: false, reason: 'OBSERVE_CONTEXT_REFUSED' }); return 1
  }
  try { const report = await observe(env.RUNPOD_API_KEY); await persist(report); output({ verified: report.verified, readOnly: true }); return report.verified ? 0 : 1 }
  catch { output({ verified: false, reason: 'OBSERVE_REPORT_UNAVAILABLE' }); return 1 }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) main().then(code => { process.exitCode = code })
