import test from 'node:test'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

test('General3D requires an authoritative exact-run reservation before storage and dispatch', () => {
  const result = spawnSync('python3', ['-S', '-B', '-m', 'unittest', 'discover', '-s', 'tests',
    '-p', 'test_general3d_operator_budget.py', '-v'], {
    cwd: fileURLToPath(new URL('../', import.meta.url)), encoding: 'utf8', timeout: 25000,
    env: { ...process.env, PYTHONDONTWRITEBYTECODE: '1' },
  })
  assert.equal(result.status, 0, result.stderr || result.error?.message || 'Operator reservation tests failed')
})
