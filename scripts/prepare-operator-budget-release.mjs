/** Prepare the operator budget/private owner library release using GET only.
 * This module never uploads, deploys, changes settings, or calls an account DO.
 */
import { createHash } from 'node:crypto'
import { readFile, writeFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { buildAiShopUiConfig } from './build-compatible-mcc-config.mjs'
import { selectOwnerAccount } from './read-owner-account-preview.mjs'
import { checkCompatibleMccRelease } from './check-compatible-mcc-release.mjs'
import { OWNER_SCOPE_SHA256 } from '../tools/owner_account_read/worker.mjs'
import { verifyOperatorReleaseStaging } from './verify-operator-release-staging.mjs'

const UUID = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/
const SHA = /^[a-f0-9]{40}$/
const HASH = /^[a-f0-9]{64}$/
const CONFIG_SHA = 'af07ef342af7c13d2ecb8292c47a16511a50941ef1444926f0f2b97678ab1287'
const ORIGIN = 'https://worldifact.xodobrox.workers.dev'
const CONFIG_PATH = '.operator-budget-release.wrangler.json'
const TRAFFIC_CONFIG_PATH = '.operator-budget-traffic.wrangler.json'
const RECEIPT_PATH = '.operator-budget-release.private.json'
const RELEASE_INTENT = 'OPERATOR-BUDGET-AND-OWNER-PRIVATE-LIBRARY'
const LIBRARY_BINDING = { name: 'OWNER_MODEL_ARTIFACTS', type: 'r2_bucket', bucket_name: 'worldifact-artifacts' }
const object = value => !!value && typeof value === 'object' && !Array.isArray(value)
const fail = code => { throw new Error(code) }
const hash = value => createHash('sha256').update(value).digest('hex')
const canonical = value => JSON.stringify(ordered(value))
const uploadArgv = sha => ['wrangler', 'versions', 'upload', '--config', CONFIG_PATH, '--keep-vars', '--no-experimental-provision', '--no-experimental-auto-create', '--tag', 'operator-budget-' + sha]
const trafficArgv = versionId => ['wrangler', 'versions', 'deploy', versionId + '@100%', '--config', TRAFFIC_CONFIG_PATH, '--yes']
function preservingConfig(baseBytes) {
  if (hash(baseBytes) !== CONFIG_SHA) fail('RELEASE_CONFIG_CHANGED')
  const config = buildAiShopUiConfig(JSON.parse(baseBytes.toString()),
    { aiShopUi: true, preserveBilling: true, preserveRemoteVars: true, preserveSecrets: true })
  // The already verified private bucket exists; automatic resource creation is
  // disabled by the upload command. No other binding/config addition is allowed.
  return { ...config, r2_buckets: [{ binding: LIBRARY_BINDING.name, bucket_name: LIBRARY_BINDING.bucket_name }] }
}
function ordered(value) {
  return Array.isArray(value) ? value.map(ordered) : object(value)
    ? Object.fromEntries(Object.keys(value).sort().map(key => [key, ordered(value[key])])) : value
}
function context(env) {
  if (env.OPERATOR_RELEASE_APPROVAL !== 'PREPARE-OPERATOR-BUDGET-RELEASE' ||
      env.OPERATOR_RELEASE_INTENT !== RELEASE_INTENT ||
      env.GITHUB_REPOSITORY !== 'teslaeco/WORLDIFACT' || env.GITHUB_EVENT_NAME !== 'workflow_dispatch' ||
      env.GITHUB_REF !== 'refs/heads/main' || env.GITHUB_RUN_ATTEMPT !== '1' ||
      !/^[0-9]{4,20}$/.test(env.GITHUB_RUN_ID ?? '') || !SHA.test(env.GITHUB_SHA ?? '') ||
      env.GITHUB_SHA !== env.OPERATOR_RELEASE_APPROVED_SHA ||
      !/^[a-f0-9]{32}$/.test(env.CLOUDFLARE_ACCOUNT_ID ?? '') ||
      !/^[A-Za-z0-9_-]{20,256}$/.test(env.CLOUDFLARE_API_TOKEN ?? '')) fail('RELEASE_CONTEXT_UNVERIFIED')
}
async function readJson(url, env, fetcher) {
  const response = await fetcher(url, { method: 'GET', redirect: 'error', credentials: 'omit',
    headers: { Authorization: 'Bearer ' + env.CLOUDFLARE_API_TOKEN, Accept: 'application/json', 'Cache-Control': 'no-cache' },
    signal: AbortSignal.timeout(20000) })
  if (response.status !== 200 || !response.headers.get('content-type')?.includes('application/json')) fail('RELEASE_METADATA_UNAVAILABLE')
  const reader = response.body?.getReader()
  if (!reader) fail('RELEASE_METADATA_UNAVAILABLE')
  const chunks = []; let size = 0
  try {
    for (;;) {
      const { done, value } = await reader.read(); if (done) break
      size += value.byteLength; if (size > 262144) fail('RELEASE_METADATA_UNAVAILABLE')
      chunks.push(value)
    }
    const body = JSON.parse(Buffer.concat(chunks).toString('utf8'))
    if (body?.success !== true || !object(body.result)) fail('RELEASE_METADATA_UNAVAILABLE')
    return body.result
  } finally { await reader.cancel().catch(() => {}) }
}
const api = env => `https://api.cloudflare.com/client/v4/accounts/${env.CLOUDFLARE_ACCOUNT_ID}/workers/scripts/worldifact`
function activeDeployment(value) {
  const rows = value?.deployments, current = rows?.[0]
  if (!Array.isArray(rows) || rows.length < 1 || rows.length > 100 || !UUID.test(current?.id ?? '') ||
      current.strategy !== 'percentage' || !Number.isFinite(Date.parse(current.created_on)) ||
      rows.some(row => !Number.isFinite(Date.parse(row?.created_on)) || Date.parse(row.created_on) > Date.parse(current.created_on)) ||
      !Array.isArray(current.versions) || current.versions.length !== 1 ||
      !UUID.test(current.versions[0]?.version_id ?? '') || current.versions[0].percentage !== 100) fail('RELEASE_TRAFFIC_UNVERIFIED')
  return { deploymentId: current.id, versionId: current.versions[0].version_id, createdAt: current.created_on }
}
function bindingHash(bindings) {
  if (!Array.isArray(bindings) || bindings.length > 100 || bindings.some(row => !object(row) || typeof row.name !== 'string') ||
      new Set(bindings.map(row => row.name)).size !== bindings.length) fail('RELEASE_BINDINGS_UNVERIFIED')
  return hash(canonical([...bindings].sort((a, b) => a.name.localeCompare(b.name))))
}
function libraryBindings(bindings) {
  bindingHash(bindings)
  const library = bindings.find(row => row.name === LIBRARY_BINDING.name)
  if (library) {
    const allowed = new Set(['name', 'type', 'bucket_name', 'jurisdiction'])
    if (Object.keys(library).some(key => !allowed.has(key)) || library.type !== LIBRARY_BINDING.type ||
        library.bucket_name !== LIBRARY_BINDING.bucket_name ||
        library.jurisdiction !== undefined && library.jurisdiction !== 'default') fail('RELEASE_LIBRARY_BINDING_UNVERIFIED')
  }
  return { present: !!library, preserved: bindings.filter(row => row.name !== LIBRARY_BINDING.name) }
}
function settingsHash(settings) {
  // /settings combines script and version settings; it does not identify the
  // version serving traffic. --tag intentionally changes version annotations.
  // Preserve every other field, including unknown annotations, placement and
  // cache. The exact new workers/tag is checked on the immutable candidate.
  const { annotations, ...preserved } = settings
  if (annotations !== undefined) {
    if (!object(annotations)) fail('RELEASE_SETTINGS_UNVERIFIED')
    const { 'workers/tag': _reviewedVersionTag, ...unchangedAnnotations } = annotations
    if (Object.keys(unchangedAnnotations).length) preserved.annotations = unchangedAnnotations
  }
  return hash(canonical({ ...preserved, bindings: libraryBindings(settings.bindings).preserved.sort((a, b) => a.name.localeCompare(b.name)) }))
}
function verifyBindings(bindings, config, ownerHash) {
  bindingHash(bindings)
  selectOwnerAccount(bindings, ownerHash)
  const ledger = bindings.find(row => row.name === 'ACCOUNT_LEDGER_MODE')
  // connect-billing.ts stores this setting using secret bulk upload. Metadata
  // proves only that the secret binding exists, never its hidden runtime value.
  // The live account DO route remains responsible for enforcing env === 'live'.
  if (!(ledger?.type === 'secret_text' || ledger?.type === 'plain_text' && ledger.text === 'live'))
    fail('RELEASE_LIVE_LEDGER_UNVERIFIED')
  const expected = new Set([config.assets.binding, ...config.durable_objects.bindings.map(row => row.name), ...config.ratelimits.map(row => row.name)])
  const inherited = new Set(['plain_text', 'json', 'secret_text', 'secret_key'])
  for (const row of libraryBindings(bindings).preserved) {
    if (inherited.has(row.type)) {
      if (expected.has(row.name)) fail('RELEASE_BINDINGS_UNVERIFIED')
      continue
    }
    if (!expected.delete(row.name)) fail('RELEASE_BINDINGS_UNVERIFIED')
    if (row.name === config.assets.binding) {
      if (row.type !== 'assets') fail('RELEASE_BINDINGS_UNVERIFIED')
    } else if (row.type === 'durable_object_namespace') {
      const desired = config.durable_objects.bindings.find(value => value.name === row.name)
      if (!desired || row.class_name !== desired.class_name || !/^[a-f0-9]{32}$/.test(row.namespace_id ?? '') ||
          row.script_name !== undefined && row.script_name !== 'worldifact' || row.environment !== undefined)
        fail('RELEASE_BINDINGS_UNVERIFIED')
    } else if (row.type === 'ratelimit') {
      const desired = config.ratelimits.find(value => value.name === row.name)
      if (!desired || String(row.namespace_id) !== desired.namespace_id || canonical(row.simple) !== canonical(desired.simple))
        fail('RELEASE_BINDINGS_UNVERIFIED')
    } else fail('RELEASE_BINDINGS_UNVERIFIED')
  }
  if (expected.size) fail('RELEASE_BINDINGS_UNVERIFIED')
}

export async function prepareOperatorBudgetRelease(baseBytes, env, { fetcher = fetch, now = Date.now, ownerHash = OWNER_SCOPE_SHA256 } = {}) {
  context(env)
  const config = preservingConfig(baseBytes)
  const endpoint = api(env)
  const previous = activeDeployment(await readJson(endpoint + '/deployments', env, fetcher))
  const settings = await readJson(endpoint + '/settings', env, fetcher)
  verifyBindings(settings.bindings, config, ownerHash)
  if (settings.compatibility_date !== config.compatibility_date ||
      canonical(settings.compatibility_flags ?? []) !== canonical(config.compatibility_flags ?? [])) fail('RELEASE_RUNTIME_CONFIG_CHANGED')
  const previousVersion = await readJson(endpoint + '/versions/' + previous.versionId, env, fetcher)
  if (previousVersion.id !== previous.versionId || !object(previousVersion.resources?.script_runtime) ||
      previousVersion.resources.script_runtime.compatibility_date !== config.compatibility_date ||
      canonical(previousVersion.resources.script_runtime.compatibility_flags ?? []) !== canonical(config.compatibility_flags ?? []) ||
      bindingHash(libraryBindings(previousVersion.resources?.bindings).preserved) !== bindingHash(libraryBindings(settings.bindings).preserved)) fail('RELEASE_PREVIOUS_VERSION_UNVERIFIED')
  verifyBindings(previousVersion.resources.bindings, config, ownerHash)
  const scriptSettings = await readJson(endpoint + '/script-settings', env, fetcher)
  const subdomain = await readJson(endpoint + '/subdomain', env, fetcher)
  if (subdomain.enabled !== true || subdomain.previews_enabled !== true) fail('RELEASE_PREVIEW_NOT_ENABLED')
  const current = activeDeployment(await readJson(endpoint + '/deployments', env, fetcher))
  if (canonical(previous) !== canonical(current)) fail('RELEASE_PRODUCTION_CHANGED')
  const preparedAt = now()
  if (!Number.isSafeInteger(preparedAt) || preparedAt < Date.parse(previous.createdAt)) fail('RELEASE_CLOCK_UNVERIFIED')
  const receipt = { revision: 'worldifact-operator-budget-release-v1', worker: 'worldifact', origin: ORIGIN,
    releaseIntent: RELEASE_INTENT, previousLibraryBinding: libraryBindings(previousVersion.resources.bindings).present,
    settingsBasis: 'active-version-and-script-settings-v1', scriptSettingsSha256: hash(canonical(scriptSettings)),
    githubSha: env.GITHUB_SHA, githubRunId: env.GITHUB_RUN_ID, preparedAt, expiresAt: preparedAt + 30 * 60 * 1000,
    previous, settingsSha256: settingsHash(settings), bindingsSha256: bindingHash(libraryBindings(previousVersion.resources.bindings).preserved),
    runtimeSha256: hash(canonical(previousVersion.resources.script_runtime)),
    originalConfigSha256: CONFIG_SHA, preservingConfigSha256: hash(canonical(config)), migrationsSha256: hash(canonical(config.migrations)),
    previewEnabled: true, productionUnchanged: true, generationStarted: false, customerRecordsChanged: false, runtimeLedgerModeVerified: false,
    uploadArgv: uploadArgv(env.GITHUB_SHA), rollbackArgv: trafficArgv(previous.versionId),
    rollbackScope: 'worker-version-only; durable objects, customer records and artifacts are not rolled back' }
  // Pinned Wrangler's versions deploy synchronizes any declared non-versioned
  // settings. A separate config prevents implicit observability/tail updates.
  const trafficConfig = { name: 'worldifact', compatibility_date: config.compatibility_date }
  return { config, trafficConfig, receipt }
}

function requireReceipt(receipt, env, now, config, allowExpired = false) {
  context(env)
  if (receipt?.revision !== 'worldifact-operator-budget-release-v1' || receipt.worker !== 'worldifact' || receipt.origin !== ORIGIN ||
      receipt.releaseIntent !== RELEASE_INTENT || typeof receipt.previousLibraryBinding !== 'boolean' ||
      receipt.githubSha !== env.GITHUB_SHA || receipt.githubRunId !== env.GITHUB_RUN_ID ||
      !Number.isSafeInteger(receipt.preparedAt) || receipt.preparedAt > now || receipt.expiresAt !== receipt.preparedAt + 1800000 || !allowExpired && now >= receipt.expiresAt ||
      !UUID.test(receipt.previous?.versionId ?? '') || !UUID.test(receipt.previous?.deploymentId ?? '') ||
      !Number.isFinite(Date.parse(receipt.previous.createdAt)) || Date.parse(receipt.previous.createdAt) > receipt.preparedAt ||
      receipt.originalConfigSha256 !== CONFIG_SHA || receipt.preservingConfigSha256 !== hash(canonical(config)) ||
      receipt.migrationsSha256 !== hash(canonical(config.migrations)) ||
      receipt.previewEnabled !== true || receipt.productionUnchanged !== true || receipt.generationStarted !== false || receipt.customerRecordsChanged !== false ||
      receipt.runtimeLedgerModeVerified !== false ||
      receipt.settingsBasis !== 'active-version-and-script-settings-v1' || !HASH.test(receipt.scriptSettingsSha256 ?? '') ||
      canonical(receipt.uploadArgv) !== canonical(uploadArgv(env.GITHUB_SHA)) ||
      canonical(receipt.rollbackArgv) !== canonical(trafficArgv(receipt.previous.versionId)) ||
      !HASH.test(receipt.settingsSha256 ?? '') || !HASH.test(receipt.bindingsSha256 ?? '') || !HASH.test(receipt.runtimeSha256 ?? '')) fail('RELEASE_RECEIPT_UNVERIFIED')
}

/** Read-only reconciliation also remains available after the admission window. */
export async function inspectOperatorRelease(receipt, env, { fetcher = fetch, now = Date.now } = {}) {
  const config = preservingConfig(await readFile(new URL('../wrangler.jsonc', import.meta.url)))
  requireReceipt(receipt, env, now(), config, true)
  const endpoint = api(env)
  const before = activeDeployment(await readJson(endpoint + '/deployments', env, fetcher))
  const settings = await readJson(endpoint + '/settings', env, fetcher)
  const version = await readJson(endpoint + '/versions/' + before.versionId, env, fetcher)
  if (version.id !== before.versionId || !object(version.resources?.script_runtime)) fail('RELEASE_ACTIVE_VERSION_UNVERIFIED')
  const activeBindings = libraryBindings(version.resources.bindings)
  const scriptSettings = await readJson(endpoint + '/script-settings', env, fetcher)
  const after = activeDeployment(await readJson(endpoint + '/deployments', env, fetcher))
  if (canonical(before) !== canonical(after)) fail('RELEASE_PRODUCTION_CHANGED')
  return { ...after, settingsUnchanged: settingsHash(settings) === receipt.settingsSha256 &&
    hash(canonical(scriptSettings)) === receipt.scriptSettingsSha256 &&
    bindingHash(activeBindings.preserved) === receipt.bindingsSha256 && hash(canonical(version.resources.script_runtime)) === receipt.runtimeSha256,
    ownerLibraryBindingPresent: activeBindings.present, runtimeLedgerModeVerified: false, readOnly: true }
}

/** Verify an exact promoted version; this never exercises paid generation. */
export async function verifyOperatorRelease(receipt, expectedVersionId, env,
  { fetcher = fetch, now = Date.now, dist = 'dist', rollback = false } = {}) {
  if (!UUID.test(expectedVersionId) || rollback && expectedVersionId !== receipt.previous?.versionId) fail('RELEASE_VERSION_INVALID')
  const verify = async () => {
    const current = await inspectOperatorRelease(receipt, env, { fetcher, now })
    if (current.versionId !== expectedVersionId || !current.settingsUnchanged ||
        current.ownerLibraryBindingPresent !== (rollback ? receipt.previousLibraryBinding : true)) fail('RELEASE_ACTIVE_VERSION_UNVERIFIED')
    return current
  }
  await verify()
  if (rollback) {
    const health = await fetcher(ORIGIN + '/api/health', { method: 'GET', redirect: 'error', credentials: 'omit',
      headers: { 'Cache-Control': 'no-cache' }, signal: AbortSignal.timeout(20000) })
    if (health.status !== 200 || !health.headers.get('content-type')?.includes('application/json')) fail('RELEASE_HEALTH_UNVERIFIED')
    const body = await health.text()
    if (body.length > 16384) fail('RELEASE_HEALTH_UNVERIFIED')
    const value = JSON.parse(body)
    if (!['READY', 'DEMO'].includes(value?.mode) || typeof value.generationReady !== 'boolean') fail('RELEASE_HEALTH_UNVERIFIED')
  } else await checkCompatibleMccRelease({ origin: ORIGIN, versionId: expectedVersionId }, { dist, fetcher })
  const current = await verify()
  return { verified: true, versionId: current.versionId, deploymentId: current.deploymentId, settingsUnchanged: true,
    runtimeLedgerModeVerified: false, readOnly: true }
}
export function readUploadedVersion(ndjson, receipt) {
  if (typeof ndjson !== 'string' || ndjson.length > 262144) fail('RELEASE_UPLOAD_UNVERIFIED')
  const entries = ndjson.split('\n').filter(line => line.trim()).map(line => JSON.parse(line))
  const uploads = entries.filter(row => row.type === 'version-upload')
  if (uploads.length !== 1) fail('RELEASE_UPLOAD_UNVERIFIED')
  const row = uploads[0]
  if (row.version !== 1 || row.worker_name !== 'worldifact' || row.worker_name_overridden !== false ||
      !UUID.test(row.version_id ?? '') || row.version_id === receipt.previous.versionId || row.wrangler_environment || row.preview_alias_url ||
      row.preview_url !== undefined && row.preview_url !== `https://${row.version_id.slice(0, 8)}-worldifact.xodobrox.workers.dev`) fail('RELEASE_UPLOAD_UNVERIFIED')
  // Cloudflare does not generate version URLs for Workers implementing Durable
  // Objects. Absence requires actual isolated staging, never an invented URL.
  return { versionId: row.version_id, previewOrigin: row.preview_url ?? null }
}

/** Uploaded preview checks prove HTTP/assets only, not an upgraded live DO. */
export async function verifyOperatorBudgetPreview(ndjson, receipt, env, { fetcher = fetch, now = Date.now, dist = 'dist', verifyStaging = verifyOperatorReleaseStaging } = {}) {
  const config = preservingConfig(await readFile(new URL('../wrangler.jsonc', import.meta.url)))
  requireReceipt(receipt, env, now(), config)
  const candidate = readUploadedVersion(ndjson, receipt), endpoint = api(env)
  const verifyUnchanged = async () => {
    const active = await inspectOperatorRelease(receipt, env, { fetcher, now })
    const identity = { deploymentId: active.deploymentId, versionId: active.versionId, createdAt: active.createdAt }
    if (canonical(identity) !== canonical(receipt.previous) || !active.settingsUnchanged ||
        active.ownerLibraryBindingPresent !== receipt.previousLibraryBinding)
      fail('RELEASE_PRODUCTION_CHANGED')
  }
  await verifyUnchanged()
  const version = await readJson(endpoint + '/versions/' + candidate.versionId, env, fetcher)
  const candidateBindings = libraryBindings(version.resources?.bindings)
  if (version.id !== candidate.versionId || !candidateBindings.present || bindingHash(candidateBindings.preserved) !== receipt.bindingsSha256)
    fail('RELEASE_UPLOADED_BINDINGS_CHANGED')
  if (!object(version.resources?.script_runtime) || hash(canonical(version.resources.script_runtime)) !== receipt.runtimeSha256)
    fail('RELEASE_UPLOADED_RUNTIME_CHANGED')
  const createdAt = Date.parse(version.metadata?.created_on)
  if (!Number.isFinite(createdAt) || createdAt < receipt.preparedAt - 60000 || createdAt > now() + 60000 ||
      version.annotations?.['workers/tag'] !== 'operator-budget-' + receipt.githubSha) fail('RELEASE_UPLOAD_PROVENANCE_UNVERIFIED')
  let verified, staging = null
  if (candidate.previewOrigin) {
    const previewFetch = (url, init) => {
      const target = new URL(url)
      if (target.origin !== ORIGIN || target.search || target.hash || init?.method !== 'GET' ||
          target.pathname.startsWith('/api/') && target.pathname !== '/api/health') fail('RELEASE_PREVIEW_ROUTE_REFUSED')
      return fetcher(new URL(target.pathname, candidate.previewOrigin), init)
    }
    verified = await checkCompatibleMccRelease({ origin: ORIGIN, versionId: candidate.versionId },
      { dist, fetcher: previewFetch, retryDelaysMs: [] })
  } else {
    staging = await verifyStaging(env, { dist, versionId: candidate.versionId })
    if (staging?.revision !== 'worldifact-operator-release-staging-v1' || staging.verified !== true ||
        staging.githubSha !== receipt.githubSha || staging.githubRunId !== receipt.githubRunId ||
        staging.versionId !== candidate.versionId || staging.previewStopped !== true ||
        staging.mode !== 'DEMO' || staging.generationReady !== false || staging.providerCalls !== 0 ||
        staging.productionBindings !== false || staging.uploadedVersionHttpVerified !== false ||
        !Number.isSafeInteger(staging.verifiedAssets) || staging.verifiedAssets < 1 ||
        !Number.isSafeInteger(staging.htmlRoutes) || staging.htmlRoutes < 1) fail('RELEASE_STAGING_UNVERIFIED')
    verified = staging
  }
  await verifyUnchanged()
  requireReceipt(receipt, env, now(), config)
  return { revision: 'worldifact-operator-budget-preview-v1', ...candidate, githubSha: receipt.githubSha,
    verificationMethod: staging ? 'isolated-remote-staging' : 'version-url', staging,
    uploadedVersionHttpVerified: !staging,
    previous: receipt.previous, verifiedAssets: verified.verifiedAssets, htmlRoutes: verified.htmlRoutes,
    ownerLibraryBinding: LIBRARY_BINDING.name, ownerLibraryBucket: LIBRARY_BINDING.bucket_name,
    productionUnchanged: true, readOnly: true, liveOperatorRouteVerified: false, runtimeLedgerModeVerified: false,
    promoteArgv: trafficArgv(candidate.versionId), rollbackArgv: trafficArgv(receipt.previous.versionId) }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    if (process.argv.length !== 2) fail('RELEASE_ARGUMENTS_INVALID')
    const { config, trafficConfig, receipt } = await prepareOperatorBudgetRelease(await readFile('wrangler.jsonc'), process.env)
    await writeFile(CONFIG_PATH, JSON.stringify(config, null, 2) + '\n', { flag: 'wx', mode: 0o600 })
    await writeFile(TRAFFIC_CONFIG_PATH, JSON.stringify(trafficConfig, null, 2) + '\n', { flag: 'wx', mode: 0o600 })
    await writeFile(RECEIPT_PATH, JSON.stringify(receipt, null, 2) + '\n', { flag: 'wx', mode: 0o600 })
    console.log('Prepared private release config and rollback receipt. GET-only; no upload or deployment performed.')
  } catch {
    console.error('OPERATOR_RELEASE_PREPARATION_UNVERIFIED: no upload or deployment performed; private metadata suppressed.')
    process.exitCode = 1
  }
}
