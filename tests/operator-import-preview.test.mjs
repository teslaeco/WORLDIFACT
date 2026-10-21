import test from 'node:test'
import assert from 'node:assert/strict'
import { constants, createHash, createDecipheriv, generateKeyPairSync, privateDecrypt } from 'node:crypto'
import { readFile, stat } from 'node:fs/promises'
import { evaluateOperatorRunBudget } from '../server/operatorRunBudget.ts'
import { generationFundingSnapshot } from '../server/entitlements.ts'
import { IMAGE, RUN_ID, APPROVAL_ID } from '../tools/operator_budget_bridge/worker.mjs'
import { operatorImportBridge, JOB_ID, PROMPT, ADMISSION_FINGERPRINT } from '../tools/operator_import_bridge/worker.mjs'
import { main, SEALED_FILE } from '../scripts/import-operator-model-preview.mjs'

// All account, artifact, and transport data below is synthetic and stays local.
const UID = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', FOREIGN = 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb'
const OWNER = createHash('sha256').update(UID).digest('hex')
const NOW = Date.parse('2026-10-21T12:00:00.000Z'), RESULT_SHA = 'e'.repeat(64)
const keys = generateKeyPairSync('rsa', { modulusLength: 3072 })
const env = { OPERATOR_IMPORT_CONFIRMATION: 'IMPORT-VERIFIED-OWNER-MODEL', OPERATOR_IMPORT_APPROVED_SHA: 'a'.repeat(40),
  OPERATOR_IMPORT_RESULT_SHA256: RESULT_SHA, GITHUB_REPOSITORY: 'teslaeco/WORLDIFACT', GITHUB_REF: 'refs/heads/main',
  GITHUB_SHA: 'a'.repeat(40), GITHUB_RUN_ID: '40000000002', GITHUB_RUN_ATTEMPT: '1', GITHUB_EVENT_NAME: 'workflow_dispatch',
  CLOUDFLARE_ACCOUNT_ID: 'b'.repeat(32), CLOUDFLARE_API_TOKEN: 'synthetic-import-token-never-sent',
  RECEIPT_PUBLIC_KEY_B64: Buffer.from(keys.publicKey.export({ type: 'spki', format: 'pem' })).toString('base64') }

function unseal(value) {
  const key = privateDecrypt({ key: keys.privateKey, padding: constants.RSA_PKCS1_OAEP_PADDING, oaepHash: 'sha256' }, Buffer.from(value.wrappedKey, 'base64'))
  const decipher = createDecipheriv('aes-256-gcm', key, Buffer.from(value.iv, 'base64'))
  decipher.setAAD(Buffer.from(value.aad, 'base64')); decipher.setAuthTag(Buffer.from(value.tag, 'base64'))
  return JSON.parse(Buffer.concat([decipher.update(Buffer.from(value.ciphertext, 'base64')), decipher.final()]).toString())
}

async function budget() {
  const data = new Map([['balance', 1200], ['customer-reserved-credits:v1', 150], ['billingHold', false]])
  const storage = {
    async get(key) { return structuredClone(data.get(key)) },
    async put(key, value) { data.set(key, structuredClone(value)) },
    async list({ prefix, limit }) { return new Map([...data].filter(([key]) => key.startsWith(prefix)).slice(0, limit)) },
  }
  const funding = (store, user, at) => generationFundingSnapshot(store, user, at)
  await evaluateOperatorRunBudget(storage, UID, { runId: RUN_ID, approvalId: APPROVAL_ID, jobId: JOB_ID,
    fingerprint: ADMISSION_FINGERPRINT, image: IMAGE, scope: OWNER, capCents: 2000,
    breakdown: { planningCents: 0, imageCents: 0, gpuCents: 600, storageCents: 1400, transferCents: 0 } }, NOW, funding, OWNER)
  return (await evaluateOperatorRunBudget(storage, UID, undefined, NOW, funding, OWNER)).body
}

function savedModel() {
  const importedRecord = { revision: 'general3d-owner-library-v1', id: JOB_ID, fingerprint: 'f'.repeat(64), prompt: PROMPT,
    at: NOW, completedAt: NOW, resultSha256: RESULT_SHA, preview: { key: 'private-key-not-for-public-output', bytes: 4096, sha256: 'c'.repeat(64), mime: 'model/gltf-binary' },
    imported: { revision: 'general3d-owner-library-v1', geometryEngine: 'microsoft/TRELLIS.2-4B', planner: 'no-astra-image-conditioned', conditioning: 'single-image', preview: 'untextured-geometry',
      artifacts: [{ id: 'geometry', name: 'model.geometry.glb', mime: 'model/gltf-binary', bytes: 4096, sha256: 'c'.repeat(64) },
        { id: 'original', name: 'model.textured.glb', mime: 'model/gltf-binary', bytes: 8192, sha256: 'a'.repeat(64) },
        { id: 'manifest', name: 'manifest.json', mime: 'application/json', bytes: 1024, sha256: 'd'.repeat(64) }] } }
  return { id: JOB_ID, fingerprint: importedRecord.fingerprint, prompt: PROMPT, at: NOW, completedAt: NOW, downloadAllowed: true, importedRecord }
}

