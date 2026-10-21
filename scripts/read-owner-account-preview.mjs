/** Read the pinned owner's existing account through temporary remote development.
 * Credentials stay in the protected runner. Only an encrypted snapshot leaves it.
 */
import { constants, createCipheriv, createHash, createPublicKey, publicEncrypt, randomBytes } from 'node:crypto'
import { mkdtemp, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { OWNER_SCOPE_SHA256, validPoints } from '../tools/owner_account_read/worker.mjs'

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const AAD = Buffer.from('WORLDIFACT_OWNER_ACCOUNT_SNAPSHOT_V1')
const UUID = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/
const SELECTORS = ['OWNER_POINTS_GRANT', 'WORLDIFACT_OWNER_POINTS_GRANT', 'WORLDIFACT_ASTRA_PROJECT_BUDGET', 'WORLDIFACT_ADMIN_ALLOCATION']
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value)
const fail = code => { throw new Error(code) }

export function selectOwnerAccount(bindings, ownerHash = OWNER_SCOPE_SHA256) {
  if (!Array.isArray(bindings) || bindings.length > 100 || new Set(bindings.map(row => row?.name)).size !== bindings.length) fail('OWNER_IDENTITY_UNAVAILABLE')
  const accounts = new Set()
  for (const binding of bindings.filter(row => SELECTORS.includes(row?.name))) {
    if (binding.type !== 'plain_text') continue
    if (typeof binding.text !== 'string' || binding.text.length > 4096) fail('OWNER_IDENTITY_UNAVAILABLE')
    let value
    try { value = JSON.parse(binding.text) } catch { fail('OWNER_IDENTITY_UNAVAILABLE') }
    if (!object(value) || typeof value.accountId !== 'string' || !UUID.test(value.accountId)) fail('OWNER_IDENTITY_UNAVAILABLE')
    accounts.add(value.accountId)
  }
  if (accounts.size !== 1) fail('OWNER_IDENTITY_UNAVAILABLE')
  const uid = [...accounts][0]
  if (createHash('sha256').update(uid).digest('hex') !== ownerHash) fail('OWNER_IDENTITY_UNAVAILABLE')
  // Expired grants can identify the owner; they never authorize a new expense.
  return uid
}

export function recipientKey(encoded) {
  if (typeof encoded !== 'string' || encoded.length > 16384 || !/^[A-Za-z0-9+/]+={0,2}$/.test(encoded)) fail('RECIPIENT_INVALID')
  const bytes = Buffer.from(encoded, 'base64')
  if (bytes.toString('base64') !== encoded || !bytes.toString('utf8').startsWith('-----BEGIN PUBLIC KEY-----')) fail('RECIPIENT_INVALID')
  const key = createPublicKey(bytes)
  if (key.asymmetricKeyType !== 'rsa' || key.asymmetricKeyDetails.modulusLength < 3072 || key.asymmetricKeyDetails.modulusLength > 8192) fail('RECIPIENT_INVALID')
  return key
}

export function sealSnapshot(snapshot, recipient) {
  const bytes = Buffer.from(JSON.stringify(snapshot))
  if (bytes.length > 262144) fail('SNAPSHOT_TOO_LARGE')
  const key = randomBytes(32), iv = randomBytes(12)
  try {
    const cipher = createCipheriv('aes-256-gcm', key, iv); cipher.setAAD(AAD)
    const ciphertext = Buffer.concat([cipher.update(bytes), cipher.final()])
    const wrappedKey = publicEncrypt({ key: recipient, padding: constants.RSA_PKCS1_OAEP_PADDING, oaepHash: 'sha256' }, key)
    return { schema: 'worldifact-owner-account-encrypted-v1', cipher: 'AES-256-GCM', wrapping: 'RSA-OAEP-SHA256',
      aad: AAD.toString('base64'), iv: iv.toString('base64'), tag: cipher.getAuthTag().toString('base64'),
      wrappedKey: wrappedKey.toString('base64'), ciphertext: ciphertext.toString('base64') }
  } finally { key.fill(0); bytes.fill(0) }
}

