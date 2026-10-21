import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { Script } from 'node:vm'

const workflow = readFileSync(new URL('../.github/workflows/general3d-result-collect.yml', import.meta.url), 'utf8')
const body = workflow.slice(workflow.indexOf('\n  collect:\n'))
const condition = body.match(/^    if: (.+)$/m)?.[1]
const github = { repository: 'teslaeco/WORLDIFACT', event_name: 'workflow_dispatch', ref: 'refs/heads/main', run_attempt: 1, sha: 'a'.repeat(40) }
const inputs = { confirmation: 'GENERAL3D-EXISTING-RESULT-GET-ONLY', reviewed_sha: github.sha }

test('private result collection requires reviewed main, manual first attempt and its GET-only confirmation', () => {
  assert.ok(condition)
  assert.match(condition, /^[A-Za-z0-9_. '/=&|()-]+$/)
  const script = new Script(`Boolean(${condition})`)
  const allowed = (git = {}, input = {}) => script.runInNewContext({ github: { ...github, ...git }, inputs: { ...inputs, ...input } },
    { timeout: 100, contextCodeGeneration: { strings: false, wasm: false } })
  assert.equal(allowed(), true)
  for (const change of [{ repository: 'foreign/WORLDIFACT' }, { event_name: 'pull_request' }, { event_name: 'push' },
    { ref: 'refs/heads/foreign' }, { run_attempt: 2 }, { sha: 'b'.repeat(40) }]) assert.equal(allowed(change), false)
  for (const confirmation of ['', 'ONE-GENERAL3D-H100-MAX-6USD', 'unexpected']) assert.equal(allowed({}, { confirmation }), false)
  assert.match(body, /^    needs: review$/m)
  assert.match(body, /^    environment: Production$/m)
})

test('exact-head CI and authoritative budget GET precede storage credentials and collection', () => {
  const gate = body.indexOf('node scripts/require-reviewed-ci-head.mjs')
  const budget = body.indexOf('node scripts/read-general3d-recovery-budget.mjs')
  const collect = body.indexOf('python -B tools/general3d/collect_owner_result.py')
  assert.ok(gate >= 0 && gate < body.indexOf('secrets.CLOUDFLARE_API_TOKEN'))
  assert.ok(gate < budget && budget < collect && collect < body.indexOf('secrets.ARTIFACT_ACCESS_KEY_ID'))
  assert.match(body, /GENERAL3D_RECOVERY_BUDGET_APPROVAL: READ-GENERAL3D-RECOVERY-BUDGET/)
  assert.match(body, /EXPECTED_RESULT_SHA256: \$\{\{ inputs\.expected_result_sha256 \}\}/)
  assert.match(body, /EXPECTED_RUNTIME_FINGERPRINT: \$\{\{ inputs\.expected_runtime_fingerprint \}\}/)
  assert.doesNotMatch(body.slice(0, collect), /if: always\(\)/)
})

test('result workflow uploads encrypted-only files and has no provider credentials or generation command', () => {
  assert.doesNotMatch(workflow, /RUNPOD_API_KEY|OPENAI_API_KEY|ORACLE_API_TOKEN|runpod_once\.py|reserve-operator-budget|import-operator-model|wrangler deploy/)
  const uploads = [...workflow.matchAll(/^          path: \|\n((?:            .+\n)+)/gm)]
  assert.equal(uploads.length, 1)
  assert.deepEqual(uploads[0][1].trim().split('\n').map(line => line.trim()),
    ['general3d-result-sealed/*.sealed', 'general3d-recovery-budget.sealed.json'])
  assert.match(workflow, /cryptography==50\.0\.2/)
  assert.match(workflow, /python -B -m unittest discover -s tests -p test_general3d_collect_owner_result\.py -v/)
  assert.match(workflow, /compression-level: 0\n          retention-days: 1/)
})
