import test from 'node:test'
import assert from 'node:assert/strict'
import {spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
const cwd=fileURLToPath(new URL('../',import.meta.url))
test('Oracle to R2 exact owner source transfer is verified and never permits duplicate cloud writes',()=>{
 const p=spawnSync('python3',['-B','-m','unittest','discover','-s','tests',
  '-p','test_general3d_stage_owner_archive.py','-v'],
  {cwd,encoding:'utf8',timeout:20000,env:{...process.env,PYTHONDONTWRITEBYTECODE:'1'}})
 assert.equal(p.status,0,p.stderr||p.error?.message||'Oracle to R2 transfer unit tests failed')
})
