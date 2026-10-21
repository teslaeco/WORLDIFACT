import test from 'node:test'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { execFileSync } from 'node:child_process'
import { generationFundingSnapshot } from '../server/entitlements.ts'
import { evaluateOperatorRunBudget } from '../server/operatorRunBudget.ts'
import { RUN_ID, APPROVAL_ID, IMAGE } from '../tools/operator_budget_bridge/worker.mjs'
import { JOB_ID, PROMPT, ADMISSION_FINGERPRINT, operatorImportBridge, validImportBudget, validImportEnvelope } from '../tools/operator_import_bridge/worker.mjs'

const UID = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', OTHER = 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb'
const OWNER = createHash('sha256').update(UID).digest('hex'), NOW = Date.parse('2026-10-21T12:00:00.000Z')
const PROOF = 'd'.repeat(64), RESULT = 'a'.repeat(64)
function scope() { return { uid: UID, proof: PROOF, expiresAt: NOW + 180000, expectedResultSha256: RESULT } }
function terms() { return { runId: RUN_ID, approvalId: APPROVAL_ID, jobId: JOB_ID, fingerprint: ADMISSION_FINGERPRINT,
  image: IMAGE, scope: OWNER, capCents: 2000, breakdown: { planningCents: 0, imageCents: 0, gpuCents: 600, storageCents: 1400, transferCents: 0 } } }
function model() {
  const geometry = { id: 'geometry', name: 'model.geometry.glb', mime: 'model/gltf-binary', bytes: 100, sha256: 'b'.repeat(64) }
  const saved = { revision: 'general3d-owner-library-v1', id: JOB_ID, fingerprint: 'f'.repeat(64), prompt: PROMPT, at: NOW, completedAt: NOW, resultSha256: RESULT,
    preview: { key: 'private-object-key-never-output', mime: geometry.mime, bytes: geometry.bytes, sha256: geometry.sha256 },
    imported: { revision: 'general3d-owner-library-v1', geometryEngine: 'microsoft/TRELLIS.2-4B', planner: 'no-astra-image-conditioned', conditioning: 'single-image',
      preview: 'untextured-geometry', artifacts: [geometry, { id: 'manifest', name: 'manifest.json', mime: 'application/json', bytes: 100, sha256: 'c'.repeat(64) },
        { id: 'original', name: 'model.textured.glb', mime: 'model/gltf-binary', bytes: 60000000, sha256: 'e'.repeat(64) }] } }
  return { id: JOB_ID, fingerprint: saved.fingerprint, prompt: PROMPT, at: NOW, completedAt: NOW, downloadAllowed: true, importedRecord: saved }
}
async function fixture(options = {}) {
  const data = new Map([['balance', 1200], ['customer-reserved-credits:v1', 150], ['billingHold', false]])
  const store = { async get(key) { return structuredClone(data.get(key)) }, async put(key, value) { data.set(key, structuredClone(value)) },
    async list({ prefix, startAfter, limit }) { return new Map([...data].filter(([key]) => key.startsWith(prefix) && (!startAfter || key > startAfter)).sort(([a], [b]) => a.localeCompare(b)).slice(0, limit)) } }
  await evaluateOperatorRunBudget(store, UID, terms(), NOW, generationFundingSnapshot, OWNER)
  const budget = (await evaluateOperatorRunBudget(store, UID, undefined, NOW, generationFundingSnapshot, OWNER)).body
  let saved = options.existing ? model() : null, clock = NOW, count = 0
  const calls = [], currentScope = scope()
  const namespace = { idFromName(name) { assert.equal(name, 'account:v1:' + UID); return name }, get(name) {
    assert.equal(name, 'account:v1:' + UID)
    return { async fetch(request) {
      const path = new URL(request.url).pathname
      assert.equal(request.headers.get('X-WORLDIFACT-Verified-Account'), UID)
      calls.push([request.method, path]); count++
      if (path === '/operator-run-budget') {
        assert.equal(request.method, 'GET')
        return Response.json(options.budget ? options.budget(structuredClone(budget), count) : budget)
      }
      if (path === '/generation-v3/studio-library/' + JOB_ID) {
        assert.equal(request.method, 'GET')
        if (options.expireAfterLibrary) clock += 180000
        return Response.json({ model: options.changeModel && saved ? options.changeModel(structuredClone(saved)) : saved })
      }
      assert.equal(path, '/imported-model-library'); assert.equal(request.method, 'POST')
      assert.equal(request.headers.get('X-WORLDIFACT-Import-Approval'), 'IMPORT-VERIFIED-OWNER-MODEL')
      const text = await request.text()
      assert.equal(Number(request.headers.get('Content-Length')), new TextEncoder().encode(text).byteLength)
      assert.deepEqual(JSON.parse(text), { jobId: JOB_ID, prompt: PROMPT, resultSha256: RESULT })
      if (options.refuse) return Response.json({ imported: false }, { status: 409 })
      saved = model()
      if (options.lostAck) throw new Error('transport lost after commit')
      return Response.json({ imported: true, repeated: false, id: JOB_ID }, { status: 201 })
    } }
  } }
  const invoke = (method = 'POST', path = '/import', changedScope = currentScope, headers = {}, body) =>
    operatorImportBridge(new Request('https://temporary.invalid' + path, { method, headers: { 'X-WORLDIFACT-Operator-Import-Proof': PROOF, ...headers }, ...(body ? { body } : {}) }),
      namespace, changedScope, { ownerHash: OWNER, now: () => clock })
  return { budget, data, calls, invoke, scope: currentScope, saved: () => saved, now: () => clock }
}

