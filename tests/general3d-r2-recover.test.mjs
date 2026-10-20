import test from 'node:test'
import assert from 'node:assert/strict'
import {spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
const cwd=fileURLToPath(new URL('../',import.meta.url))
test('private R2 owner-source rescue does not scan user jobs or issue paid requests',()=>{
 const result=spawnSync('python3',['-B','-m','unittest','discover','-s','tests',
 '-p','test_general3d_recover_existing_r2.py','-v'],
 {cwd,encoding:'utf8',timeout:30000,env:{...process.env,PYTHONDONTWRITEBYTECODE:'1'}})
 assert.equal(result.status,0,result.stderr||result.error?.message||'CPU R2 recovery tests failed')
})