async function runner({ existing = false, lostOuterAck = false, droppedBeforeImport = false, stopFailure = false,
  foreignOwner = false, ledgerBinding = { name: 'ACCOUNT_LEDGER_MODE', type: 'secret_text' }, mutateBindings, mutateEnvelope, persistFailure = false } = {}) {
  const state = await budget(), files = new Map(), outputs = [], requests = [], internal = [], events = [], directories = []
  let imported = existing, stopped = 0, settingsReads = 0, starts = 0
  const namespace = { idFromName(name) { assert.equal(name, 'account:v1:' + UID); return name }, get(name) {
    assert.equal(name, 'account:v1:' + UID)
    return { async fetch(request) {
      const path = new URL(request.url).pathname
      internal.push([request.method, path]); assert.equal(request.headers.get('X-WORLDIFACT-Verified-Account'), UID)
      if (path === '/operator-run-budget') {
        assert.equal(request.method, 'GET', 'The import must never reserve or change the budget')
        return Response.json(state)
      }
      if (path === '/generation-v3/studio-library/' + JOB_ID) {
        assert.equal(request.method, 'GET'); return Response.json({ model: imported ? savedModel() : null })
      }
      assert.equal(path, '/imported-model-library'); assert.equal(request.method, 'POST')
      assert.equal(request.headers.get('X-WORLDIFACT-Import-Approval'), 'IMPORT-VERIFIED-OWNER-MODEL')
      assert.deepEqual(await request.json(), { jobId: JOB_ID, prompt: PROMPT, resultSha256: RESULT_SHA })
      imported = true
      return Response.json({ imported: true, repeated: false, id: JOB_ID }, { status: 201 })
    } }
  } }
  const dependencies = {
    ownerHash: OWNER, now: () => NOW, checkOutputs: async () => {},
    async fetcher(url, init) {
      settingsReads++
      assert.equal(String(url), `https://api.cloudflare.com/client/v4/accounts/${env.CLOUDFLARE_ACCOUNT_ID}/workers/scripts/worldifact/settings`)
      assert.equal(init.method, 'GET'); assert.equal(init.redirect, 'error'); assert.equal(init.body, undefined)
      assert.equal(init.headers.Authorization, 'Bearer ' + env.CLOUDFLARE_API_TOKEN)
      const bindings = [
        { name: 'WORLDIFACT_ASTRA_PROJECT_BUDGET', type: 'plain_text', text: JSON.stringify({ accountId: foreignOwner ? FOREIGN : UID }) },
        { name: 'ACCOUNT_ENTITLEMENTS', type: 'durable_object_namespace', class_name: 'AccountEntitlements', namespace_id: 'c'.repeat(32) }, ledgerBinding,
      ]
      mutateBindings?.(bindings)
      return Response.json({ success: true, result: { bindings } })
    },
    async startPreview(entry, options) {
      starts++; directories.push(entry)
      const source = await readFile(entry, 'utf8'), config = JSON.parse(await readFile(options.config, 'utf8'))
      assert.equal((await stat(entry)).mode & 0o777, 0o600); assert.equal((await stat(options.config)).mode & 0o777, 0o600)
      assert.match(source, /import \{ operatorImportBridge \}/)
      const scope = JSON.parse(source.match(/const scope=(\{[^\n]+\});/)[1])
      assert.deepEqual(Object.keys(scope).sort(), ['expectedResultSha256', 'expiresAt', 'proof', 'uid'])
      assert.equal(scope.uid, UID); assert.equal(scope.expectedResultSha256, RESULT_SHA); assert.equal(scope.expiresAt, NOW + 180000)
      assert.match(scope.proof, /^[a-f0-9]{64}$/)
      assert.equal(source.includes(PROMPT), false); assert.equal(source.includes(JOB_ID), false)
      assert.equal(options.local, false); assert.equal(options.logLevel, 'none'); assert.equal(options.experimental.watch, false)
      assert.equal(options.experimental.disableDevRegistry, true)
      assert.deepEqual(config.durable_objects.bindings, [{ name: 'ACCOUNT_ENTITLEMENTS', class_name: 'AccountEntitlements', script_name: 'worldifact' }])
      assert.equal(config.vars, undefined); assert.equal(config.r2_buckets, undefined)
      return {
        async fetch(path, init) {
          requests.push([init.method, path]); assert.equal(init.body, undefined); assert.equal(init.redirect, 'error')
          assert.deepEqual(Object.keys(init.headers), ['X-WORLDIFACT-Operator-Import-Proof'])
          if (droppedBeforeImport && init.method === 'POST') throw new Error('synthetic transport failed before import')
          const response = await operatorImportBridge(new Request('https://temporary.invalid' + path, init), namespace, scope, { ownerHash: OWNER, now: () => NOW })
          if (lostOuterAck && init.method === 'POST') throw new Error('synthetic response acknowledgement lost')
          const value = await response.json(); mutateEnvelope?.(value)
          return Response.json(value, { status: response.status })
        },
        async stop() { stopped++; events.push('stop'); if (stopFailure) throw new Error('synthetic private cleanup failure') },
      }
    },
    async persist(name, value) {
      events.push('persist'); assert.equal(name, SEALED_FILE); assert.equal(files.has(name), false)
      if (persistFailure) throw new Error('synthetic private persistence failure')
      files.set(name, value)
    },
    output(value) { events.push('output'); outputs.push(value) },
  }
  return { files, outputs, requests, internal, events, directories, stopped: () => stopped, starts: () => starts, settingsReads: () => settingsReads,
    run: (changes = {}, extra = {}) => main({ ...env, ...changes }, { ...dependencies, ...extra }) }
}

