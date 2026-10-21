/** Reserve the approved operator run through the existing account Durable Object.
 * This is privileged operator accounting, not a customer-authenticated generation.
 * Never invokes a provider, replays a POST, publishes a Worker, or releases holds.
 */
import { constants } from 'node:fs'
import { lstat, mkdtemp, open, rm, writeFile } from 'node:fs/promises'
import { randomBytes } from 'node:crypto'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { recipientKey, sealSnapshot, selectOwnerAccount } from './read-owner-account-preview.mjs'
import { OWNER_SCOPE_SHA256 } from '../tools/owner_account_read/worker.mjs'
import { same, validSummary, validTerms, TERM_FIELDS } from '../tools/operator_budget_bridge/worker.mjs'

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')
export const REQUEST_FILE = 'general3d-operator-budget-request.json'
export const RECEIPT_FILE = 'general3d-operator-budget-receipt.json'
export const SEALED_FILE = 'operator-budget-snapshot.sealed.json'
const CONTEXT = ['githubRepository', 'githubRef', 'githubSha', 'githubRunId']
const ENV_CONTEXT = ['GITHUB_REPOSITORY', 'GITHUB_REF', 'GITHUB_SHA', 'GITHUB_RUN_ID']
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value)
const fail = () => { throw new Error('OPERATOR_BRIDGE_UNVERIFIED') }
const exact = (value, fields) => object(value) && Object.keys(value).length === fields.length && Object.keys(value).every(key => fields.includes(key))

export function validRequest(value, env, now = Date.now(), ownerHash = OWNER_SCOPE_SHA256) {
  return exact(value, ['revision', 'terms', 'jobExpiresAt', ...CONTEXT]) && value.revision === 'general3d-operator-budget-request-v1' &&
    validTerms(value.terms, ownerHash) && Number.isSafeInteger(value.jobExpiresAt) && value.jobExpiresAt > now && value.jobExpiresAt <= now + 86400000 &&
    CONTEXT.every((key, index) => value[key] === env[ENV_CONTEXT[index]])
}

export async function readPrivateRequest(path = REQUEST_FILE) {
  const handle = await open(path, constants.O_RDONLY | constants.O_NOFOLLOW)
  try {
    const stat = await handle.stat()
    if (!stat.isFile() || stat.nlink !== 1 || (stat.mode & 0o777) !== 0o600 ||
        typeof process.getuid === 'function' && stat.uid !== process.getuid() || stat.size < 2 || stat.size > 8192) fail()
    const bytes = await handle.readFile()
    if (bytes.length !== stat.size) fail()
    return JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes))
  } finally { await handle.close() }
}

async function assertNoPriorReceipt() {
  for (const path of [RECEIPT_FILE, SEALED_FILE]) {
    try { await lstat(path) }
    catch (error) { if (error.code === 'ENOENT') continue; throw error }
    fail()
  }
}

async function boundedJson(response, limit = 196608) {
  if (![200, 400, 403, 409, 429, 503].includes(response.status) || !response.headers.get('content-type')?.includes('application/json')) fail()
  const reader = response.body?.getReader(); if (!reader) fail()
  const chunks = []; let size = 0
  try {
    for (;;) {
      const { done, value } = await reader.read(); if (done) break
      size += value.byteLength; if (size > limit) fail(); chunks.push(value)
    }
    return { status: response.status, body: JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(Buffer.concat(chunks))) }
  } finally { await reader.cancel().catch(() => {}) }
}

async function deadline(promise, milliseconds) {
  let timer
  try { return await Promise.race([promise, new Promise((_, reject) => { timer = setTimeout(() => reject(new Error('OPERATOR_BRIDGE_TIMEOUT')), milliseconds) })]) }
  finally { clearTimeout(timer) }
}

export function freshBridgeResult(value, request, now = Date.now(), ownerHash = OWNER_SCOPE_SHA256) {
  const at = Date.parse(value?.readAt), reservation = value?.reservation
  if (!object(value) || value.revision !== 'worldifact-operator-budget-bridge-v1' || value.ownerScopeSha256 !== ownerHash ||
      value.fresh !== true || value.repeated !== false || value.readOnly !== false || value.postAttempted !== true || value.phase !== 'FRESH_RESERVATION_VERIFIED' ||
      !Number.isFinite(at) || at > now || now - at >= 60000 || !validSummary(value.state, ownerHash, now) || value.state.blockReasons.length ||
      value.state.readOnly !== true || typeof value.state.canReserve !== 'boolean' || !object(reservation) ||
      !same(Object.fromEntries(TERM_FIELDS.map(key => [key, reservation[key]])), request.terms) ||
      !same(value.state.reservations.find(row => row.jobId === request.terms.jobId), reservation) ||
      reservation.at > at || now - reservation.at >= 60000 || request.jobExpiresAt <= now) return false
  return true
}

