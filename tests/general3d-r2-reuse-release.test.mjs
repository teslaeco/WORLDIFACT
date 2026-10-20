import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {
 GENERAL3D_R2_REUSE_BASE,GENERAL3D_R2_REUSE_MARKER_PATH,
 GENERAL3D_R2_REUSE_MARKER_CONTENT,GENERAL3D_R2_REUSE_PATHS
} from '../scripts/select-pipeline-only-release.mjs'

test('one-shot owner private R2 source reconciliation changes no credits, provider or public artifacts',()=>{
 const raw=readFileSync(GENERAL3D_R2_REUSE_MARKER_PATH,'utf8')
 assert.equal(raw,GENERAL3D_R2_REUSE_MARKER_CONTENT)
 const marker=JSON.parse(raw)
 assert.equal(marker.baseCommit,GENERAL3D_R2_REUSE_BASE)
 assert.equal(marker.preserveBilling,true)
 assert.equal(marker.preserveRemoteVars,true)
 assert.equal(marker.preserveSecrets,true)
 assert.equal(marker.aiShopUi,true)
 assert.equal(marker.providerGpuCalls,0)
 assert.equal(marker.newR2SourcesAllowed,0)
 assert.equal(marker.sourceCopyOnlyIfFullShaMatches,true)
 assert.equal(marker.publicOriginalsUploaded,false)
})
test('exactly seven source-only reviewed paths, no user uploads and no paid GPU launch',()=>{
 assert.deepEqual([...GENERAL3D_R2_REUSE_PATHS].sort(),[
 '.github/workflows/general3d-rapper-private-r2-recovery-once.yml',
 'ops/GENERAL3D_R2_REUSE_ONCE_20261020.json',
 'scripts/select-pipeline-only-release.mjs',
 'tests/general3d-r2-recover.test.mjs',
 'tests/general3d-r2-reuse-release.test.mjs',
 'tests/test_general3d_recover_existing_r2.py',
 'tools/general3d/recover_rapper_existing_r2_once.py',
 ].sort())
 assert.ok(!GENERAL3D_R2_REUSE_PATHS.some(p=>p.startsWith('server/')||
  p.includes('runpod_once.py')||p==='wrangler.jsonc'||p.includes('billing')))
})
