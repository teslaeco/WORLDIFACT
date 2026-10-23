/** Register the fixed, reviewed owner result through a temporary private bridge.
 * One import POST; an uncertain acknowledgement permits only a status GET.
 * No generation, budget reservation, Worker publication, or plaintext artifact.
 */
import { randomBytes } from 'node:crypto'
import { lstat, mkdtemp, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { recipientKey, sealSnapshot, selectOwnerAccount } from './read-owner-account-preview.mjs'
import { OWNER_SCOPE_SHA256 } from '../tools/owner_account_read/worker.mjs'
import { JOB_ID, validImportEnvelope } from '../tools/native_text_import_bridge/worker.mjs'

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')
export const SEALED_FILE = 'native-text-import-snapshot.sealed.json'
const SHA = /^[a-f0-9]{40}$/
const HASH = /^[a-f0-9]{64}$/
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value)
const fail = () => { throw new Error('OPERATOR_IMPORT_UNVERIFIED') }

async function assertNoPriorOutput() {
  try { await lstat(SEALED_FILE) }
  catch (error) { if (error.code === 'ENOENT') return; throw error }
  fail()
}

function validContext(env) {
  return env.OPERATOR_IMPORT_CONFIRMATION === 'IMPORT-VERIFIED-OWNER-MODEL' &&
    env.GITHUB_REPOSITORY === 'teslaeco/WORLDIFACT' && env.GITHUB_REF === 'refs/heads/main' &&
    env.GITHUB_EVENT_NAME === 'workflow_dispatch' && env.GITHUB_RUN_ATTEMPT === '1' &&
    typeof env.GITHUB_RUN_ID === 'string' && /^[0-9]{4,20}$/.test(env.GITHUB_RUN_ID) &&
    typeof env.GITHUB_SHA === 'string' && env.GITHUB_SHA.length === 40 && SHA.test(env.GITHUB_SHA) && env.GITHUB_SHA !== '0'.repeat(40) &&
    env.OPERATOR_IMPORT_APPROVED_SHA === env.GITHUB_SHA &&
    typeof env.OPERATOR_IMPORT_RESULT_SHA256 === 'string' && env.OPERATOR_IMPORT_RESULT_SHA256.length === 64 &&
    HASH.test(env.OPERATOR_IMPORT_RESULT_SHA256) && env.OPERATOR_IMPORT_RESULT_SHA256 !== '0'.repeat(64) &&
    typeof env.CLOUDFLARE_ACCOUNT_ID === 'string' && env.CLOUDFLARE_ACCOUNT_ID.length === 32 && /^[a-f0-9]{32}$/.test(env.CLOUDFLARE_ACCOUNT_ID) &&
    typeof env.CLOUDFLARE_API_TOKEN === 'string' && /^[A-Za-z0-9_-]{20,256}$/.test(env.CLOUDFLARE_API_TOKEN) &&
    !env.CLOUDFLARE_API_TOKEN.includes('\n')
}

async function boundedJson(response, limit = 196608) {
  if (![200, 201, 400, 403, 404, 405, 409, 429, 500, 502, 503].includes(response.status) || response.redirected ||
      !/^application\/json(?:\s*;|$)/i.test(response.headers.get('content-type') ?? '')) fail()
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
  try { return await Promise.race([promise, new Promise((_, reject) => { timer = setTimeout(() => reject(new Error('OPERATOR_IMPORT_TIMEOUT')), milliseconds) })]) }
  finally { clearTimeout(timer) }
}