test('fixed import identity and description equal the existing immutable preparation intent', () => {
  const command = "import sys,json;sys.path.insert(0,'tools/general3d');from prepare_owner_existing_r2 import admission_fingerprint,OWNER_ACCOUNT_SHA256,DESCRIPTION;print(json.dumps([admission_fingerprint(OWNER_ACCOUNT_SHA256,sys.argv[1]),DESCRIPTION]))"
  const actual = JSON.parse(execFileSync('python', ['-c', command, JOB_ID], { encoding: 'utf8' }))
  assert.deepEqual(actual, [ADMISSION_FINGERPRINT, PROMPT])
})

test('one import follows authoritative full-run reservation and reads back the same owner record without accounting mutations', async () => {
  const f = await fixture(), before = structuredClone(f.data)
  const body = await (await f.invoke()).json()
  assert.equal(validImportEnvelope(body, RESULT, OWNER, NOW), true)
  assert.equal(body.phase, 'IMPORT_VERIFIED'); assert.equal(body.postAttempted, true)
  assert.deepEqual(f.calls.map(([method]) => method), ['GET', 'GET', 'POST', 'GET', 'GET'])
  assert.deepEqual(f.data, before)
  assert.equal(JSON.stringify(body).includes(UID), false)
  assert.equal(JSON.stringify(body).includes('private-object-key'), false)
  assert.equal(body.model.imported.preview, 'untextured-geometry')
})

test('existing import and same-ID lost acknowledgement reconcile by reads and never repeat the import POST', async () => {
  const existing = await fixture({ existing: true }), first = await (await existing.invoke()).json()
  assert.equal(first.phase, 'EXISTING_IMPORT_VERIFIED'); assert.equal(first.readOnly, true)
  assert.deepEqual(existing.calls.map(([method]) => method), ['GET', 'GET'])
  const f = await fixture({ lostAck: true }), recovered = await (await f.invoke()).json()
  assert.equal(recovered.phase, 'IMPORT_ACK_RECONCILED'); assert.equal(validImportEnvelope(recovered, RESULT, OWNER, NOW), true)
  const status = await (await f.invoke('GET', '/status')).json()
  assert.equal(status.phase, 'STATUS_VERIFIED'); assert.equal(status.postAttempted, false)
  await f.invoke()
  assert.equal(f.calls.filter(([method]) => method === 'POST').length, 1)
})

