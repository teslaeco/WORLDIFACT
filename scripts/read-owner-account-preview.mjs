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
// Existing account selectors declared by EntitlementEnv/AdminEnv. These names
// identify a pinned account only; no old grant is renewed or used for spending.
const SELECTORS = ['WORLDIFACT_ASTRA_PROJECT_BUDGET', 'WORLDIFACT_ADMIN_ALLOCATION', 'WORLDIFACT_ASTRA_SUPPORT_ONCE',
  'WORLDIFACT_ASTRA_SUPPLEMENTAL_GRANT', 'WORLDIFACT_ASTRA_REPAIRED_MCC_GRANT', 'WORLDIFACT_OVERNIGHT_TEST_BUDGET']
const EMAIL_SELECTORS = new Set(['WORLDIFACT_ASTRA_SUPPORT_ONCE', 'WORLDIFACT_ASTRA_SUPPLEMENTAL_GRANT', 'WORLDIFACT_ASTRA_REPAIRED_MCC_GRANT'])
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value)
const fail = code => { throw new Error(code) }
const PUBLIC_FAILURE_PHASES = new Set(['VALIDATE_CONTEXT', 'GET_SETTINGS', 'OWNER_BINDING', 'OWNER_IDENTITY', 'ACCOUNT_BINDING', 'LEDGER_MODE', 'START_PREVIEW', 'READ_ACCOUNT', 'STOP_PREVIEW'])
function publicStatus(value) {
  process.stdout.write(JSON.stringify(value) + '\n')
  if (PUBLIC_FAILURE_PHASES.has(value.failurePhase)) {
    process.stdout.write('::error title=Private owner account read::OWNER_ACCOUNT_READ_FAILED_' + value.failurePhase + '\n')
  }
}

export function selectOwnerAccount(bindings, ownerHash = OWNER_SCOPE_SHA256) {
  if (!Array.isArray(bindings) || bindings.length > 100 || new Set(bindings.map(row => row?.name)).size !== bindings.length) fail('OWNER_IDENTITY_UNAVAILABLE')
  const accounts = new Set()
  for (const binding of bindings.filter(row => SELECTORS.includes(row?.name))) {
    // Settings never expose secret_text values. Do not pretend a secret name
    // supplies an account ID. Cloudflare JSON bindings use the documented `json`
    // field (also emitted by the pinned Wrangler implementation).
    if (binding.type !== 'plain_text' && binding.type !== 'json') continue
    const raw = binding.type === 'plain_text' ? binding.text : binding.json
    let value
    try {
      if (typeof raw === 'string') {
        if (raw.length > 4096) fail('OWNER_IDENTITY_UNAVAILABLE')
        if (raw.trim() === '') continue
        value = JSON.parse(raw)
      } else if (binding.type === 'json' && object(raw) && JSON.stringify(raw).length <= 4096) value = raw
      else fail('OWNER_IDENTITY_UNAVAILABLE')
    } catch { fail('OWNER_IDENTITY_UNAVAILABLE') }
    if (!object(value)) fail('OWNER_IDENTITY_UNAVAILABLE')
    if (!Object.hasOwn(value, 'accountId') && EMAIL_SELECTORS.has(binding.name) && typeof value.accountEmail === 'string' &&
        value.accountEmail.length <= 254 && /^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9.-]+\.[a-z]{2,63}$/i.test(value.accountEmail)) continue
    if (typeof value.accountId !== 'string' || !UUID.test(value.accountId.toLowerCase()) || Object.hasOwn(value, 'accountEmail')) fail('OWNER_IDENTITY_UNAVAILABLE')
    accounts.add(value.accountId.toLowerCase())
  }
  if (accounts.size !== 1) fail('OWNER_IDENTITY_UNAVAILABLE')
  const uid = [...accounts][0]
  if (createHash('sha256').update(uid).digest('hex') !== ownerHash) fail('OWNER_IDENTITY_UNAVAILABLE')
  // Expired grants can identify the owner; they never authorize a new expense.
  return uid
}

/** Encrypted failure evidence only. No raw IDs, emails, settings, tokens, script
 * names or unknown strings are copied into this deliberately narrow projection. */
