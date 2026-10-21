import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'
import { executeOperatorBudgetRelease } from '../scripts/execute-operator-budget-release.mjs'

const previous = '00000002-0000-4000-8000-000000000000'
const candidate = '00000003-0000-4000-8000-000000000000'
const unrelated = '00000004-0000-4000-8000-000000000000'
const env = { OPERATOR_RELEASE_CONFIRMATION: 'DEPLOY-OPERATOR-BUDGET', RECEIPT_PUBLIC_KEY_B64: 'synthetic-public-key', GITHUB_SHA: 'f'.repeat(40), GITHUB_RUN_ID: '12345678' }
const traffic = id => ['wrangler', 'versions', 'deploy', id + '@100%', '--config', '.operator-budget-traffic.wrangler.json', '--yes']
const NOW = Date.parse('2026-10-21T10:00:00Z')
const receipt = { previous: { versionId: previous }, previousLibraryBinding: false, preparedAt: NOW - 1000, expiresAt: NOW + 1800000, uploadArgv: ['wrangler', 'versions', 'upload', '--keep-vars'] }
const preview = { versionId: candidate, promoteArgv: traffic(candidate), rollbackArgv: traffic(previous) }
function fixture({ failedCommand, failedPreview, failedProduction, inspections, failedWrite, failedRollback, rollbackAckLost, expireBeforePromotion } = {}) {
  const calls = [], writes = [], outputs = [], evidence = []; let reads = 0
  const dependencies = {
    now: () => expireBeforePromotion ? receipt.expiresAt : NOW,
    keyFor(value) { assert.equal(value, env.RECEIPT_PUBLIC_KEY_B64); return 'synthetic-recipient' },
    seal(value, key) { assert.equal(key, 'synthetic-recipient'); evidence.push(value); return { ciphertext: 'encrypted-synthetic-evidence' } },
    async makeDirectory() {},
    async read(path) { calls.push(['read', path]); return path === 'wrangler.jsonc' ? '{}' : 'synthetic-upload-receipt' },
    async write(path, value, options) {
      writes.push({ path, value, options }); calls.push(['write', path])
      assert.equal(options.flag, 'wx'); assert.equal(options.mode, 0o600)
      if (failedWrite?.(path)) throw new Error('private storage failure')
    },
    async prepare() { calls.push(['prepare']); return { config: { name: 'worldifact' }, trafficConfig: { name: 'worldifact' }, receipt } },
    async run(argv) {
      const kind = argv[2] === 'upload' ? 'upload' : argv[3] === candidate + '@100%' ? 'promote' : 'rollback'
      calls.push(['run', kind, argv])
      if (kind === failedCommand || kind === 'rollback' && (failedRollback || rollbackAckLost)) throw new Error('private ambiguous CLI failure')
    },
    async verifyPreview() { calls.push(['preview']); if (failedPreview) throw new Error('preview unavailable'); return preview },
    async inspect() {
      calls.push(['inspect']); const result = inspections?.[reads++]
      if (result instanceof Error) throw result
      return { versionId: result ?? previous, settingsUnchanged: true, ownerLibraryBindingPresent: result === candidate }
    },
    async verifyRelease(saved, version, suppliedEnv, options) {
      assert.equal(saved, receipt); assert.equal(suppliedEnv, env)
      calls.push(['verify', version, options])
      if (version === candidate && failedProduction) throw new Error('production health failed')
      if (version === previous && failedRollback) throw new Error('rollback is not confirmed')
      return { verified: true, versionId: version, deploymentId: 'verified-deployment' }
    },
    output(value) { outputs.push(value) },
  }
  return { dependencies, calls, writes, outputs, evidence, commands: () => calls.filter(call => call[0] === 'run').map(call => call[1]) }
}