test('refused or interrupted import cannot publish success and the same ephemeral capability cannot submit twice', async () => {
  const f = await fixture({ refuse: true }), result = await (await f.invoke()).json()
  assert.equal(result.verified, false); assert.equal(result.phase, 'IMPORT_UNCONFIRMED'); assert.equal(f.saved(), null)
  await f.invoke()
  assert.equal(f.calls.filter(([method]) => method === 'POST').length, 1)
  const status = await (await f.invoke('GET', '/status')).json()
  assert.equal(status.phase, 'IMPORT_NOT_OBSERVED'); assert.equal(status.verified, false)
})

test('wrong or incomplete reservation, shifted liability and changed terms stop before any import', async () => {
  for (const mutate of [budget => { budget.committedCents = 0 }, budget => { budget.reservations[0].jobId = '00000000-0000-4000-8000-000000000000' },
    budget => { budget.reservations[0].fingerprint = 'e'.repeat(64) }, budget => { budget.account.jobs.partial = true },
    budget => { budget.reservations[0].breakdown.storageCents = 0 }, budget => { budget.blockReasons = ['BILLING_REVIEW_REQUIRED'] }]) {
    const f = await fixture({ budget: value => { mutate(value); return value } }), body = await (await f.invoke()).json()
    assert.equal(body.verified, false); assert.deepEqual(f.calls.map(([method]) => method), ['GET'])
  }
  const f = await fixture({ budget: (value, count) => { if (count > 1) value.reservations[0].at -= 1; return value } })
  assert.equal((await (await f.invoke()).json()).verified, false)
  assert.equal(f.calls.filter(([method]) => method === 'POST').length, 1)
})

test('foreign owner, expired proof, caller fields, bodies and nonallowlisted routes do not access the account', async () => {
  for (const change of [s => { s.uid = OTHER }, s => { s.expiresAt = NOW }, s => { s.expectedResultSha256 = 'not-a-hash' }, s => { s.jobId = JOB_ID }]) {
    const f = await fixture(), current = scope(); change(current)
    assert.equal((await f.invoke('POST', '/import', current)).status, 403); assert.deepEqual(f.calls, [])
  }
  for (const [method, path, body] of [['POST', '/status'], ['GET', '/import'], ['POST', '/import?retry=1'], ['POST', '/reserve'], ['POST', '/import', '{}']]) {
    const f = await fixture(); assert.equal((await f.invoke(method, path, f.scope, {}, body)).status, 403); assert.deepEqual(f.calls, [])
  }
  const f = await fixture(); assert.equal((await f.invoke('POST', '/import', f.scope, { 'X-WORLDIFACT-Operator-Import-Proof': '0'.repeat(64) })).status, 403)
  assert.deepEqual(f.calls, [])
})

test('result hash, prompt, artifact metadata, account download denial and late responses cannot become verified evidence', async () => {
  for (const changeModel of [value => { value.importedRecord.resultSha256 = 'e'.repeat(64); return value },
    value => { value.prompt = 'Another request'; return value }, value => { value.downloadAllowed = false; return value },
    value => { value.importedRecord.imported.artifacts[0].bytes = 0; return value }]) {
    const f = await fixture({ existing: true, changeModel }), body = await (await f.invoke()).json()
    assert.equal(body.verified, false); assert.equal(f.calls.some(([method]) => method === 'POST'), false)
  }
  const f = await fixture({ existing: true, expireAfterLibrary: true })
  assert.equal((await (await f.invoke()).json()).verified, false)
})

test('evidence validator refuses mutated budget, unexpected public fields and inconsistent acknowledgement claims', async () => {
  const f = await fixture(), body = await (await f.invoke()).json()
  assert.equal(validImportBudget(f.budget, OWNER, NOW), true)
  for (const change of [value => { value.jobId = 'other' }, value => { value.uid = UID }, value => { value.phase = 'STATUS_VERIFIED' },
    value => { value.budget.remainingCents = 2000 }, value => { value.model.preview.key = 'private' }, value => { value.readAt = new Date(NOW + 1).toISOString() }]) {
    const changed = structuredClone(body); change(changed)
    assert.equal(validImportEnvelope(changed, RESULT, OWNER, NOW), false)
  }
  assert.equal(validImportEnvelope(body, RESULT, OWNER, NOW + 180000), false)
})
