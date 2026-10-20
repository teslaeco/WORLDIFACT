import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {
  RAPPER_V6_ASSET_RELEASE_BASE,
  RAPPER_V6_ASSET_RELEASE_MARKER_PATH,
  RAPPER_V6_ASSET_RELEASE_MARKER_CONTENT,
  RAPPER_V6_ASSET_RELEASE_PATHS,
} from '../scripts/select-pipeline-only-release.mjs'

test('V6 source release is exactly scoped, uncharged, preserves all cloud vars and secrets',()=>{
 const raw=readFileSync(RAPPER_V6_ASSET_RELEASE_MARKER_PATH,'utf8')
 assert.equal(raw,RAPPER_V6_ASSET_RELEASE_MARKER_CONTENT)
 const manifest=JSON.parse(raw)
 assert.equal(manifest.baseCommit,RAPPER_V6_ASSET_RELEASE_BASE)
 assert.equal(manifest.preserveBilling,true)
 assert.equal(manifest.preserveRemoteVars,true)
 assert.equal(manifest.preserveSecrets,true)
 assert.equal(manifest.aiShopUi,true)
 assert.equal(manifest.publicModelAssetUploaded,false)
 assert.equal(manifest.gpuProvisioning,false)
 assert.equal(manifest.providerCalls,0)
})
test('V6 release allows only independent local asset QA and viewer-stat UI',()=>{
 assert.deepEqual([...RAPPER_V6_ASSET_RELEASE_PATHS].sort(),[
  'docs/CODEX_RAPPER_V6_DETACHED_ASSET_EXECUTION_20261020.md',
  'ops/RAPPER_V6_ASSET_INTEGRITY_RELEASE_20261020.json',
  'scripts/select-pipeline-only-release.mjs',
  'src/pages/RapperV6ExperimentPage.tsx',
  'tests/rapper-v6-asset-integrity-release.test.mjs',
  'tests/rapper-v6-local-integrity.test.mjs',
  'tests/test_rapper_v6_local_delivery.py',
  'tools/rapper_v6/verify_local_delivery.py',
 ].sort())
 assert.ok(!RAPPER_V6_ASSET_RELEASE_PATHS.some(p=>p.startsWith('server/')||
  p.startsWith('tools/runpod/')||p==='wrangler.jsonc'||p.includes('billing')))
})