export async function main(env = process.env, { fetcher = fetch, startPreview, checkOutputs = assertNoPriorOutput,
  persist = async (name, value) => writeFile(name, JSON.stringify(value) + '\n', { flag: 'wx', mode: 0o600 }),
  output = value => process.stdout.write(JSON.stringify(value) + '\n'), now = Date.now,
  ownerHash = OWNER_SCOPE_SHA256, stopTimeoutMs = 10000 } = {}) {
  let recipient, directory, preview, bridge, responseStatus, cleanupConfirmed = false, startExpired = false
  let phase = 'VALIDATE_CONTEXT', postAttempted = false, reconciledByStatus = false
  try {
    recipient = recipientKey(env.RECEIPT_PUBLIC_KEY_B64)
    if (!validContext(env)) fail()
    await checkOutputs()
    phase = 'GET_SETTINGS'
    const settings = await boundedJson(await fetcher(`https://api.cloudflare.com/client/v4/accounts/${env.CLOUDFLARE_ACCOUNT_ID}/workers/scripts/worldifact/settings`, {
      method: 'GET', redirect: 'error', credentials: 'omit',
      headers: { Authorization: 'Bearer ' + env.CLOUDFLARE_API_TOKEN, Accept: 'application/json' }, signal: AbortSignal.timeout(20000),
    }), 131072)
    if (settings.status !== 200 || !object(settings.body) || settings.body.success !== true || !object(settings.body.result)) fail()
    phase = 'OWNER_BINDING'
    const bindings = settings.body.result.bindings, uid = selectOwnerAccount(bindings, ownerHash)
    const binding = bindings.find(row => row.name === 'ACCOUNT_ENTITLEMENTS'), ledger = bindings.find(row => row.name === 'ACCOUNT_LEDGER_MODE')
    // Secret metadata proves presence only. The bridge's authoritative live
    // account read must pass before the fixed import can be attempted.
    if (binding?.type !== 'durable_object_namespace' || binding.class_name !== 'AccountEntitlements' ||
        !/^[a-f0-9]{32}$/.test(binding.namespace_id ?? '') ||
        binding.script_name !== undefined && binding.script_name !== 'worldifact' || binding.environment !== undefined ||
        !(ledger?.type === 'secret_text' || ledger?.type === 'plain_text' && ledger.text === 'live')) fail()
    phase = 'START_PREVIEW'
    const proof = randomBytes(32).toString('hex')
    directory = await mkdtemp(join(tmpdir(), 'worldifact-operator-import-'))
    const entry = join(directory, 'bridge.mjs'), config = join(directory, 'wrangler.json')
    const scope = { uid, proof, expiresAt: now() + 180000, expectedResultSha256: env.OPERATOR_IMPORT_RESULT_SHA256 }
    const source = `import { operatorImportBridge } from ${JSON.stringify(join(ROOT, 'tools/native_text_import_bridge/worker.mjs'))};\nconst scope=${JSON.stringify(scope)};\nexport default {fetch(request,env){return operatorImportBridge(request,env.ACCOUNT_ENTITLEMENTS,scope)}};\n`
    await writeFile(entry, source, { flag: 'wx', mode: 0o600 })
    await writeFile(config, JSON.stringify({ name: 'worldifact-operator-import-' + env.GITHUB_RUN_ID, main: entry, compatibility_date: '2026-09-14',
      durable_objects: { bindings: [{ name: 'ACCOUNT_ENTITLEMENTS', class_name: 'AccountEntitlements', script_name: 'worldifact' }] }, observability: { enabled: false } }),
    { flag: 'wx', mode: 0o600 })
    const start = startPreview ?? (async (script, options) => (await import('wrangler')).unstable_dev(script, options))
    const starting = Promise.resolve(start(entry, { config, local: false, logLevel: 'none', accountId: env.CLOUDFLARE_ACCOUNT_ID, port: 0,
      experimental: { disableDevRegistry: true, disableExperimentalWarning: true, watch: false, showInteractiveDevSession: false } }))
    void starting.then(async worker => { if (startExpired) await deadline(worker.stop(), stopTimeoutMs).catch(() => {}) }).catch(() => {})
    try { preview = await deadline(starting, 60000) } catch (error) { startExpired = true; throw error }
    const headers = { 'X-WORLDIFACT-Operator-Import-Proof': proof }
    const readBridge = (path, method, timeout) => deadline((async () => boundedJson(await preview.fetch(path,
      { method, headers, redirect: 'error', signal: AbortSignal.timeout(timeout) })))(), timeout)
    phase = 'IMPORT_ONCE'; postAttempted = true
    try {
      const reply = await readBridge('/import', 'POST', 130000)
      bridge = reply.body; responseStatus = reply.status
      phase = 'VALIDATE_IMPORT'
    } catch {
      // The original import may have committed. Read the same fixed job once;
      // never repeat POST or create a replacement job after acknowledgement loss.
      phase = 'POST_ACK_UNCONFIRMED'
      try {
        const reply = await readBridge('/status', 'GET', 20000)
        bridge = reply.body; responseStatus = reply.status; reconciledByStatus = true
      } catch { /* Preserve uncertainty in encrypted evidence. */ }
    }
  } catch { /* Fixed diagnostics only; raw exceptions must never reach logs. */ }
  finally {
    if (preview) {
      try { await deadline(preview.stop(), stopTimeoutMs); cleanupConfirmed = true }
      catch { phase = 'STOP_PREVIEW' }
    }
    if (directory) await rm(directory, { recursive: true, force: true }).catch(() => {})
  }
  try {
    if (!recipient) fail()
    const verified = cleanupConfirmed && responseStatus === 200 &&
      validImportEnvelope(bridge, env.OPERATOR_IMPORT_RESULT_SHA256, ownerHash, now())
    await persist(SEALED_FILE, sealSnapshot({ revision: 'worldifact-native-text-import-evidence-v1', verified, phase,
      cleanupConfirmed, postAttempted, reconciledByStatus, responseStatus: responseStatus ?? null, jobId: JOB_ID,
      expectedResultSha256: env.OPERATOR_IMPORT_RESULT_SHA256 ?? null, bridge: bridge ?? null,
      githubRunId: env.GITHUB_RUN_ID, githubSha: env.GITHUB_SHA }, recipient))
    const confirmed = verified && validImportEnvelope(bridge, env.OPERATOR_IMPORT_RESULT_SHA256, ownerHash, now())
    output({ verified: confirmed, encrypted: true, cleanupConfirmed }); return confirmed ? 0 : 1
  } catch { output({ verified: false, encrypted: false, cleanupConfirmed }); return 1 }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.umask(0o077)
  main().then(code => { process.exitCode = code }).catch(() => { process.stdout.write('{"verified":false,"encrypted":false,"cleanupConfirmed":false}\n'); process.exitCode = 1 })
}