export async function main(env = process.env, { fetcher = fetch, startPreview, readRequest = readPrivateRequest, checkOutputs = assertNoPriorReceipt,
  persist = async (name, value) => writeFile(name, JSON.stringify(value) + '\n', { flag: 'wx', mode: 0o600 }),
  output = value => process.stdout.write(JSON.stringify(value) + '\n'), now = Date.now, ownerHash = OWNER_SCOPE_SHA256, stopTimeoutMs = 10000 } = {}) {
  let request, recipient, directory, preview, bridge, cleanupConfirmed = false, startExpired = false, postAcknowledged = false
  let phase = 'VALIDATE_CONTEXT'
  try {
    recipient = recipientKey(env.RECEIPT_PUBLIC_KEY_B64)
    if (env.GITHUB_REPOSITORY !== 'teslaeco/WORLDIFACT' || env.GITHUB_REF !== 'refs/heads/main' ||
        env.GITHUB_EVENT_NAME !== 'workflow_dispatch' || env.GITHUB_RUN_ATTEMPT !== '1' ||
        !/^[0-9]{4,20}$/.test(env.GITHUB_RUN_ID ?? '') || !/^[a-f0-9]{40}$/.test(env.GITHUB_SHA ?? '') || /^0+$/.test(env.GITHUB_SHA) ||
        !/^[a-f0-9]{32}$/.test(env.CLOUDFLARE_ACCOUNT_ID ?? '') || !/^[A-Za-z0-9_-]{20,256}$/.test(env.CLOUDFLARE_API_TOKEN ?? '')) fail()
    await checkOutputs()
    request = await readRequest()
    if (!validRequest(request, env, now(), ownerHash)) fail()
    phase = 'GET_SETTINGS'
    const settings = await boundedJson(await fetcher(`https://api.cloudflare.com/client/v4/accounts/${env.CLOUDFLARE_ACCOUNT_ID}/workers/scripts/worldifact/settings`, {
      method: 'GET', redirect: 'error', headers: { Authorization: 'Bearer ' + env.CLOUDFLARE_API_TOKEN, Accept: 'application/json' }, signal: AbortSignal.timeout(20000),
    }), 131072)
    if (settings.status !== 200 || !object(settings.body) || settings.body.success !== true || !object(settings.body.result)) fail()
    phase = 'OWNER_BINDING'
    const bindings = settings.body.result.bindings, uid = selectOwnerAccount(bindings, ownerHash)
    const binding = bindings.find(row => row.name === 'ACCOUNT_ENTITLEMENTS'), ledger = bindings.find(row => row.name === 'ACCOUNT_LEDGER_MODE')
    // connect-billing stores this setting as a secret. Metadata proves its
    // presence, never its value. The internal DO GET below requires actual live
    // mode and must return a verified account/run summary before any reserve.
    const readableLive = ledger?.type === 'plain_text' && ledger.text === 'live'
    const opaqueSecret = ledger?.type === 'secret_text'
    if (binding?.type !== 'durable_object_namespace' || binding.class_name !== 'AccountEntitlements' ||
        binding.script_name !== undefined && binding.script_name !== 'worldifact' || !readableLive && !opaqueSecret) fail()
    phase = 'START_PREVIEW'
    const proof = randomBytes(32).toString('hex')
    directory = await mkdtemp(join(tmpdir(), 'worldifact-operator-budget-'))
    const entry = join(directory, 'bridge.mjs'), config = join(directory, 'wrangler.json')
    const scope = { uid, proof, expiresAt: now() + 180000, terms: request.terms, jobExpiresAt: request.jobExpiresAt }
    // Private identity and proof are never Wrangler vars, logs, or artifacts.
    const source = `import { operatorBudgetBridge } from ${JSON.stringify(join(ROOT, 'tools/operator_budget_bridge/worker.mjs'))};\nconst scope=${JSON.stringify(scope)};\nexport default {fetch(request,env){return operatorBudgetBridge(request,env.ACCOUNT_ENTITLEMENTS,scope)}};\n`
    await writeFile(entry, source, { flag: 'wx', mode: 0o600 })
    await writeFile(config, JSON.stringify({ name: 'worldifact-operator-budget-' + env.GITHUB_RUN_ID, main: entry, compatibility_date: '2026-09-14',
      durable_objects: { bindings: [{ name: 'ACCOUNT_ENTITLEMENTS', class_name: 'AccountEntitlements', script_name: 'worldifact' }] }, observability: { enabled: false } }), { flag: 'wx', mode: 0o600 })
    const start = startPreview ?? (async (script, options) => (await import('wrangler')).unstable_dev(script, options))
    const starting = Promise.resolve(start(entry, { config, local: false, logLevel: 'none', accountId: env.CLOUDFLARE_ACCOUNT_ID, port: 0,
      experimental: { disableDevRegistry: true, disableExperimentalWarning: true, watch: false, showInteractiveDevSession: false } }))
    void starting.then(async worker => { if (startExpired) await deadline(worker.stop(), stopTimeoutMs).catch(() => {}) }).catch(() => {})
    try { preview = await deadline(starting, 60000) } catch (error) { startExpired = true; throw error }
    const headers = { 'X-WORLDIFACT-Operator-Budget-Proof': proof }
    phase = 'RESERVE_ONCE'
    try {
      const reply = await deadline((async () => boundedJson(await preview.fetch('/reserve', { method: 'POST', headers })))(), 45000)
      bridge = reply.body
      postAcknowledged = reply.status === 200
    } catch {
      // A dropped acknowledgement leaves the liability reserved. Reconcile once
      // by GET; even an observed reservation cannot authorize a second dispatch.
      phase = 'POST_ACK_UNCONFIRMED'
      try { bridge = (await deadline((async () => boundedJson(await preview.fetch('/status', { method: 'GET', headers })))(), 12000)).body } catch { /* Preserve unknown liability. */ }
    }
    phase = postAcknowledged ? 'VALIDATE_RESERVATION' : phase
  } catch { /* Diagnostics remain fixed strings and private encrypted data. */ }
  finally {
    if (preview) {
      try { await deadline(preview.stop(), stopTimeoutMs); cleanupConfirmed = true }
      catch { phase = 'STOP_PREVIEW' }
    }
    if (directory) await rm(directory, { recursive: true, force: true }).catch(() => {})
  }
  try {
    if (!recipient) fail()
    const verified = cleanupConfirmed && postAcknowledged && validRequest(request, env, now(), ownerHash) && freshBridgeResult(bridge, request, now(), ownerHash)
    await persist(SEALED_FILE, sealSnapshot({ revision: 'worldifact-operator-budget-evidence-v1', verified, phase, cleanupConfirmed,
      request: request ?? null, bridge: bridge ?? null, githubRunId: env.GITHUB_RUN_ID, githubSha: env.GITHUB_SHA }, recipient))
    // Recheck after encryption/persistence as well as after stopping the preview.
    if (verified && freshBridgeResult(bridge, request, now(), ownerHash)) {
      const verifiedAt = bridge.readAt, reservationAt = new Date(bridge.reservation.at).toISOString()
      await persist(RECEIPT_FILE, { revision: 'general3d-operator-dispatch-budget-v1', terms: request.terms, ownerScopeSha256: ownerHash,
        ...Object.fromEntries(CONTEXT.map(key => [key, request[key]])), jobExpiresAt: request.jobExpiresAt, reservationAt, verifiedAt,
        dispatchExpiresAt: new Date(Math.min(Date.parse(verifiedAt) + 60000, bridge.reservation.at + 60000, request.jobExpiresAt)).toISOString(),
        fundingMode: 'operator-funded', pointDebit: 0, pointHold: 0, fresh: true, repeated: false, cleanupConfirmed: true })
      output({ verified: true, encrypted: true, cleanupConfirmed: true }); return 0
    }
    output({ verified: false, encrypted: true, cleanupConfirmed }); return 1
  } catch { output({ verified: false, encrypted: false, cleanupConfirmed }); return 1 }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().then(code => { process.exitCode = code }).catch(() => { process.stdout.write('{"verified":false,"encrypted":false,"cleanupConfirmed":false}\n'); process.exitCode = 1 })
}
