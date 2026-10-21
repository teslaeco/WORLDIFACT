/** Real remote HTTP staging for a Worker that cannot receive a Version URL.
 * Runs the reviewed application/default export and exact built assets with no
 * production bindings. This never claims to execute the uploaded version ID. */
import { createHash, randomBytes } from 'node:crypto'
import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import { dirname, join, resolve } from 'node:path'
import { tmpdir } from 'node:os'
import { fileURLToPath } from 'node:url'
import { checkCompatibleMccRelease } from './check-compatible-mcc-release.mjs'

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const ORIGIN = 'https://worldifact.xodobrox.workers.dev'
const CONFIG_SHA = 'af07ef342af7c13d2ecb8292c47a16511a50941ef1444926f0f2b97678ab1287'
const UUID = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/
const hash = value => createHash('sha256').update(value).digest('hex')
const fail = code => { throw new Error(code) }
async function deadline(promise, timeoutMs, code) {
  let timer
  try { return await Promise.race([promise, new Promise((_, reject) => { timer = setTimeout(() => reject(new Error(code)), timeoutMs) })]) }
  finally { clearTimeout(timer) }
}

export function operatorStagingSource(entry, proof, expiresAt) {
  if (entry !== join(ROOT, 'server/worker.ts') || !/^[a-f0-9]{64}$/.test(proof) || !Number.isSafeInteger(expiresAt)) fail('RELEASE_STAGING_SOURCE_INVALID')
  // Only the default application export is imported: no Durable Object class
  // exports, migrations, account namespace, provider key or billing binding.
  return `import app from ${JSON.stringify(entry)};\nconst proof=${JSON.stringify(proof)},expiresAt=${expiresAt};\nexport default {async fetch(request,env,context){\nconst url=new URL(request.url);\nif(Date.now()>=expiresAt||request.method!=="GET"||url.search||url.hash||request.headers.get("X-WORLDIFACT-Release-Staging-Proof")!==proof||(/^\\/api(?:\\/|$)/.test(url.pathname)&&url.pathname!=="/api/health"))return new Response("Staging request denied",{status:403});\nconst headers=new Headers(request.headers);headers.delete("X-WORLDIFACT-Release-Staging-Proof");\nreturn app.fetch(new Request(request,{headers}),{ASSETS:env.ASSETS},context);\n}};\n`
}

/** startPreview/checkRelease are inert test seams; production uses pinned
 * Wrangler remote dev and the existing exact-byte HTTP release checker. */
