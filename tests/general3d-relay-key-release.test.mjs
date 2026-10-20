import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {GENERAL3D_RELAY_KEY_BASE,GENERAL3D_RELAY_KEY_PATHS,
 GENERAL3D_RELAY_KEY_MARKER_PATH,GENERAL3D_RELAY_KEY_MARKER_CONTENT} from
 '../scripts/select-pipeline-only-release.mjs'
test('recipient key release has exact source parent and preserves costs and secrets',()=>{
 const raw=readFileSync(GENERAL3D_RELAY_KEY_MARKER_PATH,'utf8')
 assert.equal(raw,GENERAL3D_RELAY_KEY_MARKER_CONTENT)
 const obj=JSON.parse(raw)
 assert.equal(obj.baseCommit,GENERAL3D_RELAY_KEY_BASE)
 assert.equal(obj.preserveBilling,true)
 assert.equal(obj.preserveRemoteVars,true)
 assert.equal(obj.preserveSecrets,true)
 assert.equal(obj.providerGpuCalls,0)
 assert.equal(obj.noSourceTransferred,true)
 assert.equal(obj.publicOriginalsUploaded,false)
 assert.equal(obj.privateOwnerR2KeyOnly,true)
})
test('recipient creation changes only seven exact files, not customer data',()=>{
 assert.deepEqual([...GENERAL3D_RELAY_KEY_PATHS].sort(),[
 '.github/workflows/general3d-relay-recipient-once.yml',
 'ops/GENERAL3D_RELAY_KEY_ONCE_20261020.json',
 'scripts/select-pipeline-only-release.mjs',
 'tests/general3d-relay-key-release.test.mjs',
 'tests/general3d-relay-recipient.test.mjs',
 'tests/test_general3d_relay_recipient.py',
 'tools/general3d/relay_recipient_once.py',
 ].sort())
 assert.ok(!GENERAL3D_RELAY_KEY_PATHS.some(p=>p.startsWith('server/')||
   p==='wrangler.jsonc'||p.includes('billing')||p.includes('runpod_once')))
})
