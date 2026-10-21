import test from 'node:test'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { Script } from 'node:vm'

const workflow = readFileSync(new URL('../.github/workflows/general3d-h100-once.yml', import.meta.url), 'utf8')
const paidConfirmation = 'ONE-GENERAL3D-H100-MAX-6USD'
const readConfirmation = 'OWNER-ACCOUNT-READ-ONLY'
const github = { repository: 'teslaeco/WORLDIFACT', event_name: 'workflow_dispatch', ref: 'refs/heads/main', run_attempt: 1 }

function job(name) {
  const marker = `\n  ${name}:\n`, start = workflow.indexOf(marker)
  assert.ok(start >= 0 && workflow.indexOf(marker, start + 1) === -1, `exactly one ${name} job`)
  const remainder = workflow.slice(start + marker.length)
  const end = remainder.search(/^  [a-zA-Z_][a-zA-Z0-9_-]*:\n/m)
  return end < 0 ? remainder : remainder.slice(0, end)
}
function admission(name) {
  const condition = job(name).match(/^    if: (.+)$/m)?.[1]
  assert.ok(condition, `${name} needs an explicit job admission condition`)
  // These job guards use the common JS/GitHub boolean/equality subset. Evaluate
  // their actual expressions so dropping a mode/ref/confirmation check fails.
  assert.match(condition, /^[A-Za-z0-9_. '/=&|()-]+$/)
  const script = new Script(`Boolean(${condition})`)
  return (inputs, overrides = {}) => script.runInNewContext({ github: { ...github, ...overrides }, inputs, always: () => true },
    { timeout: 100, contextCodeGeneration: { strings: false, wasm: false } })
}

test('owner snapshot and preparation modes cannot start the paid job, even with its paid confirmation', () => {
  const starts = admission('start')
  for (const operation of ['owner-account-snapshot', 'owner-reference-prepare'])
    for (const confirmation of [readConfirmation, paidConfirmation, '', 'unexpected'])
      for (const ref of ['refs/heads/main', 'refs/heads/codex/owner-preparation'])
        assert.equal(starts({ operation, confirmation }, { ref }), false, `${operation}/${confirmation}/${ref}`)
})

test('existing paid admission still requires main, manual first attempt, own repository and paid confirmation', () => {
  const starts = admission('start')
  for (const operation of ['generate', '']) {
    const inputs = { operation, confirmation: paidConfirmation }
    assert.equal(starts(inputs), true)
    for (const change of [{ ref: 'refs/heads/codex/owner-preparation' }, { event_name: 'pull_request' },
      { event_name: 'push' }, { run_attempt: 2 }, { repository: 'fork/WORLDIFACT' }])
      assert.equal(starts(inputs, change), false)
    assert.equal(starts({ ...inputs, confirmation: readConfirmation }), false)
  }
  assert.equal(starts({ operation: 'unrecognized', confirmation: paidConfirmation }), false)
  assert.match(job('start'), /node scripts\/check-general3d-operator-approval\.mjs/)
  assert.ok(job('start').indexOf('node scripts/check-general3d-operator-approval.mjs') < job('start').indexOf('secrets.RUNPOD_API_KEY'))
})

test('owner reads require their separate confirmation and exact-head CI before private credentials', () => {
  const reads = admission('owner_read')
  for (const operation of ['owner-account-snapshot']) {
    const inputs = { operation, confirmation: readConfirmation }
    assert.equal(reads(inputs, { ref: 'refs/heads/codex/owner-preparation' }), true)
    for (const change of [{ event_name: 'pull_request' }, { event_name: 'push' }, { run_attempt: 2 }, { repository: 'fork/WORLDIFACT' }])
      assert.equal(reads(inputs, change), false)
    assert.equal(reads({ ...inputs, confirmation: paidConfirmation }), false)
  }
  for (const operation of ['generate', 'owner-reference-prepare', '', 'unrecognized'])
    assert.equal(reads({ operation, confirmation: readConfirmation }), false)
  const body = job('owner_read'), gate = body.indexOf('node scripts/require-reviewed-ci-head.mjs')
  assert.ok(gate >= 0 && gate < body.indexOf('secrets.CLOUDFLARE_API_TOKEN'))
  assert.match(body, /REVIEWED_SHA: \$\{\{ inputs\.reviewed_sha \}\}/)
  assert.match(body, /^    environment: Production$/m)
})

test('owner read job has no generation credentials or commands and uploads only the sealed snapshot', () => {
  const body = job('owner_read')
  assert.doesNotMatch(body, /RUNPOD_API_KEY|OPENAI_API_KEY|ORACLE_API_TOKEN|runpod_once\.py|wrangler deploy/)
  assert.deepEqual([...body.matchAll(/^          path: (.+)$/gm)].map(match => match[1]), ['owner-account-snapshot.sealed.json'])
  assert.doesNotMatch(body, /ARTIFACT_ACCESS_KEY_ID|ARTIFACT_SECRET_ACCESS_KEY|prepare_owner_existing_r2/);
})

test('independent cleanup survives a failed start without artifacts, R2 or a new CI availability dependency', () => {
  const cleanup = admission('cleanup'), inputs = { operation: 'generate', confirmation: paidConfirmation }
  assert.equal(cleanup(inputs), true)
  for (const change of [{ ref: 'refs/heads/foreign' }, { event_name: 'pull_request' },
    { event_name: 'push' }, { run_attempt: 2 }, { repository: 'fork/WORLDIFACT' }])
    assert.equal(cleanup(inputs, change), false)
  for (const operation of ['owner-account-snapshot', 'owner-reference-prepare', 'unrecognized'])
    assert.equal(cleanup({ ...inputs, operation }), false)
  assert.equal(cleanup({ ...inputs, confirmation: readConfirmation }), false)
  const body = job('cleanup')
  assert.match(body, /^    needs: start$/m)
  assert.match(body, /^    if: always\(\)/m)
  assert.match(body, /^    environment: Production$/m)
  assert.match(body, /runpod_once\.py --reconcile-cleanup/)
  assert.ok(body.indexOf('node scripts/check-general3d-operator-approval.mjs') < body.indexOf('secrets.RUNPOD_API_KEY'))
  assert.doesNotMatch(body, /require-reviewed-ci-head|download-artifact|hashFiles|ARTIFACT_|CLOUDFLARE_API_TOKEN|OPENAI_API_KEY|npm ci|pip install/)
  assert.deepEqual([...body.matchAll(/^          path: (.+)$/gm)].map(match => match[1]), ['general3d-gpu-cleanup.json'])
})

test('historical Astra read-only workflow remains byte-identical to its reviewed source commitment', () => {
  const bytes = readFileSync(new URL('../.github/workflows/astra-runtime-readonly.yml', import.meta.url))
  const blob = createHash('sha1').update(Buffer.from(`blob ${bytes.length}\0`)).update(bytes).digest('hex')
  assert.equal(blob, 'bc5ca4921559d7fefaaab114e0332b4b12cf40dc')
})