export async function verifyOperatorReleaseStaging(env, { dist = 'dist', versionId, startPreview,
  checkRelease = checkCompatibleMccRelease, now = Date.now, startTimeoutMs = 60000, checkTimeoutMs = 360000, stopTimeoutMs = 10000 } = {}) {
  if (env.GITHUB_REPOSITORY !== 'teslaeco/WORLDIFACT' || env.GITHUB_REF !== 'refs/heads/main' || env.GITHUB_EVENT_NAME !== 'workflow_dispatch' ||
      env.GITHUB_RUN_ATTEMPT !== '1' || !/^[0-9]{4,20}$/.test(env.GITHUB_RUN_ID ?? '') || !/^[a-f0-9]{40}$/.test(env.GITHUB_SHA ?? '') ||
      /^0+$/.test(env.GITHUB_SHA) || env.OPERATOR_RELEASE_APPROVED_SHA !== env.GITHUB_SHA ||
      env.OPERATOR_RELEASE_APPROVAL !== 'PREPARE-OPERATOR-BUDGET-RELEASE' ||
      env.OPERATOR_RELEASE_INTENT !== 'OPERATOR-BUDGET-AND-OWNER-PRIVATE-LIBRARY' ||
      !UUID.test(versionId ?? '') || !/^[a-f0-9]{32}$/.test(env.CLOUDFLARE_ACCOUNT_ID ?? '') ||
      !/^[A-Za-z0-9_-]{20,256}$/.test(env.CLOUDFLARE_API_TOKEN ?? '')) fail('RELEASE_STAGING_CONTEXT_UNVERIFIED')
  for (const value of [startTimeoutMs, checkTimeoutMs, stopTimeoutMs])
    if (!Number.isSafeInteger(value) || value <= 0 || value > 360000) fail('RELEASE_STAGING_TIMEOUT_INVALID')
  if (startTimeoutMs + checkTimeoutMs + stopTimeoutMs > 480000) fail('RELEASE_STAGING_TIMEOUT_INVALID')
  const baseBytes = await readFile(join(ROOT, 'wrangler.jsonc'))
  if (hash(baseBytes) !== CONFIG_SHA) fail('RELEASE_CONFIG_CHANGED')
  const base = JSON.parse(baseBytes), sourceEntry = join(ROOT, 'server/worker.ts'), sourceWorkerSha256 = hash(await readFile(sourceEntry))
  let directory, preview, checked, healthVerified = false, previewStopped = false, startExpired = false, failure
  const controller = new AbortController(), startedAt = now(), expiresAt = startedAt + 480000
  if (!Number.isSafeInteger(startedAt) || startedAt <= 0) fail('RELEASE_STAGING_CLOCK_UNVERIFIED')
  const proof = randomBytes(32).toString('hex'), source = operatorStagingSource(sourceEntry, proof, expiresAt)
  let configSha256
  try {
    directory = await mkdtemp(join(tmpdir(), 'worldifact-release-staging-'))
    await mkdir(directory, { recursive: true, mode: 0o700 })
    const entry = join(directory, 'staging.mjs'), configPath = join(directory, 'wrangler.json')
    const config = { name: 'worldifact-release-staging-' + env.GITHUB_RUN_ID, main: entry, compatibility_date: base.compatibility_date,
      assets: { ...base.assets, directory: resolve(dist), run_worker_first: true }, observability: { enabled: false } }
    configSha256 = hash(JSON.stringify(config))
    await writeFile(entry, source, { flag: 'wx', mode: 0o600 })
    await writeFile(configPath, JSON.stringify(config), { flag: 'wx', mode: 0o600 })
    const start = startPreview ?? (async (script, options) => (await import('wrangler')).unstable_dev(script, options))
    const starting = Promise.resolve(start(entry, { config: configPath, local: false, logLevel: 'none', accountId: env.CLOUDFLARE_ACCOUNT_ID, port: 0,
      experimental: { disableDevRegistry: true, disableExperimentalWarning: true, watch: false, showInteractiveDevSession: false } }))
    void starting.then(async worker => { if (startExpired) await deadline(worker.stop(), stopTimeoutMs, 'RELEASE_STAGING_CLEANUP_UNCONFIRMED').catch(() => {}) }).catch(() => {})
    try { preview = await deadline(starting, startTimeoutMs, 'RELEASE_STAGING_START_UNCONFIRMED') }
    catch { startExpired = true; fail('RELEASE_STAGING_START_UNCONFIRMED') }
    const fetcher = async (input, init) => {
      const target = new URL(input)
      if (controller.signal.aborted || now() >= expiresAt || target.origin !== ORIGIN || target.username || target.password || target.search || target.hash ||
          init?.method !== 'GET' || /^\/api(?:\/|$)/.test(target.pathname) && target.pathname !== '/api/health') fail('RELEASE_STAGING_ROUTE_REFUSED')
      const signal = init.signal ? AbortSignal.any([init.signal, controller.signal]) : controller.signal
      const response = await preview.fetch(target.pathname, { method: 'GET', redirect: 'manual', credentials: 'omit', signal,
        headers: { 'Cache-Control': 'no-cache', 'X-WORLDIFACT-Release-Staging-Proof': proof } })
      if (target.pathname === '/api/health') {
        if (response.status !== 200 || !response.headers.get('content-type')?.includes('application/json')) fail('RELEASE_STAGING_HEALTH_UNVERIFIED')
        const raw = await response.clone().text()
        if (raw.length > 16384) fail('RELEASE_STAGING_HEALTH_UNVERIFIED')
        const value = JSON.parse(raw)
        if (value?.mode !== 'DEMO' || value.generationReady !== false) fail('RELEASE_STAGING_HEALTH_UNVERIFIED')
        healthVerified = true
      }
      return response
    }
    checked = await deadline(Promise.resolve(checkRelease({ origin: ORIGIN, versionId }, { dist: resolve(dist), fetcher, retryDelaysMs: [] })), checkTimeoutMs, 'RELEASE_STAGING_CHECK_UNCONFIRMED')
    if (!healthVerified || checked?.versionId !== versionId || checked.origin !== ORIGIN ||
        !Number.isSafeInteger(checked.verifiedAssets) || checked.verifiedAssets <= 0 || checked.verifiedAssets > 10000 ||
        !Number.isSafeInteger(checked.htmlRoutes) || checked.htmlRoutes <= 0 || now() >= expiresAt) fail('RELEASE_STAGING_CHECK_UNCONFIRMED')
  } catch (error) {
    failure = error instanceof Error && /^RELEASE_[A-Z_]+$/.test(error.message) ? error : new Error('RELEASE_STAGING_CHECK_UNCONFIRMED')
  } finally {
    controller.abort()
    if (preview) {
      try { await deadline(preview.stop(), stopTimeoutMs, 'RELEASE_STAGING_CLEANUP_UNCONFIRMED'); previewStopped = true }
      catch { failure = new Error('RELEASE_STAGING_CLEANUP_UNCONFIRMED') }
    }
    if (directory) await rm(directory, { recursive: true, force: true }).catch(() => {})
  }
  if (failure) throw failure
  if (!previewStopped || !healthVerified || !checked || now() >= expiresAt) fail('RELEASE_STAGING_CHECK_UNCONFIRMED')
  return { revision: 'worldifact-operator-release-staging-v1', verified: true, githubSha: env.GITHUB_SHA, githubRunId: env.GITHUB_RUN_ID,
    versionId, previewStopped: true, mode: 'DEMO', generationReady: false, verifiedAssets: checked.verifiedAssets, htmlRoutes: checked.htmlRoutes,
    providerCalls: 0, productionBindings: false, uploadedVersionHttpVerified: false, liveOperatorRouteVerified: false,
    verificationScope: 'remote-http-staging-of-reviewed-source-and-exact-build', sourceWorkerSha256,
    stagingWrapperSha256: hash(source), stagingConfigSha256: configSha256, completedAt: new Date(now()).toISOString() }
}
