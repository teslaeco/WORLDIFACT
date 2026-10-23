import test from 'node:test'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { operatorImportBridge, validImportEnvelope, JOB_ID, PROMPT } from '../tools/native_text_import_bridge/worker.mjs'
const UID = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', OWNER = createHash('sha256').update(UID).digest('hex')
const NOW = Date.now(), RESULT = 'a'.repeat(64), PROOF = 'b'.repeat(64)
function fixture({ lost = false, refuse = false, denied = false } = {}) {
  let saved = null
  const calls = [], scope = { uid: UID, proof: PROOF, expiresAt: NOW + 170000, expectedResultSha256: RESULT }
  const metadata = { revision: 'native-text-owner-library-v1', geometryEngine: 'openai/shap-e:text300M', planner: 'native-text',
    conditioning: 'text', preview: 'untextured-geometry', artifacts: [{ id: 'geometry', name: 'model.geometry.glb', mime: 'model/gltf-binary', bytes: 1024, sha256: 'c'.repeat(64) }] }
  const namespace = { idFromName(name) { assert.equal(name, 'account:v1:' + UID); return name }, get() { return { async fetch(request) {
    const path = new URL(request.url).pathname; calls.push([request.method, path])
    assert.equal(request.headers.get('X-WORLDIFACT-Verified-Account'), UID)
    if (request.method === 'GET') {
      assert.equal(path, '/generation-v3/studio-library/' + JOB_ID)
      return Response.json({ model: saved })
    }
    assert.equal(path, '/native-text-model-library')
    assert.deepEqual(await request.json(), { jobId: JOB_ID, prompt: PROMPT, resultSha256: RESULT })
    if (refuse) return Response.json({ imported: false }, { status: 409 })
    const record = { revision: 'general3d-owner-library-v1', id: JOB_ID, fingerprint: 'd'.repeat(64), prompt: PROMPT,
      at: NOW, completedAt: NOW, resultSha256: RESULT, imported: metadata,
      preview: { key: 'PRIVATE_KEY', sha256: 'c'.repeat(64), bytes: 1024, mime: 'model/gltf-binary' } }
    saved = { id: JOB_ID, fingerprint: record.fingerprint, prompt: PROMPT, at: NOW, completedAt: NOW, downloadAllowed: !denied, importedRecord: record }
    if (lost) throw new Error('lost acknowledgement')
    return Response.json({ imported: true, repeated: false, id: JOB_ID }, { status: 201 })
  } } } }
  const invoke = (method = 'POST', path = '/import', patch = {}, body) => operatorImportBridge(new Request('https://temporary.invalid' + path,
    { method, headers: { 'X-WORLDIFACT-Operator-Import-Proof': PROOF }, ...(body ? { body } : {}) }), namespace, Object.keys(patch).length ? { ...scope, ...patch } : scope, { ownerHash: OWNER, now: () => NOW })
  return { invoke, calls }
}
test('native import uses exactly one fixed POST and verifies readback without billing/provider calls', async () => {
  const f = fixture(), result = await (await f.invoke()).json()
  assert.equal(validImportEnvelope(result, RESULT, OWNER, NOW), true)
  assert.deepEqual(f.calls.map(([method]) => method), ['GET', 'POST', 'GET'])
  assert.equal(JSON.stringify(result).includes('PRIVATE_KEY'), false)
  assert.equal(JSON.stringify(result).includes(UID), false)
  await f.invoke(); assert.equal(f.calls.filter(([method]) => method === 'POST').length, 1)
})
test('lost acknowledgement reconciles by GET and never repeats an import', async () => {
  const f = fixture({ lost: true }), result = await (await f.invoke()).json()
  assert.equal(result.phase, 'IMPORT_ACK_RECONCILED'); assert.equal(validImportEnvelope(result, RESULT, OWNER, NOW), true)
  const read = await (await f.invoke('GET', '/status')).json(); assert.equal(read.verified, true); assert.equal(read.postAttempted, false)
  assert.equal(f.calls.filter(([method]) => method === 'POST').length, 1)
})
test('refusal and account download denial cannot report usable preview', async () => {
  for (const options of [{ refuse: true }, { denied: true }]) {
    const f = fixture(options), result = await (await f.invoke()).json(); assert.equal(result.verified, false)
    await f.invoke(); assert.equal(f.calls.filter(([method]) => method === 'POST').length, 1)
  }
})
test('foreign owner, expired proof, arbitrary identity or route cannot reach the account', async () => {
  for (const patch of [{ uid: 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb' }, { expiresAt: NOW }, { jobId: 'other' }]) {
    const f = fixture(); assert.equal((await f.invoke('POST', '/import', patch)).status, 403); assert.equal(f.calls.length, 0)
  }
  for (const path of ['/reserve', '/import?retry=1']) {
    const f = fixture(); assert.equal((await f.invoke('POST', path)).status, 403); assert.equal(f.calls.length, 0)
  }
  const f = fixture(); assert.equal((await f.invoke('POST', '/import', {}, '{}')).status, 403); assert.equal(f.calls.length, 0)
})
