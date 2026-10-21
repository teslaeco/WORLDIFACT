import test from 'node:test'
import assert from 'node:assert/strict'
import { createHash, generateKeyPairSync, privateDecrypt, createDecipheriv, constants } from 'node:crypto'
import { readFile } from 'node:fs/promises'
import { generationFundingSnapshot } from '../server/entitlements.ts'
import { evaluateOperatorRunBudget } from '../server/operatorRunBudget.ts'
import { RUN_ID, APPROVAL_ID, IMAGE } from '../tools/operator_budget_bridge/worker.mjs'
import { JOB_ID, ADMISSION_FINGERPRINT } from '../tools/operator_import_bridge/worker.mjs'
import { recoveryBudgetBridge, validRecoveryBudgetRead } from '../tools/general3d_recovery_budget/worker.mjs'
import { main, RECEIPT_FILE, SEALED_FILE } from '../scripts/read-general3d-recovery-budget.mjs'

const UID = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', OTHER = 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb'
const OWNER = createHash('sha256').update(UID).digest('hex'), NOW = Date.parse('2026-10-21T12:00:00.000Z'), PROOF = 'd'.repeat(64)
const keys = generateKeyPairSync('rsa', { modulusLength: 3072 })
const env = { GENERAL3D_RECOVERY_BUDGET_APPROVAL: 'READ-GENERAL3D-RECOVERY-BUDGET', GITHUB_REPOSITORY: 'teslaeco/WORLDIFACT', GITHUB_REF: 'refs/heads/main',
  GITHUB_SHA: 'a'.repeat(40), REVIEWED_SHA: 'a'.repeat(40), GITHUB_RUN_ID: '40000000001', GITHUB_RUN_ATTEMPT: '1', GITHUB_EVENT_NAME: 'workflow_dispatch',
  CLOUDFLARE_ACCOUNT_ID: 'b'.repeat(32), CLOUDFLARE_API_TOKEN: 'private-token-'.repeat(3),
  RECEIPT_PUBLIC_KEY_B64: Buffer.from(keys.publicKey.export({ type: 'spki', format: 'pem' })).toString('base64') }