async function boundedJson(response, limit = 131072) {
  if (response.status !== 200 || !response.headers.get('content-type')?.includes('application/json')) fail('READ_UNCONFIRMED')
  const reader = response.body?.getReader()
  if (!reader) fail('READ_UNCONFIRMED')
  const chunks = []; let size = 0
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      size += value.byteLength
      if (size > limit) fail('READ_UNCONFIRMED')
      chunks.push(value)
    }
    return JSON.parse(Buffer.concat(chunks).toString('utf8'))
  } finally { await reader.cancel().catch(() => {}) }
}

async function deadline(promise, milliseconds, code) {
  let timer
  try { return await Promise.race([promise, new Promise((_, reject) => { timer = setTimeout(() => reject(new Error(code)), milliseconds) })]) }
  finally { clearTimeout(timer) }
}

export async function main(env = process.env, { fetcher = fetch, startPreview, persist = async (name, value) => writeFile(name, JSON.stringify(value) + '\n', { flag: 'wx', mode: 0o600 }),
  output = value => process.stdout.write(JSON.stringify(value) + '\n'), now = Date.now, ownerHash = OWNER_SCOPE_SHA256, stopTimeoutMs = 10000 } = {}) {
  let directory, preview, recipient, snapshot, cleanupConfirmed = false, expiredStart = false
  let phase = 'VALIDATE_CONTEXT'
  try {
    recipient = recipientKey(env.RECEIPT_PUBLIC_KEY_B64)
    if (env.OWNER_ACCOUNT_READ_APPROVAL !== 'OWNER-ACCOUNT-READ-ONLY' || env.GITHUB_REPOSITORY !== 'teslaeco/WORLDIFACT' ||
        env.GITHUB_EVENT_NAME !== 'workflow_dispatch' || env.GITHUB_RUN_ATTEMPT !== '1' || !/^refs\/heads\/[A-Za-z0-9/_-]+$/.test(env.GITHUB_REF ?? '') ||
        !/^[0-9]{4,20}$/.test(env.GITHUB_RUN_ID ?? '') || !/^[a-f0-9]{40}$/.test(env.GITHUB_SHA ?? '') ||
        !/^[a-f0-9]{32}$/.test(env.CLOUDFLARE_ACCOUNT_ID ?? '') || !/^[A-Za-z0-9_-]{20,256}$/.test(env.CLOUDFLARE_API_TOKEN ?? '')) fail('READ_CONTEXT_INVALID')
    phase = 'GET_SETTINGS'
    const settings = await boundedJson(await fetcher(`https://api.cloudflare.com/client/v4/accounts/${env.CLOUDFLARE_ACCOUNT_ID}/workers/scripts/worldifact/settings`, {
      method: 'GET', redirect: 'error', headers: { Authorization: 'Bearer ' + env.CLOUDFLARE_API_TOKEN, Accept: 'application/json' }, signal: AbortSignal.timeout(20000),
    }))
    if (!object(settings) || settings.success !== true || !object(settings.result)) fail('READ_UNCONFIRMED')
    phase = 'OWNER_BINDING'
    const uid = selectOwnerAccount(settings.result.bindings, ownerHash)
    const binding = settings.result.bindings.find(row => row.name === 'ACCOUNT_ENTITLEMENTS')
    if (binding?.type !== 'durable_object_namespace' || binding.class_name !== 'AccountEntitlements' ||
        binding.script_name !== undefined && binding.script_name !== 'worldifact') fail('ACCOUNT_BINDING_UNCONFIRMED')
    const ledger = settings.result.bindings.find(row => row.name === 'ACCOUNT_LEDGER_MODE')
    if (ledger && (ledger.type !== 'plain_text' || ledger.text !== 'live')) fail('ACCOUNT_BINDING_UNCONFIRMED')
    phase = 'START_PREVIEW'
    const proof = randomBytes(32).toString('hex')
    directory = await mkdtemp(join(tmpdir(), 'worldifact-owner-read-'))
    const entry = join(directory, 'reader.mjs'), config = join(directory, 'wrangler.json')
    // Private identity and ephemeral proof never become logged Wrangler vars.
    const scope = { uid, proof, expiresAt: now() + 240000 }
    const source = `import { ownerAccountSnapshot } from ${JSON.stringify(join(ROOT, 'tools/owner_account_read/worker.mjs'))};\nconst scope=${JSON.stringify(scope)};\nexport default {fetch(request,env){return ownerAccountSnapshot(request,env.ACCOUNT_ENTITLEMENTS,scope)}};\n`
    await writeFile(entry, source, { flag: 'wx', mode: 0o600 })
    await writeFile(config, JSON.stringify({ name: 'worldifact-owner-read-' + env.GITHUB_RUN_ID, main: entry, compatibility_date: '2026-09-14',
      durable_objects: { bindings: [{ name: 'ACCOUNT_ENTITLEMENTS', class_name: 'AccountEntitlements', script_name: 'worldifact' }] }, observability: { enabled: false } }), { flag: 'wx', mode: 0o600 })
    const start = startPreview ?? (async (script, options) => (await import('wrangler')).unstable_dev(script, options))
    const starting = Promise.resolve(start(entry, { config, local: false, logLevel: 'none', accountId: env.CLOUDFLARE_ACCOUNT_ID, port: 0,
      experimental: { disableDevRegistry: true, disableExperimentalWarning: true, watch: false, showInteractiveDevSession: false } }))
    void starting.then(async worker => { if (expiredStart) await deadline(worker.stop(), stopTimeoutMs, 'PREVIEW_STOP_UNCONFIRMED').catch(() => {}) }).catch(() => {})
    try { preview = await deadline(starting, 60000, 'PREVIEW_START_UNCONFIRMED') }
    catch (error) { expiredStart = true; throw error }
    phase = 'READ_ACCOUNT'
    snapshot = await deadline((async () => boundedJson(await preview.fetch('/snapshot', {
      headers: { 'X-WORLDIFACT-Owner-Read-Proof': proof },
    }), 262144))(), 180000, 'ACCOUNT_READ_UNCONFIRMED')
    if (!object(snapshot) || snapshot.revision !== 'worldifact-owner-account-snapshot-v1' || snapshot.readOnly !== true || snapshot.ownerScopeSha256 !== ownerHash ||
        typeof snapshot.snapshotComplete !== 'boolean' || typeof snapshot.historicalLiabilitiesFullyKnown !== 'boolean' || !validPoints(snapshot.latestFunding?.customerPoints) ||
        !Number.isFinite(Date.parse(snapshot.readAt)) || Math.abs(now() - Date.parse(snapshot.readAt)) > 240000) fail('ACCOUNT_READ_UNCONFIRMED')
  } catch {
    snapshot = { revision: 'worldifact-owner-account-read-failure-v1', verified: false, phase }
  } finally {
    if (preview) {
      try { await deadline(preview.stop(), stopTimeoutMs, 'PREVIEW_STOP_UNCONFIRMED'); cleanupConfirmed = true }
      catch { snapshot = { revision: 'worldifact-owner-account-read-failure-v1', verified: false, phase: 'STOP_PREVIEW', cleanupConfirmed: false } }
    }
    if (directory) await rm(directory, { recursive: true, force: true }).catch(() => {})
  }
  const verified = cleanupConfirmed && snapshot?.revision === 'worldifact-owner-account-snapshot-v1'
  try {
    if (!recipient) throw new Error('RECIPIENT_INVALID')
    await persist('owner-account-snapshot.sealed.json', sealSnapshot({ ...snapshot, githubRunId: env.GITHUB_RUN_ID, githubSha: env.GITHUB_SHA }, recipient))
    if (verified) await persist('owner-account-read-status.json', { revision: 'worldifact-owner-account-read-status-v1', verified: true, ownerScopeSha256: ownerHash,
      snapshotComplete: snapshot.snapshotComplete, readAt: snapshot.readAt, githubRunId: env.GITHUB_RUN_ID,
      githubRepository: env.GITHUB_REPOSITORY, githubRef: env.GITHUB_REF, githubSha: env.GITHUB_SHA })
    output({ verified, encrypted: true })
    return verified ? 0 : 1
  } catch { output({ verified: false, encrypted: false }); return 1 }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().then(code => { process.exitCode = code }).catch(() => { process.stdout.write('{"verified":false,"encrypted":false}\n'); process.exitCode = 1 })
}
