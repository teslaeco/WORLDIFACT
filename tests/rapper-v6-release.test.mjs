import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {
 RAPPER_V6_UI_RELEASE_BASE,
 RAPPER_V6_UI_RELEASE_MARKER_PATH,
 RAPPER_V6_UI_RELEASE_MARKER_CONTENT,
 RAPPER_V6_UI_RELEASE_REVIEWED_PATHS,
} from '../scripts/select-pipeline-only-release.mjs'

test('owner-authorized V6 experiment release preserves all account and provider settings',()=>{
 const marker=JSON.parse(readFileSync(RAPPER_V6_UI_RELEASE_MARKER_PATH,'utf8'))
 assert.equal(readFileSync(RAPPER_V6_UI_RELEASE_MARKER_PATH,'utf8'),RAPPER_V6_UI_RELEASE_MARKER_CONTENT)
 assert.equal(marker.baseCommit,RAPPER_V6_UI_RELEASE_BASE)
 assert.equal(marker.preserveBilling,true)
 assert.equal(marker.preserveRemoteVars,true)
 assert.equal(marker.preserveSecrets,true)
 assert.equal(marker.aiShopUi,true)
 assert.equal(marker.providerCalls,0)
 assert.equal(marker.gpuProvisioning,false)
 assert.equal(marker.publicModelAssetUploaded,false)
})
test('release diff scope contains exactly the reviewed V6 experimental UI paths',()=>{
 assert.deepEqual([...RAPPER_V6_UI_RELEASE_REVIEWED_PATHS].sort(),[
  'docs/CODEX_RAPPER_V6_EXPERIMENT_RELEASE_20261020.md',
  'ops/RAPPER_V6_UI_RELEASE_20261020.json',
  'public/experiments/rapper-v6/manifest.json',
  'scripts/select-pipeline-only-release.mjs',
  'src/App.tsx',
  'src/lib/rapperV6Experiment.ts',
  'src/pages/RapperV6ExperimentPage.css',
  'src/pages/RapperV6ExperimentPage.tsx',
  'tests/rapper-v6-experiment.test.ts',
  'tests/rapper-v6-release.test.mjs',
 ].sort())
 assert.ok(!RAPPER_V6_UI_RELEASE_REVIEWED_PATHS.some(path=>
  path.startsWith('server/')||path.startsWith('tools/runpod')||
  path==='wrangler.jsonc'||path.includes('billing')))
})