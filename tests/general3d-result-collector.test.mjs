import test from 'node:test'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

test('existing General3D outputs require immutable source receipts and private encrypted transport', () => {
  const result = spawnSync('python3', ['-S', '-B', '-m', 'unittest', 'discover', '-s', 'tests',
    '-p', 'test_general3d_collect_owner_result.py', '-v'], {
    cwd: fileURLToPath(new URL('../', import.meta.url)), encoding: 'utf8', timeout: 25000,
    env: { ...process.env, PYTHONDONTWRITEBYTECODE: '1' },
  })
  assert.equal(result.status, 0, result.stderr || result.error?.message || 'General3D result transport tests failed')
})
