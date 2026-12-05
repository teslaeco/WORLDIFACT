import test from 'node:test'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('../', import.meta.url))
test('H100 Rapper source hash, existing durable disk and SM90 gates are offline and fail closed', () => {
  const run = spawnSync('python3',
    ['-m','unittest','discover','-s','tests','-p','test_ultra_rapper_h100_preflight.py','-v'],
    {cwd:root,encoding:'utf8',timeout:15_000,
      env:{...process.env,PYTHONDONTWRITEBYTECODE:'1'}})
  assert.equal(run.status,0,run.stderr||run.error?.message||'Python preflight tests did not run')
})
