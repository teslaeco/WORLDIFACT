/** Privileged GET-only proof before collecting the original private GPU result.
 * No provider, R2, reservation, import, settlement, or secret synchronization. */
import { lstat, mkdtemp, rm, writeFile } from 'node:fs/promises'
import { randomBytes } from 'node:crypto'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { recipientKey, sealSnapshot, selectOwnerAccount } from './read-owner-account-preview.mjs'
import { OWNER_SCOPE_SHA256 } from '../tools/owner_account_read/worker.mjs'
import { JOB_ID, ADMISSION_FINGERPRINT } from '../tools/operator_import_bridge/worker.mjs'
import { validRecoveryBudgetRead } from '../tools/general3d_recovery_budget/worker.mjs'

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')
export const RECEIPT_FILE = 'general3d-recovery-budget.json'
export const SEALED_FILE = 'general3d-recovery-budget.sealed.json'
const fail = () => { throw new Error('RECOVERY_BUDGET_UNVERIFIED') }
async function noExistingOutputs() {
  for (const name of [RECEIPT_FILE, SEALED_FILE]) {
    try { await lstat(name) } catch (error) { if (error.code === 'ENOENT') continue; throw error }
    fail()
  }
}
async function boundedJson(response) {
  if (response.status !== 200 || !response.headers.get('content-type')?.includes('application/json')) fail()
  const reader = response.body?.getReader(); if (!reader) fail()
  const chunks = []; let size = 0
  try {
    for (;;) {
      const { done, value } = await reader.read(); if (done) break
      size += value.byteLength; if (size > 196608) fail(); chunks.push(value)
    }
    return JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(Buffer.concat(chunks)))
  } finally { await reader.cancel().catch(() => {}) }
}
async function deadline(promise, milliseconds) {
  let timer
  try { return await Promise.race([promise, new Promise((_, reject) => { timer = setTimeout(() => reject(new Error('RECOVERY_READ_TIMEOUT')), milliseconds) })]) }
  finally { clearTimeout(timer) }
}