async function fixture(options = {}) {
  const data = new Map([['balance', 1200], ['customer-reserved-credits:v1', 150], ['billingHold', false]])
  const storage = { async get(key) { return structuredClone(data.get(key)) }, async put(key, value) { data.set(key, structuredClone(value)) },
    async list({ prefix, limit }) { return new Map([...data].filter(([key]) => key.startsWith(prefix)).sort(([a], [b]) => a.localeCompare(b)).slice(0, limit)) } }
  await evaluateOperatorRunBudget(storage, UID, { runId: RUN_ID, approvalId: APPROVAL_ID, jobId: JOB_ID, fingerprint: ADMISSION_FINGERPRINT, image: IMAGE,
    scope: OWNER, capCents: 2000, breakdown: { planningCents: 0, imageCents: 0, gpuCents: 600, storageCents: 1400, transferCents: 0 } }, NOW, generationFundingSnapshot, OWNER)
  const before = structuredClone(data), budget = (await evaluateOperatorRunBudget(storage, UID, undefined, NOW, generationFundingSnapshot, OWNER)).body
  let clock = NOW
  const calls = [], scope = { uid: UID, proof: PROOF, expiresAt: NOW + 180000 }
  const namespace = { idFromName(name) { assert.equal(name, 'account:v1:' + UID); return name }, get() { return { async fetch(request) {
    assert.equal(request.method, 'GET'); assert.equal(request.url, 'https://entitlements.internal/operator-run-budget')
    assert.equal(request.headers.get('X-WORLDIFACT-Verified-Account'), UID); calls.push(request.method)
    return Response.json(options.budget ? options.budget(structuredClone(budget)) : budget, { status: options.status ?? 200 })
  } } } }
  const invoke = (request = new Request('https://temporary.invalid/budget', { headers: { 'X-WORLDIFACT-Recovery-Budget-Proof': PROOF } }), currentScope = scope) =>
    recoveryBudgetBridge(request, namespace, currentScope, { ownerHash: OWNER, now: () => clock })
  return { data, before, budget, calls, scope, namespace, invoke, now: () => clock, advance: ms => { clock += ms } }
}
function unseal(value) {
  const key = privateDecrypt({ key: keys.privateKey, padding: constants.RSA_PKCS1_OAEP_PADDING, oaepHash: 'sha256' }, Buffer.from(value.wrappedKey, 'base64'))
  const decipher = createDecipheriv('aes-256-gcm', key, Buffer.from(value.iv, 'base64'))
  decipher.setAAD(Buffer.from(value.aad, 'base64')); decipher.setAuthTag(Buffer.from(value.tag, 'base64'))
  return JSON.parse(Buffer.concat([decipher.update(Buffer.from(value.ciphertext, 'base64')), decipher.final()]).toString())
}
async function runner(options = {}) {
  const f = await fixture(options), files = new Map(), output = [], transport = []; let stopped = 0
  const dependencies = { ownerHash: OWNER, now: f.now, checkOutputs: async () => {}, persist: async (name, value) => {
    assert.equal(files.has(name), false); files.set(name, value)
    if (options.expireWhileSealing && name === SEALED_FILE) f.advance(300000)
  }, output: value => output.push(value), fetcher: async (url, init) => {
    assert.equal(init.method, 'GET'); assert.equal(url, 'https://api.cloudflare.com/client/v4/accounts/' + env.CLOUDFLARE_ACCOUNT_ID + '/workers/scripts/worldifact/settings')
    transport.push(init.method)
    return Response.json({ success: true, result: { bindings: [
      { name: 'WORLDIFACT_ASTRA_PROJECT_BUDGET', type: 'plain_text', text: JSON.stringify({ accountId: options.foreign ? OTHER : UID }) },
      { name: 'WORLDIFACT_ADMIN_ALLOCATION', type: 'json', json: { accountId: options.foreign ? OTHER : UID } },
      { name: 'ACCOUNT_ENTITLEMENTS', type: 'durable_object_namespace', class_name: 'AccountEntitlements', namespace_id: 'e'.repeat(32) },
      options.mode ?? { name: 'ACCOUNT_LEDGER_MODE', type: 'secret_text' },
    ] } })
  }, startPreview: async (entry, config) => {
    assert.equal(config.local, false); assert.equal(config.logLevel, 'none')
    const source = await readFile(entry, 'utf8'), scope = JSON.parse(source.match(/const scope=(.*);\n/)[1])
    assert.equal(source.includes(env.CLOUDFLARE_API_TOKEN), false)
    const settings = JSON.parse(await readFile(config.config, 'utf8'))
    assert.equal(settings.observability.enabled, false); assert.equal(Object.hasOwn(settings, 'migrations'), false)
    return { fetch: (path, init) => { transport.push(init.method); return f.invoke(new Request('https://temporary.invalid' + path, init), scope) },
      async stop() { stopped++; if (options.stopFailure) throw new Error('stop failed'); if (options.stale) f.advance(300000) } }
  } }
  return { f, files, output, transport, stopped: () => stopped, run: (changes = {}, extra = {}) => main({ ...env, ...changes }, { ...dependencies, ...extra }) }
}

test('recovery budget bridge reads only the fixed authoritative same-job reservation without changing accounting', async () => {
  const f = await fixture(), body = await (await f.invoke()).json()
  assert.equal(validRecoveryBudgetRead(body, OWNER, NOW), true)
  assert.deepEqual(f.calls, ['GET']); assert.deepEqual(f.data, f.before)
  assert.equal(validRecoveryBudgetRead({ ...body, providerCalls: 1 }, OWNER, NOW), false)
  assert.equal(validRecoveryBudgetRead(body, OWNER, NOW + 300000), false)
})

