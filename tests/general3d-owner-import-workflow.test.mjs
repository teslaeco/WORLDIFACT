import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

const workflow = await readFile(new URL('../.github/workflows/general3d-owner-import.yml', import.meta.url), 'utf8')
const runner = await readFile(new URL('../scripts/import-operator-model-preview.mjs', import.meta.url), 'utf8')

test('owner import is manual, exact-main, first-attempt and separately protected before credentials', () => {
  assert.match(workflow, /on:\n  workflow_dispatch:/)
  assert.doesNotMatch(workflow, /\n  (?:push|schedule|pull_request|workflow_run):/)
  for (const field of ['confirmation', 'reviewed_sha', 'result_sha256', 'receipt_public_key_b64'])
    assert.match(workflow, new RegExp(`      ${field}:\\n[\\s\\S]*?        required: true`))
  assert.doesNotMatch(workflow, /\n      (?:job_id|prompt|bucket|object_key):/)
  assert.match(workflow, /inputs\.confirmation == 'IMPORT-VERIFIED-OWNER-MODEL'/)
  assert.match(workflow, /github\.repository == 'teslaeco\/WORLDIFACT'/)
  assert.match(workflow, /github\.ref == 'refs\/heads\/main'/)
  assert.match(workflow, /github\.run_attempt == 1/)
  assert.match(workflow, /inputs\.reviewed_sha == github\.sha/)
  assert.match(workflow, /needs: reviewed_head/)
  assert.match(workflow, /environment: production/)
  assert.match(workflow, /group: worldifact-production\n  cancel-in-progress: false/)
  assert.equal(workflow.match(/run: node scripts\/require-reviewed-ci-head\.mjs/g)?.length, 2)
  assert.ok(workflow.lastIndexOf('run: node scripts/require-reviewed-ci-head.mjs') < workflow.indexOf('CLOUDFLARE_API_TOKEN:'))
  assert.match(workflow, /ref: \$\{\{ github\.sha \}\}/)
  assert.doesNotMatch(workflow, /persist-credentials: true|contents: write|actions: write/)
})

test('workflow installs locked dependencies, tests locally, and exposes only the necessary secrets to import', () => {
  assert.match(workflow, /run: npm ci --ignore-scripts --no-audit --no-fund/)
  assert.match(workflow, /run: node --test tests\/operator-import-preview\.test\.mjs tests\/general3d-owner-import-workflow\.test\.mjs/)
  assert.match(workflow, /run: node scripts\/import-operator-model-preview\.mjs/)
  assert.match(workflow, /OPERATOR_IMPORT_RESULT_SHA256: \$\{\{ inputs\.result_sha256 \}\}/)
  assert.match(workflow, /OPERATOR_IMPORT_APPROVED_SHA: \$\{\{ inputs\.reviewed_sha \}\}/)
  assert.equal(workflow.match(/secrets\./g)?.length, 2)
  assert.doesNotMatch(workflow, /RUNPOD_API_KEY|OPENAI_API_KEY|ARTIFACT_SECRET|wrangler deploy|execute-operator-budget-release|runpod_once\.py|reserve-operator-budget-preview/)
  assert.match(workflow, /WRANGLER_LOG: none/)
  for (const key of ['WRANGLER_WRITE_LOGS', 'WRANGLER_SEND_METRICS', 'WRANGLER_SEND_ERROR_REPORTS'])
    assert.match(workflow, new RegExp(`${key}: false`))
})

test('only the fixed encrypted import evidence is uploaded and public runner output contains no model details', () => {
  assert.equal(workflow.match(/uses: actions\/upload-artifact@/g)?.length, 1)
  assert.match(workflow, /path: operator-import-snapshot\.sealed\.json/)
  assert.match(workflow, /if-no-files-found: error/)
  assert.doesNotMatch(workflow, /path:.*\*|GITHUB_STEP_SUMMARY|cat .*snapshot|upload-artifact[^\n]*\n[^]*?path:.*private\.json/)
  assert.match(runner, /flag: 'wx', mode: 0o600/)
  assert.match(runner, /process\.umask\(0o077\)/)
  assert.match(runner, /validImportEnvelope\(bridge, env\.OPERATOR_IMPORT_RESULT_SHA256, ownerHash, now\(\)\)/)
  assert.doesNotMatch(runner, /console\.(?:log|error)|output\(\{[^}]*\b(?:jobId|uid|model|budget|bridge|proof)\b/)
  assert.equal(runner.match(/readBridge\('\/import', 'POST'/g)?.length, 1)
  assert.equal(runner.match(/readBridge\('\/status', 'GET'/g)?.length, 1)
  assert.doesNotMatch(runner, /REQUEST_FILE|RECEIPT_FILE|\/reserve|terms:|jobExpiresAt:/)
})
