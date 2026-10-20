import test from 'node:test'
import assert from 'node:assert/strict'
import {spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'

const cwd=fileURLToPath(new URL('../',import.meta.url))
test('live-source preflight uses GET-only mocked Runpod and R2 and never provisions paid GPU',()=>{
 const result=spawnSync('python3',['-B','-m','unittest','discover','-s','tests',
   '-p','test_general3d_production_readonly.py','-v'],
   {cwd,encoding:'utf8',timeout:20000,env:{...process.env,PYTHONDONTWRITEBYTECODE:'1'}})
 assert.equal(result.status,0,result.stderr||result.error?.message||'Read-only test failed')
})
