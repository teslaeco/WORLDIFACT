import test from 'node:test'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'
const root=fileURLToPath(new URL('../',import.meta.url))

test('V6 separate 3D+texture integrity is validated offline without provider calls',()=>{
 const result=spawnSync('python3',
   ['-m','unittest','discover','-s','tests','-p','test_rapper_v6_local_delivery.py','-v'],
   {cwd:root,encoding:'utf8',timeout:20000,
    env:{...process.env,PYTHONDONTWRITEBYTECODE:'1'}})
 assert.equal(result.status,0,result.stderr||result.error?.message||'Python QA failed')
})
