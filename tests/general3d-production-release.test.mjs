import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {
 GENERAL3D_PREFLIGHT_BASE,GENERAL3D_PREFLIGHT_MARKER_PATH,
 GENERAL3D_PREFLIGHT_MARKER_CONTENT,GENERAL3D_PREFLIGHT_PATHS,
} from '../scripts/select-pipeline-only-release.mjs'

test('one-shot read-only Production probe leaves charges, accounts and secrets unchanged',()=>{
 const raw=readFileSync(GENERAL3D_PREFLIGHT_MARKER_PATH,'utf8')
 assert.equal(raw,GENERAL3D_PREFLIGHT_MARKER_CONTENT)
 const marker=JSON.parse(raw)
 assert.equal(marker.baseCommit,GENERAL3D_PREFLIGHT_BASE)
 assert.equal(marker.preserveBilling,true)
 assert.equal(marker.preserveSecrets,true)
 assert.equal(marker.preserveRemoteVars,true)
 assert.equal(marker.aiShopUi,true)
 assert.equal(marker.paidGpuCalls,0)
 assert.equal(marker.providerWrites,false)
 assert.equal(marker.r2Writes,false)
})
test('exact seven source-only changes; no paid provider script, cloud variable sync or model upload',()=>{
 assert.deepEqual([...GENERAL3D_PREFLIGHT_PATHS].sort(),[
 '.github/workflows/general3d-production-readiness-once.yml',
 'ops/GENERAL3D_PRODUCTION_READONLY_ONCE_20261020.json',
 'scripts/select-pipeline-only-release.mjs',
 'tests/general3d-production-readonly.test.mjs',
 'tests/general3d-production-release.test.mjs',
 'tests/test_general3d_production_readonly.py',
 'tools/general3d/production_readiness_readonly.py',
 ].sort())
 assert.ok(!GENERAL3D_PREFLIGHT_PATHS.some(p=>p.includes('billing')||p.includes('secret')||
  p.startsWith('server/')||p==='wrangler.jsonc'||p.includes('runpod_once.py')))
})