test('recovery budget bridge refuses mutations, other accounts, absent or corrupted liabilities and expired capabilities', async () => {
  for (const method of ['POST', 'PUT', 'DELETE']) {
    const f = await fixture(); assert.equal((await f.invoke(new Request('https://temporary.invalid/budget', { method, headers: { 'X-WORLDIFACT-Recovery-Budget-Proof': PROOF } }))).status, 403)
    assert.deepEqual(f.calls, [])
  }
  for (const changes of [{ uid: OTHER }, { expiresAt: NOW }, { proof: 'b'.repeat(64) }]) {
    const f = await fixture(); assert.equal((await f.invoke(undefined, { ...f.scope, ...changes })).status, 403); assert.deepEqual(f.calls, [])
  }
  for (const budget of [value => { value.reservations = []; return value }, value => { value.reservations[0].fingerprint = 'f'.repeat(64); return value },
    value => { value.account.jobs.partial = true; return value }]) {
    const f = await fixture({ budget }); assert.equal((await f.invoke()).status, 503); assert.deepEqual(f.calls, ['GET'])
  }
})

test('runner stops the remote preview and emits a fresh same-run private proof plus encrypted complete accounting evidence', async () => {
  const r = await runner(); assert.equal(await r.run(), 0); assert.equal(r.stopped(), 1)
  const proof = r.files.get(RECEIPT_FILE), evidence = unseal(r.files.get(SEALED_FILE))
  assert.deepEqual(r.transport, ['GET', 'GET']); assert.deepEqual(r.f.calls, ['GET'])
  assert.equal(proof.reservedCents, 2000); assert.equal(proof.admissionFingerprint, ADMISSION_FINGERPRINT)
  assert.equal(proof.jobId, JOB_ID); assert.equal(proof.githubRunId, env.GITHUB_RUN_ID); assert.equal(proof.githubSha, env.GITHUB_SHA)
  assert.equal(proof.readOnly, true); assert.equal(proof.cleanupConfirmed, true)
  assert.equal(evidence.snapshot.budget.account.customerPoints.available, 1050)
  assert.equal(JSON.stringify(r.files.get(SEALED_FILE)).includes(UID), false)
  assert.equal(JSON.stringify(proof).includes('customerPoints'), false)
  assert.deepEqual(r.output, [{ verified: true, encrypted: true, cleanupConfirmed: true, readOnly: true }])
})

test('wrong owner, nonlive ledger, malformed budget, cleanup failure and stale evidence never authorize private result collection', async () => {
  for (const options of [{ foreign: true }, { mode: { name: 'ACCOUNT_LEDGER_MODE', type: 'plain_text', text: 'sandbox' } },
    { status: 403 }, { budget: value => { value.committedCents = 0; return value } }, { stopFailure: true }, { stale: true }, { expireWhileSealing: true }]) {
    const r = await runner(options); assert.equal(await r.run(), 1, JSON.stringify(options)); assert.equal(r.files.has(RECEIPT_FILE), false)
    assert.equal(r.files.has(SEALED_FILE), true); assert.equal(r.output.at(-1).verified, false)
  }
})

test('unreviewed commit, branch, rerun, event and preexisting evidence stop before the remote account read', async () => {
  for (const change of [{ GITHUB_SHA: 'c'.repeat(40) }, { GITHUB_REF: 'refs/heads/test' }, { GITHUB_RUN_ATTEMPT: '2' },
    { GITHUB_EVENT_NAME: 'push' }, { GENERAL3D_RECOVERY_BUDGET_APPROVAL: 'anything' }]) {
    const r = await runner(); assert.equal(await r.run(change), 1); assert.deepEqual(r.f.calls, []); assert.equal(r.files.has(RECEIPT_FILE), false)
  }
  const r = await runner(); assert.equal(await r.run({}, { checkOutputs: async () => { throw new Error('exists') } }), 1)
  assert.deepEqual(r.f.calls, []); assert.equal(r.files.has(RECEIPT_FILE), false)
})
