import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {
 GENERAL3D_STAGE_BASE,GENERAL3D_STAGE_MARKER_PATH,
 GENERAL3D_STAGE_MARKER_CONTENT,GENERAL3D_STAGE_PATHS
} from '../scripts/select-pipeline-only-release.mjs'
test('reviewed owner source staged privately, without GPU or billing changes',()=>{
 const raw=readFileSync(GENERAL3D_STAGE_MARKER_PATH,'utf8')
 assert.equal(raw,GENERAL3D_STAGE_MARKER_CONTENT)
 const marker=JSON.parse(raw)
 assert.equal(marker.baseCommit,GENERAL3D_STAGE_BASE)
 assert.equal(marker.preserveBilling,true)
 assert.equal(marker.preserveRemoteVars,true)
 assert.equal(marker.preserveSecrets,true)
 assert.equal(marker.aiShopUi,true)
 assert.equal(marker.paidGpuCalls,0)
 assert.equal(marker.sourceUploadOnly,true)
 assert.equal(marker.publicOriginalsUploaded,false)
})
test('exact seven safe release paths cannot publish GPU tasks or user originals',()=>{
 assert.deepEqual([...GENERAL3D_STAGE_PATHS].sort(),[
 '.github/workflows/general3d-owner-r2-stage-once.yml',
 'ops/GENERAL3D_RAPPER_SOURCE_STAGE_ONCE_20261020.json',
 'scripts/select-pipeline-only-release.mjs',
 'tests/general3d-oracle-r2-stage.test.mjs',
 'tests/general3d-r2-stage-release.test.mjs',
 'tests/test_general3d_stage_owner_archive.py',
 'tools/general3d/stage_rapper_oracle_to_r2.py',
 ].sort())
 assert.ok(!GENERAL3D_STAGE_PATHS.some(p=>p.startsWith('server/')||
  p.includes('runpod_once.py')||p==='wrangler.jsonc'||p.includes('billing')))
})
