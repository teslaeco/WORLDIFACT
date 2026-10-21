import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { spawnSync } from 'node:child_process'
test('CPU preview publication preserves geometry and reconciles create-only writes without overwriting originals', () => {
  const result = spawnSync('python3', ['-B', '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_general3d_owner_preview.py', '-v'], { encoding: 'utf8' })
  assert.equal(result.status, 0, result.stdout + result.stderr)
})
test('preview workflow is exact-reviewed-main only, uses the existing reservation, and exposes no GPU integration', () => {
  const text = readFileSync('.github/workflows/general3d-owner-preview.yml', 'utf8')
  assert.match(text, /github.run_attempt == 1/)
  assert.match(text, /inputs.reviewed_sha == github.sha/)
  assert.match(text, /PUBLISH-EXISTING-MATERIALS-2K/)
  assert.ok(text.indexOf('require-reviewed-ci-head.mjs') < text.indexOf('secrets.CLOUDFLARE_API_TOKEN'))
  assert.ok(text.indexOf('read-general3d-recovery-budget.mjs') < text.indexOf('publish_owner_preview.py'))
  assert.doesNotMatch(text, /RUNPOD_API_KEY|OPENAI_API_KEY|workflow_run:|schedule:/)
  assert.match(text, /Pillow==12\.3\.0/)
})