export function ownerBindingDiagnostics(bindings, ownerHash = OWNER_SCOPE_SHA256) {
  if (!Array.isArray(bindings) || bindings.length > 100) return { bindingsShapeValid: false }
  const selectors = bindings.filter(row => SELECTORS.includes(row?.name)).map(binding => {
    const type = ['plain_text', 'json', 'secret_text'].includes(binding.type) ? binding.type : 'other'
    let value
    try {
      const raw = type === 'plain_text' ? binding.text : type === 'json' ? binding.json : undefined
      if (typeof raw === 'string' && raw.length <= 4096 && raw.trim() !== '') value = JSON.parse(raw)
      else if (type === 'json' && object(raw) && JSON.stringify(raw).length <= 4096) value = raw
    } catch { /* A fixed shape flag is enough; never retain parser errors. */ }
    const hasAccountId = object(value) && Object.hasOwn(value, 'accountId')
    const emailOnly = object(value) && !hasAccountId && typeof value.accountEmail === 'string'
    const validId = hasAccountId && typeof value.accountId === 'string' && UUID.test(value.accountId.toLowerCase())
    const candidateSha256 = validId ? createHash('sha256').update(value.accountId.toLowerCase()).digest('hex') : null
    return { name: binding.name, type, readableObject: object(value), hasAccountId, emailOnly, candidateSha256, matchesPinnedOwner: candidateSha256 === ownerHash }
  })
  const account = bindings.find(row => row?.name === 'ACCOUNT_ENTITLEMENTS'), ledger = bindings.find(row => row?.name === 'ACCOUNT_LEDGER_MODE')
  return { bindingsShapeValid: true, namesUnique: new Set(bindings.map(row => row?.name)).size === bindings.length, selectors,
    accountBinding: { present: !!account, typeMatches: account?.type === 'durable_object_namespace', classMatches: account?.class_name === 'AccountEntitlements',
      scriptMatches: !!account && (account.script_name === undefined || account.script_name === 'worldifact') },
    ledgerMode: !ledger ? 'missing' : ledger.type === 'secret_text' ? 'secret-runtime-unverified' : ledger.type !== 'plain_text' ? 'unreadable' : ledger.text === 'live' ? 'live' : ledger.text === 'sandbox' ? 'sandbox' : 'other' }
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
  output = publicStatus, now = Date.now, ownerHash = OWNER_SCOPE_SHA256, stopTimeoutMs = 10000 } = {}) {
  let directory, preview, recipient, snapshot, bindingDiagnostics, cleanupConfirmed = false, expiredStart = false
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
    phase = 'OWNER_IDENTITY'
    bindingDiagnostics = ownerBindingDiagnostics(settings.result.bindings, ownerHash)
    const uid = selectOwnerAccount(settings.result.bindings, ownerHash)
    phase = 'ACCOUNT_BINDING'
    const binding = settings.result.bindings.find(row => row.name === 'ACCOUNT_ENTITLEMENTS')
    if (binding?.type !== 'durable_object_namespace' || binding.class_name !== 'AccountEntitlements' ||
        binding.script_name !== undefined && binding.script_name !== 'worldifact') fail('ACCOUNT_BINDING_UNCONFIRMED')
    phase = 'LEDGER_MODE'
    const ledger = settings.result.bindings.find(row => row.name === 'ACCOUNT_LEDGER_MODE')
    // connect-billing.ts installs ACCOUNT_LEDGER_MODE through secret bulk. Its
    // value cannot be read from settings metadata. The read-only preview still
    // targets the fixed live account namespace; only the actual budget route
    // may later verify runtime admission mode. Never extract or guess a secret.
    if (ledger && ledger.type !== 'secret_text' && (ledger.type !== 'plain_text' || ledger.text !== 'live')) fail('ACCOUNT_BINDING_UNCONFIRMED')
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
    snapshot = { ...snapshot, readNamespace: 'account:v1', ledgerModeEvidence: bindingDiagnostics.ledgerMode, runtimeAdmissionVerified: false }
  } catch {
    snapshot = { revision: 'worldifact-owner-account-read-failure-v1', verified: false, phase, ...(bindingDiagnostics ? { bindingDiagnostics } : {}) }
  } finally {
    if (preview) {
      try { await deadline(preview.stop(), stopTimeoutMs, 'PREVIEW_STOP_UNCONFIRMED'); cleanupConfirmed = true }
      catch { snapshot = { revision: 'worldifact-owner-account-read-failure-v1', verified: false, phase: 'STOP_PREVIEW', cleanupConfirmed: false, ...(bindingDiagnostics ? { bindingDiagnostics } : {}) } }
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
    const failurePhase = PUBLIC_FAILURE_PHASES.has(snapshot?.phase) ? snapshot.phase : 'READ_ACCOUNT'
    output({ verified, encrypted: true, ...(!verified ? { failurePhase } : {}) })
    return verified ? 0 : 1
  } catch { output({ verified: false, encrypted: false }); return 1 }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().then(code => { process.exitCode = code }).catch(() => { process.stdout.write('{"verified":false,"encrypted":false}\n'); process.exitCode = 1 })
}
