/** Protected, one-attempt version upload, preview, promotion and targeted rollback.
 * Adds only the declared binding to the existing private owner-artifact bucket.
 * No provider dispatch, account reservation, new bucket or secret sync.
 */
import { spawn } from 'node:child_process'
import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { recipientKey, sealSnapshot } from './read-owner-account-preview.mjs'
import { prepareOperatorBudgetRelease, verifyOperatorBudgetPreview, inspectOperatorRelease, verifyOperatorRelease } from './prepare-operator-budget-release.mjs'

const CONFIG = '.operator-budget-release.wrangler.json'
const TRAFFIC = '.operator-budget-traffic.wrangler.json'
const RECEIPT = '.operator-budget-release.private.json'
const UPLOAD = '.operator-budget-upload.private.ndjson'
const EVIDENCE = 'operator-release-evidence'

async function runWrangler(argv, env, timeoutMs) {
  if (!Array.isArray(argv) || argv[0] !== 'wrangler') throw new Error('RELEASE_COMMAND_INVALID')
  await new Promise((resolveRun, reject) => {
    const child = spawn(process.execPath, [resolve('node_modules/wrangler/bin/wrangler.js'), ...argv.slice(1)], {
      stdio: 'ignore', env: { ...env, CI: 'true', WRANGLER_LOG: 'none', WRANGLER_WRITE_LOGS: 'false',
        WRANGLER_SEND_METRICS: 'false', WRANGLER_SEND_ERROR_REPORTS: 'false', WRANGLER_OUTPUT_FILE_PATH: resolve(UPLOAD) },
    })
    const timer = setTimeout(() => { child.kill('SIGKILL'); reject(new Error('RELEASE_COMMAND_UNCONFIRMED')) }, timeoutMs)
    child.once('error', () => { clearTimeout(timer); reject(new Error('RELEASE_COMMAND_UNCONFIRMED')) })
    child.once('close', code => { clearTimeout(timer); if (code === 0) resolveRun(); else reject(new Error('RELEASE_COMMAND_UNCONFIRMED')) })
  })
}

