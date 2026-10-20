import test from 'node:test'
import assert from 'node:assert/strict'
import {spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
const root=fileURLToPath(new URL('../',import.meta.url))
test('separate generic H100 profile is fail-closed and legacy receipts are preserved',()=>{
 const p=spawnSync('python3',['-B','-m','unittest','discover','-s','tests',
 '-p','test_general3d_worker_contract.py','-v'],
 {cwd:root,encoding:'utf8',timeout:25000,env:{...process.env,PYTHONDONTWRITEBYTECODE:'1'}})
 assert.equal(p.status,0,p.stderr||p.error?.message||'Generic GPU contract failed')
})