test('release persists rollback before uploading and verifies preview before the single promotion', async () => {
  const f = fixture()
  assert.equal(await executeOperatorBudgetRelease(env, f.dependencies), 0)
  assert.deepEqual(f.commands(), ['upload', 'promote'])
  assert.ok(f.calls.findIndex(call => call[0] === 'write' && call[1] === '.operator-budget-release.private.json') < f.calls.findIndex(call => call[0] === 'run'))
  assert.ok(f.calls.findIndex(call => call[0] === 'preview') < f.calls.findIndex(call => call[1] === 'promote'))
  assert.equal(f.evidence.find(row => row.phase === 'UPLOAD_VERSION').uploadOutput, 'synthetic-upload-receipt')
  assert.equal(f.outputs[0].verified, true)
  assert.equal(f.outputs[0].providerCalls, 0)
  assert.equal(f.evidence.at(-1).verification.versionId, candidate)
  assert.ok(f.writes.filter(row => row.path.endsWith('.sealed.json')).every(row => !row.value.includes('versionId')))
})
test('bad confirmation or unavailable immutable checkpoint cannot upload any version', async () => {
  const invalid = fixture()
  assert.equal(await executeOperatorBudgetRelease({ ...env, OPERATOR_RELEASE_CONFIRMATION: 'wrong' }, invalid.dependencies), 1)
  assert.deepEqual(invalid.commands(), [])
  assert.equal(invalid.calls.some(call => call[0] === 'prepare'), false)
  for (const target of ['.operator-budget-release.private.json', 'operator-release-evidence/01-prepare_rollback.sealed.json']) {
    const failed = fixture({ failedWrite: path => path === target })
    assert.equal(await executeOperatorBudgetRelease(env, failed.dependencies), 1)
    assert.deepEqual(failed.commands(), [])
  }
})
test('failed upload or preview never promotes or changes production traffic', async () => {
  for (const options of [{ failedCommand: 'upload' }, { failedPreview: true }]) {
    const f = fixture(options)
    assert.equal(await executeOperatorBudgetRelease(env, f.dependencies), 1)
    assert.deepEqual(f.commands(), ['upload'])
    assert.equal(f.outputs[0].promotionAttempted, false)
    assert.equal(f.outputs[0].productionUnchanged, true)
    assert.equal(f.outputs[0].reason, 'RELEASE_STEP_UNCONFIRMED')
    assert.equal(f.evidence.at(-1).currentInspection.versionId, previous)
  }
})
test('fixed preview failure codes survive reconciliation without exposing arbitrary exception text', async () => {
  const f = fixture()
  f.dependencies.verifyPreview = async () => { throw new Error('RELEASE_PRODUCTION_CHANGED') }
  assert.equal(await executeOperatorBudgetRelease(env, f.dependencies), 1)
  assert.equal(f.outputs[0].reason, 'RELEASE_PRODUCTION_CHANGED')
  assert.equal(f.evidence.at(-1).reason, 'RELEASE_PRODUCTION_CHANGED')
  assert.equal(f.evidence.find(row => row.phase === 'UPLOAD_VERSION').uploadOutput, 'synthetic-upload-receipt')
  const privateError = fixture()
  privateError.dependencies.verifyPreview = async () => { throw new Error('RELEASE_PRODUCTION_CHANGED private URL token') }
  assert.equal(await executeOperatorBudgetRelease(env, privateError.dependencies), 1)
  assert.equal(privateError.outputs[0].reason, 'RELEASE_STEP_UNCONFIRMED')
  assert.ok(!JSON.stringify(privateError.evidence).includes('private URL token'))
})
test('changed production immediately before promotion blocks every traffic write', async () => {
  const f = fixture({ inspections: [unrelated, unrelated] })
  assert.equal(await executeOperatorBudgetRelease(env, f.dependencies), 1)
  assert.deepEqual(f.commands(), ['upload'])
  assert.equal(f.outputs[0].promotionAttempted, false)
  const expired = fixture({ expireBeforePromotion: true })
  assert.equal(await executeOperatorBudgetRelease(env, expired.dependencies), 1)
  assert.deepEqual(expired.commands(), ['upload'])
  assert.equal(expired.outputs[0].promotionAttempted, false)
})
test('ambiguous promotion reconciles once and rolls back only the exact active candidate', async () => {
  const f = fixture({ failedCommand: 'promote', inspections: [previous, candidate, candidate] })
  assert.equal(await executeOperatorBudgetRelease(env, f.dependencies), 1)
  assert.deepEqual(f.commands(), ['upload', 'promote', 'rollback'])
  assert.equal(f.outputs[0].rollbackVerified, true)
  assert.deepEqual(f.calls.find(call => call[0] === 'verify').slice(1), [previous, { rollback: true }])
  const unchanged = fixture({ failedCommand: 'promote', inspections: [previous, previous] })
  assert.equal(await executeOperatorBudgetRelease(env, unchanged.dependencies), 1)
  assert.deepEqual(unchanged.commands(), ['upload', 'promote'])
  assert.equal(unchanged.outputs[0].productionUnchanged, true)
})
test('failed production verification triggers exactly one prepared rollback and verifies it', async () => {
  const f = fixture({ failedProduction: true, inspections: [previous, candidate, candidate] })
  assert.equal(await executeOperatorBudgetRelease(env, f.dependencies), 1)
  assert.deepEqual(f.commands(), ['upload', 'promote', 'rollback'])
  assert.equal(f.outputs[0].rollbackVerified, true)
  assert.deepEqual(f.calls.filter(call => call[0] === 'verify').map(call => call[1]), [candidate, previous])
})
test('unrelated or unknown current deployment cannot be overwritten by rollback', async () => {
  for (const inspections of [[previous, unrelated], [previous, new Error('private metadata error')], [previous, candidate, unrelated]]) {
    const f = fixture({ failedProduction: true, inspections })
    assert.equal(await executeOperatorBudgetRelease(env, f.dependencies), 1)
    assert.deepEqual(f.commands(), ['upload', 'promote'])
    assert.equal(f.outputs[0].rollbackVerified, false)
  }
})
test('failed rollback is unresolved and never retried, even after lost acknowledgement', async () => {
  const f = fixture({ failedProduction: true, inspections: [previous, candidate, candidate], failedRollback: true })
  assert.equal(await executeOperatorBudgetRelease(env, f.dependencies), 1)
  assert.deepEqual(f.commands(), ['upload', 'promote', 'rollback'])
  assert.equal(f.outputs[0].rollbackVerified, false)
  assert.equal(f.outputs[0].productionUnchanged, null)
  assert.ok(!JSON.stringify(f.outputs).includes('private'))
  const confirmed = fixture({ failedProduction: true, inspections: [previous, candidate, candidate], rollbackAckLost: true })
  assert.equal(await executeOperatorBudgetRelease(env, confirmed.dependencies), 1)
  assert.deepEqual(confirmed.commands(), ['upload', 'promote', 'rollback'])
  assert.equal(confirmed.outputs[0].rollbackVerified, true)
  assert.equal(confirmed.outputs[0].productionUnchanged, true)
})
test('manual workflow gates exact main CI before credentials and uploads only encrypted evidence', async () => {
  const workflow = await readFile(new URL('../.github/workflows/general3d-operator-release.yml', import.meta.url), 'utf8')
  assert.match(workflow, /on:\n  workflow_dispatch:/)
  assert.doesNotMatch(workflow, /\n  (?:push|schedule|pull_request):/)
  assert.match(workflow, /group: worldifact-production\n  cancel-in-progress: false/)
  assert.match(workflow, /needs: reviewed_head/)
  assert.match(workflow, /github\.ref == 'refs\/heads\/main'/)
  assert.match(workflow, /github\.run_attempt == 1/)
  assert.match(workflow, /inputs\.reviewed_sha == github\.sha/)
  assert.match(workflow, /OPERATOR_RELEASE_INTENT: OPERATOR-BUDGET-AND-OWNER-PRIVATE-LIBRARY/)
  assert.equal(workflow.match(/run: node scripts\/require-reviewed-ci-head\.mjs/g)?.length, 2)
  assert.ok(workflow.lastIndexOf('run: node scripts/require-reviewed-ci-head.mjs') < workflow.indexOf('CLOUDFLARE_API_TOKEN:'))
  for (const command of ['npm ci', 'npm run verify', 'npm run deploy:check']) assert.ok(workflow.includes('run: ' + command))
  assert.match(workflow, /uses: \.\/\.github\/actions\/foundations/)
  assert.match(workflow, /path: operator-release-evidence\/\*\.sealed\.json/)
  assert.doesNotMatch(workflow, /RUNPOD_API_KEY|OPENAI_API_KEY|connect-openai|connect-billing|wrangler deploy|r2_bucket/)
  assert.equal(workflow.match(/secrets\./g)?.length, 2)
  const execution = await readFile(new URL('../scripts/execute-operator-budget-release.mjs', import.meta.url), 'utf8')
  assert.match(execution, /stdio: 'ignore'/)
  assert.match(execution, /WRANGLER_LOG: 'none'/)
  assert.match(execution, /process\.umask\(0o077\)/)
})
