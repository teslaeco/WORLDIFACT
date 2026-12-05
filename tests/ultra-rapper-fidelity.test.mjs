import test from 'node:test'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('../', import.meta.url))
test('ULTRA rapper fidelity gates reject fake 8K and deformation without paid API calls', () => {
  const run = spawnSync('python3',
    ['-m','unittest','discover','-s','tests','-p','test_ultra_rapper_fidelity.py','-v'],
    { cwd: root, encoding: 'utf8', timeout: 20_000,
      env: { ...process.env, PYTHONDONTWRITEBYTECODE: '1' } })
  assert.equal(run.status, 0, run.stderr || run.error?.message || 'Fidelity tests failed')
})