test('one fixed import is verified, preview is stopped, and only encrypted private evidence leaves the runner', async () => {
  const r = await runner(); assert.equal(await r.run(), 0)
  assert.deepEqual(r.requests, [['POST', '/import']]); assert.equal(r.internal.filter(([method]) => method === 'POST').length, 1)
  assert.equal(r.stopped(), 1); assert.deepEqual(r.events, ['stop', 'persist', 'output'])
  assert.deepEqual([...r.files.keys()], [SEALED_FILE])
  const evidence = unseal(r.files.get(SEALED_FILE))
  assert.equal(evidence.verified, true); assert.equal(evidence.cleanupConfirmed, true)
  assert.equal(evidence.jobId, JOB_ID); assert.equal(evidence.expectedResultSha256, RESULT_SHA)
  assert.equal(evidence.bridge.model.resultSha256, RESULT_SHA)
  assert.equal(evidence.bridge.budget.account.customerPoints.available, 1050)
  assert.deepEqual(r.outputs, [{ verified: true, encrypted: true, cleanupConfirmed: true }])
  const publicBytes = JSON.stringify([r.outputs, r.files.get(SEALED_FILE)])
  for (const privateValue of [UID, JOB_ID, PROMPT, 'customerPoints', env.CLOUDFLARE_API_TOKEN]) assert.equal(publicBytes.includes(privateValue), false)
  for (const path of r.directories) await assert.rejects(stat(path), { code: 'ENOENT' })
})

test('an already registered result is accepted through readback without another internal import', async () => {
  const r = await runner({ existing: true, ledgerBinding: { name: 'ACCOUNT_LEDGER_MODE', type: 'plain_text', text: 'live' } })
  assert.equal(await r.run(), 0); assert.equal(r.internal.some(([method]) => method === 'POST'), false)
  assert.equal(unseal(r.files.get(SEALED_FILE)).bridge.phase, 'EXISTING_IMPORT_VERIFIED')
})

test('lost acknowledgement permits exactly one status GET and accepts the matching committed import', async () => {
  const r = await runner({ lostOuterAck: true }); assert.equal(await r.run(), 0)
  assert.deepEqual(r.requests, [['POST', '/import'], ['GET', '/status']])
  assert.equal(r.internal.filter(([method]) => method === 'POST').length, 1)
  const evidence = unseal(r.files.get(SEALED_FILE))
  assert.equal(evidence.reconciledByStatus, true); assert.equal(evidence.bridge.phase, 'STATUS_VERIFIED')
  assert.equal(evidence.bridge.postAttempted, false); assert.equal(evidence.bridge.readOnly, true)
  assert.equal(r.stopped(), 1)
})

