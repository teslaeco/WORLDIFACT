import test from 'node:test'
import assert from 'node:assert/strict'
import {spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
const root=fileURLToPath(new URL('../',import.meta.url))
test('generic 3D separates GLB geometry and real native PBR without provider charges',()=>{
 const proc=spawnSync('python3',['-B','-m','unittest','discover','-s','tests',
   '-p','test_general3d_split.py','-v'],
   {cwd:root,encoding:'utf8',timeout:25000,
    env:{...process.env,PYTHONDONTWRITEBYTECODE:'1'}})
 assert.equal(proc.status,0,proc.stderr||proc.error?.message||'general3d CPU tests failed')
})