export async function executeOperatorBudgetRelease(env, {
  prepare = prepareOperatorBudgetRelease, verifyPreview = verifyOperatorBudgetPreview,
  inspect = inspectOperatorRelease, verifyRelease = verifyOperatorRelease, run = runWrangler,
  read = readFile, write = writeFile, makeDirectory = mkdir, keyFor = recipientKey, seal = sealSnapshot,
  now = Date.now,
  output = value => console.log(JSON.stringify(value)),
} = {}) {
  let phase = 'VALIDATE_CONTEXT', recipient, receipt, preview, uploadOutput, currentInspection, promotionAttempted = false, rollbackAttempted = false
  let evidenceNumber = 0, evidenceComplete = true, rollbackVerified = false, productionUnchanged = null
  const save = async value => {
    if (!recipient) throw new Error('RELEASE_RECIPIENT_UNVERIFIED')
    await makeDirectory(EVIDENCE, { recursive: true, mode: 0o700 })
    await write(join(EVIDENCE, String(++evidenceNumber).padStart(2, '0') + '-' + phase.toLowerCase() + '.sealed.json'),
      JSON.stringify(seal({ revision: 'worldifact-operator-release-evidence-v1', phase,
        githubSha: env.GITHUB_SHA, githubRunId: env.GITHUB_RUN_ID, ...value }, recipient)) + '\n', { flag: 'wx', mode: 0o600 })
  }
  try {
    if (env.OPERATOR_RELEASE_CONFIRMATION !== 'DEPLOY-OPERATOR-BUDGET') throw new Error('RELEASE_CONTEXT_UNVERIFIED')
    recipient = keyFor(env.RECEIPT_PUBLIC_KEY_B64)
    phase = 'PREPARE_ROLLBACK'
    const prepared = await prepare(await read('wrangler.jsonc'), env)
    receipt = prepared.receipt
    await write(CONFIG, JSON.stringify(prepared.config, null, 2) + '\n', { flag: 'wx', mode: 0o600 })
    await write(TRAFFIC, JSON.stringify(prepared.trafficConfig, null, 2) + '\n', { flag: 'wx', mode: 0o600 })
    await write(RECEIPT, JSON.stringify(receipt, null, 2) + '\n', { flag: 'wx', mode: 0o600 })
    await save({ receipt, productionUnchanged: true, promotionAttempted: false })
    phase = 'UPLOAD_VERSION'
    await run(receipt.uploadArgv, env, 12 * 60 * 1000)
    uploadOutput = await read(UPLOAD, 'utf8')
    if (typeof uploadOutput !== 'string' || uploadOutput.length > 262144) throw new Error('RELEASE_UPLOAD_UNVERIFIED')
    // Retain the acknowledgement privately before interpreting it. A preview
    // failure must not erase the only identity of the uploaded version.
    await save({ receipt, uploadOutput, promotionAttempted: false })
    phase = 'VERIFY_PREVIEW'
    preview = await verifyPreview(uploadOutput, receipt, env)
    await save({ receipt, preview, productionUnchanged: true })
    // The full preview verification ends with a fresh deployment/settings/
    // deployment sandwich. Persist the immutable intent before the sole call.
    phase = 'PROMOTE_VERSION'
    await save({ receipt, preview, promotionAttempted: true, rollbackAttempted: false })
    const current = await inspect(receipt, env)
    if (current.versionId !== receipt.previous.versionId || !current.settingsUnchanged ||
        current.ownerLibraryBindingPresent !== receipt.previousLibraryBinding) throw new Error('RELEASE_PRODUCTION_CHANGED')
    // Reconciliation intentionally permits expired receipts; new promotion does
    // not. Check after all asynchronous reads and immediately before the write.
    const admittedAt = now()
    if (!Number.isSafeInteger(admittedAt) || admittedAt < receipt.preparedAt || admittedAt >= receipt.expiresAt)
      throw new Error('RELEASE_RECEIPT_EXPIRED')
    promotionAttempted = true
    await run(preview.promoteArgv, env, 3 * 60 * 1000)
    phase = 'VERIFY_PRODUCTION'
    const verification = await verifyRelease(receipt, preview.versionId, env)
    await save({ receipt, preview, verification, promotionAttempted: true, rollbackAttempted: false })
    output({ verified: true, phase, versionId: verification.versionId, deploymentId: verification.deploymentId,
      providerCalls: 0, customerRecordsChanged: false, encryptedEvidence: true })
    return 0
  } catch (error) {
    const failedPhase = phase
    // Only fixed failure codes may leave this process; never log provider
    // responses, URLs, arbitrary exception messages or private CLI output.
    const reason = /^RELEASE_[A-Z_]{1,80}$/.test(error?.message ?? '') ? error.message : 'RELEASE_STEP_UNCONFIRMED'
    if (receipt) {
      try {
        phase = 'RECONCILE_PRODUCTION'
        const current = await inspect(receipt, env)
        currentInspection = current
        productionUnchanged = current.versionId === receipt.previous.versionId && current.settingsUnchanged && current.ownerLibraryBindingPresent === receipt.previousLibraryBinding
        if (promotionAttempted && preview && current.versionId === preview.versionId && current.settingsUnchanged && current.ownerLibraryBindingPresent === true) {
          phase = 'ROLLBACK_VERSION'
          try { await save({ receipt, preview, failedPhase, rollbackAttempted: true }) } catch { evidenceComplete = false }
          rollbackAttempted = true
          // Recheck after evidence persistence. Never overwrite an unrelated
          // deployment or replay an ambiguous promotion.
          const beforeRollback = await inspect(receipt, env)
          if (beforeRollback.versionId !== preview.versionId || !beforeRollback.settingsUnchanged || beforeRollback.ownerLibraryBindingPresent !== true) throw new Error('ROLLBACK_TARGET_CHANGED')
          // A timeout can lose the acknowledgement after traffic changed.
          // Reconcile the same rollback with GET-only verification, never retry.
          try { await run(preview.rollbackArgv, env, 3 * 60 * 1000) } catch { /* read-only verification below */ }
          phase = 'VERIFY_ROLLBACK'
          await verifyRelease(receipt, receipt.previous.versionId, env, { rollback: true })
          rollbackVerified = true; productionUnchanged = true
        }
      } catch { productionUnchanged = null }
    }
    phase = 'RELEASE_FAILED'
    try { await save({ receipt, preview, currentInspection, failedPhase, reason, promotionAttempted, rollbackAttempted, rollbackVerified, productionUnchanged, evidenceComplete }) }
    catch { evidenceComplete = false }
    output({ verified: false, phase: failedPhase, reason, promotionAttempted, rollbackAttempted, rollbackVerified,
      productionUnchanged, encryptedEvidence: evidenceComplete && !!recipient, providerCalls: 0, customerRecordsChanged: false })
    return 1
  }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.umask(0o077)
  if (process.argv.length !== 2) { console.error('OPERATOR_RELEASE_ARGUMENTS_INVALID'); process.exitCode = 1 }
  else process.exitCode = await executeOperatorBudgetRelease(process.env)
}
