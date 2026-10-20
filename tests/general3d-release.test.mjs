import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {
 GENERAL3D_SAFE_RELEASE_BASE, GENERAL3D_SAFE_RELEASE_MARKER_PATH,
 GENERAL3D_SAFE_RELEASE_MARKER_CONTENT, GENERAL3D_SAFE_RELEASE_PATHS
} from '../scripts/select-pipeline-only-release.mjs'

test('generic 3D source release is provider-inert and preserves existing production accounts',()=>{
 const raw=readFileSync(GENERAL3D_SAFE_RELEASE_MARKER_PATH,'utf8')
 assert.equal(raw,GENERAL3D_SAFE_RELEASE_MARKER_CONTENT)
 const marker=JSON.parse(raw)
 assert.equal(marker.baseCommit,GENERAL3D_SAFE_RELEASE_BASE)
 assert.equal(marker.preserveBilling,true)
 assert.equal(marker.preserveRemoteVars,true)
 assert.equal(marker.preserveSecrets,true)
 assert.equal(marker.aiShopUi,true)
 assert.equal(marker.providerCalls,0)
 assert.equal(marker.gpuProvisioning,false)
 assert.equal(marker.publicModelAssetUploaded,false)
})
test('exact 20 reviewed files only: no backend billing, Cloudflare configs or unauthorized GPU triggers',()=>{
 assert.deepEqual([...GENERAL3D_SAFE_RELEASE_PATHS].sort(),[
 '.github/workflows/general3d-h100-once.yml',
 '.github/workflows/general3d-private-image.yml',
 'docs/WORLDIFACT_GENERAL3D_H100_PBR_ENGINE.md',
 'ops/GENERAL3D_SAFE_SOURCE_RELEASE_20261020.json',
 'scripts/select-pipeline-only-release.mjs',
 'tests/general3d-release.test.mjs',
 'tests/general3d-runpod-safety.test.mjs',
 'tests/general3d-split.test.mjs',
 'tests/general3d-worker-contract.test.mjs',
 'tests/test_general3d_runpod_once.py',
 'tests/test_general3d_split.py',
 'tests/test_general3d_worker_contract.py',
 'tools/general3d/prepare_private.py',
 'tools/general3d/runpod_once.py',
 'tools/general3d/split_assets.py',
 'tools/runpod_runtime/Dockerfile.general3d.dockerignore',
 'tools/runpod_runtime/Dockerfile.general3d',
 'tools/runpod_worker/blender_export.py',
 'tools/runpod_worker/contracts.py',
 'tools/runpod_worker/engine.py',
 'tools/runpod_worker/handler.py',
 ].sort())
 assert.ok(!GENERAL3D_SAFE_RELEASE_PATHS.some(path=>path.startsWith('server/') ||
  path.includes('billing')||path==='wrangler.jsonc'||path.includes('secret')))
})