export async function main(env = process.env, { fetcher = fetch, startPreview, checkOutputs = noExistingOutputs,
  persist = async (name, value) => writeFile(name, JSON.stringify(value) + '\n', { flag: 'wx', mode: 0o600 }),
  output = value => process.stdout.write(JSON.stringify(value) + '\n'), now = Date.now, ownerHash = OWNER_SCOPE_SHA256, stopTimeoutMs = 10000 } = {}) {
  let recipient, directory, preview, snapshot, cleanupConfirmed = false, startExpired = false, phase = 'VALIDATE_CONTEXT'
  try {
    recipient = recipientKey(env.RECEIPT_PUBLIC_KEY_B64)
    if (env.GENERAL3D_RECOVERY_BUDGET_APPROVAL !== 'READ-GENERAL3D-RECOVERY-BUDGET' || env.GITHUB_REPOSITORY !== 'teslaeco/WORLDIFACT' ||
        env.GITHUB_REF !== 'refs/heads/main' || env.GITHUB_EVENT_NAME !== 'workflow_dispatch' || env.GITHUB_RUN_ATTEMPT !== '1' ||
        !/^[0-9]{4,20}$/.test(env.GITHUB_RUN_ID ?? '') || !/^[a-f0-9]{40}$/.test(env.GITHUB_SHA ?? '') || /^0+$/.test(env.GITHUB_SHA) ||
        env.REVIEWED_SHA !== env.GITHUB_SHA || !/^[a-f0-9]{32}$/.test(env.CLOUDFLARE_ACCOUNT_ID ?? '') ||
        !/^[A-Za-z0-9_-]{20,256}$/.test(env.CLOUDFLARE_API_TOKEN ?? '')) fail()
    await checkOutputs()
    phase = 'GET_SETTINGS'
    const settings = await boundedJson(await fetcher(`https://api.cloudflare.com/client/v4/accounts/${env.CLOUDFLARE_ACCOUNT_ID}/workers/scripts/worldifact/settings`, {
      method: 'GET', redirect: 'error', headers: { Authorization: 'Bearer ' + env.CLOUDFLARE_API_TOKEN, Accept: 'application/json' }, signal: AbortSignal.timeout(20000),
    }))
    if (settings?.success !== true) fail()
    const bindings = settings.result?.bindings, uid = selectOwnerAccount(bindings, ownerHash)
    const binding = bindings.find(row => row.name === 'ACCOUNT_ENTITLEMENTS'), ledger = bindings.find(row => row.name === 'ACCOUNT_LEDGER_MODE')
    if (binding?.type !== 'durable_object_namespace' || binding.class_name !== 'AccountEntitlements' ||
        !/^[a-f0-9]{32}$/.test(binding.namespace_id ?? '') || binding.environment !== undefined ||
        binding.script_name !== undefined && binding.script_name !== 'worldifact' ||
        !(ledger?.type === 'secret_text' || ledger?.type === 'plain_text' && ledger.text === 'live')) fail()
    phase = 'START_PREVIEW'
    directory = await mkdtemp(join(tmpdir(), 'worldifact-recovery-budget-'))
    const entry = join(directory, 'read.mjs'), config = join(directory, 'wrangler.json'), proof = randomBytes(32).toString('hex')
    const scope = { uid, proof, expiresAt: now() + 180000 }
    await writeFile(entry, `import { recoveryBudgetBridge } from ${JSON.stringify(join(ROOT, 'tools/general3d_recovery_budget/worker.mjs'))};\nconst scope=${JSON.stringify(scope)};\nexport default {fetch(request,env){return recoveryBudgetBridge(request,env.ACCOUNT_ENTITLEMENTS,scope)}};\n`, { flag: 'wx', mode: 0o600 })
    await writeFile(config, JSON.stringify({ name: 'worldifact-recovery-budget-' + env.GITHUB_RUN_ID, main: entry, compatibility_date: '2026-09-14',
      durable_objects: { bindings: [{ name: 'ACCOUNT_ENTITLEMENTS', class_name: 'AccountEntitlements', script_name: 'worldifact' }] }, observability: { enabled: false } }), { flag: 'wx', mode: 0o600 })
    const start = startPreview ?? (async (script, options) => (await import('wrangler')).unstable_dev(script, options))
    const starting = Promise.resolve(start(entry, { config, local: false, logLevel: 'none', accountId: env.CLOUDFLARE_ACCOUNT_ID, port: 0,
      experimental: { disableDevRegistry: true, disableExperimentalWarning: true, watch: false, showInteractiveDevSession: false } }))
    void starting.then(async worker => { if (startExpired) await deadline(worker.stop(), stopTimeoutMs).catch(() => {}) }).catch(() => {})
    try { preview = await deadline(starting, 60000) } catch (error) { startExpired = true; throw error }
    phase = 'GET_AUTHORITATIVE_BUDGET'
    snapshot = await deadline((async () => boundedJson(await preview.fetch('/budget', { method: 'GET', headers: { 'X-WORLDIFACT-Recovery-Budget-Proof': proof } })))(), 30000)
    if (!validRecoveryBudgetRead(snapshot, ownerHash, now())) fail()
    phase = 'BUDGET_READ_VERIFIED'
  } catch { /* Private diagnostics remain encrypted, never interpolated in logs. */ }
  finally {
    if (preview) {
      try { await deadline(preview.stop(), stopTimeoutMs); cleanupConfirmed = true } catch { phase = 'STOP_PREVIEW' }
    }
    if (directory) await rm(directory, { recursive: true, force: true }).catch(() => {})
  }
  try {
    if (!recipient) fail()
    const verified = cleanupConfirmed && validRecoveryBudgetRead(snapshot, ownerHash, now())
    await persist(SEALED_FILE, sealSnapshot({ revision: 'general3d-recovery-budget-evidence-v1', verified, phase, cleanupConfirmed,
      snapshot: snapshot ?? null, githubRunId: env.GITHUB_RUN_ID, githubSha: env.GITHUB_SHA }, recipient))
    if (verified && validRecoveryBudgetRead(snapshot, ownerHash, now())) {
      await persist(RECEIPT_FILE, { revision: 'general3d-recovery-budget-v1', verified: true, readOnly: true, cleanupConfirmed: true,
        jobId: JOB_ID, ownerScopeSha256: ownerHash, admissionFingerprint: ADMISSION_FINGERPRINT, reservedCents: 2000, readAt: snapshot.readAt,
        githubRunId: env.GITHUB_RUN_ID, githubSha: env.GITHUB_SHA, githubRepository: env.GITHUB_REPOSITORY, githubRef: env.GITHUB_REF })
      output({ verified: true, encrypted: true, cleanupConfirmed: true, readOnly: true }); return 0
    }
    output({ verified: false, encrypted: true, cleanupConfirmed, readOnly: true }); return 1
  } catch { output({ verified: false, encrypted: false, cleanupConfirmed, readOnly: true }); return 1 }
}
if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.umask(0o077)
  if (process.argv.length !== 2) { console.error('RECOVERY_BUDGET_ARGUMENTS_INVALID'); process.exitCode = 1 }
  else process.exitCode = await main()
}