test('an unobserved import after transport failure is sealed as uncertain and never retried', async () => {
  const r = await runner({ droppedBeforeImport: true }); assert.equal(await r.run(), 1)
  assert.deepEqual(r.requests, [['POST', '/import'], ['GET', '/status']])
  assert.equal(r.internal.some(([method]) => method === 'POST'), false)
  assert.equal(unseal(r.files.get(SEALED_FILE)).bridge.phase, 'IMPORT_NOT_OBSERVED')
  assert.equal(r.outputs[0].verified, false)
})

test('cleanup or encrypted persistence failure cannot report a successful import', async () => {
  const stopped = await runner({ stopFailure: true }); assert.equal(await stopped.run(), 1)
  assert.equal(stopped.stopped(), 1); assert.equal(stopped.outputs[0].cleanupConfirmed, false)
  assert.equal(unseal(stopped.files.get(SEALED_FILE)).phase, 'STOP_PREVIEW')
  assert.equal(unseal(stopped.files.get(SEALED_FILE)).verified, false)
  const persisted = await runner({ persistFailure: true }); assert.equal(await persisted.run(), 1)
  assert.equal(persisted.stopped(), 1); assert.equal(persisted.files.size, 0)
  assert.deepEqual(persisted.outputs, [{ verified: false, encrypted: false, cleanupConfirmed: true }])
})

test('unreviewed context, malformed result hash, reruns and absent confirmation fail before networking', async () => {
  for (const change of [{ OPERATOR_IMPORT_CONFIRMATION: 'wrong' }, { OPERATOR_IMPORT_APPROVED_SHA: 'c'.repeat(40) },
    { GITHUB_REPOSITORY: 'fork/WORLDIFACT' }, { GITHUB_REF: 'refs/heads/other' }, { GITHUB_EVENT_NAME: 'push' },
    { GITHUB_RUN_ATTEMPT: '2' }, { GITHUB_SHA: '0'.repeat(40), OPERATOR_IMPORT_APPROVED_SHA: '0'.repeat(40) },
    { OPERATOR_IMPORT_RESULT_SHA256: undefined }, { OPERATOR_IMPORT_RESULT_SHA256: '0'.repeat(64) },
    { OPERATOR_IMPORT_RESULT_SHA256: RESULT_SHA + '\n' }, { OPERATOR_IMPORT_RESULT_SHA256: 'E'.repeat(64) }]) {
    const r = await runner(); assert.equal(await r.run(change), 1)
    assert.equal(r.settingsReads(), 0); assert.equal(r.starts(), 0); assert.deepEqual(r.requests, [])
  }
  const invalidKey = await runner(); assert.equal(await invalidKey.run({ RECEIPT_PUBLIC_KEY_B64: 'not-a-public-key' }), 1)
  assert.equal(invalidKey.settingsReads(), 0); assert.equal(invalidKey.files.size, 0)
  const exists = await runner(); assert.equal(await exists.run({}, { checkOutputs: async () => { throw new Error('prior immutable receipt exists') } }), 1)
  assert.equal(exists.settingsReads(), 0); assert.equal(exists.starts(), 0)
})

test('foreign owner and unverified account bindings cannot start the private bridge', async () => {
  const variations = [
    { foreignOwner: true },
    { mutateBindings: bindings => { bindings[1].class_name = 'WrongClass' } },
    { mutateBindings: bindings => { bindings[1].script_name = 'another-worker' } },
    { mutateBindings: bindings => { bindings[1].environment = 'staging' } },
    { mutateBindings: bindings => { bindings[1].namespace_id = '' } },
    { ledgerBinding: { name: 'ACCOUNT_LEDGER_MODE', type: 'plain_text', text: 'sandbox' } },
    { ledgerBinding: { name: 'ACCOUNT_LEDGER_MODE', type: 'secret_key' } },
  ]
  for (const options of variations) {
    const r = await runner(options); assert.equal(await r.run(), 1)
    assert.equal(r.settingsReads(), 1); assert.equal(r.starts(), 0); assert.deepEqual(r.internal, [])
  }
})

test('mismatched or malformed verified envelopes cannot claim a successful import', async () => {
  for (const mutateEnvelope of [value => { value.model.resultSha256 = 'b'.repeat(64) },
    value => { value.ownerScopeSha256 = 'b'.repeat(64) }, value => { value.jobId = FOREIGN },
    value => { value.readAt = new Date(NOW - 180000).toISOString() },
    value => { value.budget.reservations[0].capCents = 1 }, value => { value.model = null }]) {
    const r = await runner({ mutateEnvelope }); assert.equal(await r.run(), 1)
    assert.equal(r.stopped(), 1); assert.deepEqual(r.requests, [['POST', '/import']])
    assert.equal(r.outputs[0].verified, false); assert.equal(r.outputs[0].encrypted, true)
  }
})
