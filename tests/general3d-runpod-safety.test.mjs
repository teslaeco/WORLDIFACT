import test from 'node:test'
import assert from 'node:assert/strict'
import {spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'

const cwd=fileURLToPath(new URL('../',import.meta.url))
test('generic Runpod account, source and cleanup safeguards never call paid provider in tests',()=>{
 const r=spawnSync('python3',['-B','-m','unittest','discover','-s','tests',
   '-p','test_general3d_runpod_once.py','-v'],
   {cwd,encoding:'utf8',timeout:25000,env:{...process.env,PYTHONDONTWRITEBYTECODE:'1'}})
 assert.equal(r.status,0,r.stderr||r.error?.message||'Runpod offline safety tests failed')
})
