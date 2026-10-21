import test from 'node:test'
import assert from 'node:assert/strict'
import { createHash, generateKeyPairSync, privateDecrypt, createDecipheriv, constants } from 'node:crypto'
import { chmod, link, mkdtemp, readFile, rm, symlink, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { generationFundingSnapshot } from '../server/entitlements.ts'
import { evaluateOperatorRunBudget } from '../server/operatorRunBudget.ts'
import { operatorBudgetBridge, hasEmptyBridgeBody, RUN_ID, APPROVAL_ID, IMAGE } from '../tools/operator_budget_bridge/worker.mjs'
import { main, readPrivateRequest, RECEIPT_FILE, SEALED_FILE } from '../scripts/reserve-operator-budget-preview.mjs'

// Entirely inert account/transport fixtures. No live identity, provider or login.
const UID = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', FOREIGN = 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb'
const OWNER = createHash('sha256').update(UID).digest('hex'), NOW = Date.parse('2026-10-21T12:00:00.000Z')
const PROOF = 'd'.repeat(64)
const keys = generateKeyPairSync('rsa', { modulusLength: 3072 })
const env = { GITHUB_REPOSITORY: 'teslaeco/WORLDIFACT', GITHUB_REF: 'refs/heads/main', GITHUB_SHA: 'a'.repeat(40), GITHUB_RUN_ID: '40000000001',
  GITHUB_RUN_ATTEMPT: '1', GITHUB_EVENT_NAME: 'workflow_dispatch', CLOUDFLARE_ACCOUNT_ID: 'b'.repeat(32), CLOUDFLARE_API_TOKEN: 'private-token-'.repeat(3),
  RECEIPT_PUBLIC_KEY_B64: Buffer.from(keys.publicKey.export({ type: 'spki', format: 'pem' })).toString('base64') }
function terms() { return { runId: RUN_ID, approvalId: APPROVAL_ID, jobId: '12345678-1234-4123-8123-123456789abc', fingerprint: 'f'.repeat(64),
  image: IMAGE, scope: OWNER, capCents: 2000, breakdown: { planningCents: 0, imageCents: 0, gpuCents: 600, storageCents: 1400, transferCents: 0 } } }
function input() { return { revision: 'general3d-operator-budget-request-v1', terms: terms(), jobExpiresAt: NOW + 3600000,
  githubRepository: env.GITHUB_REPOSITORY, githubRef: env.GITHUB_REF, githubSha: env.GITHUB_SHA, githubRunId: env.GITHUB_RUN_ID } }
function scope() { return { uid: UID, proof: PROOF, expiresAt: NOW + 180000, terms: terms(), jobExpiresAt: NOW + 3600000 } }

function ledger() {
  let data = new Map([['balance', 1200], ['customer-reserved-credits:v1', 150], ['billingHold', false]])
  let queue = Promise.resolve(), clock = NOW, modify = null
  const calls = []
  const storage = values => ({ async get(key) { return structuredClone(values.get(key)) },
    async put(key, value) { values.set(key, structuredClone(value)) },
    async list({ prefix, startAfter, limit }) { return new Map([...values].filter(([key]) => key.startsWith(prefix) && (!startAfter || key > startAfter)).sort(([a], [b]) => a.localeCompare(b)).slice(0, limit)) },
  })
  const namespace = { idFromName(name) { assert.equal(name, 'account:v1:' + UID); return name }, get(name) {
    assert.equal(name, 'account:v1:' + UID)
    return { async fetch(request) {
      assert.equal(request.url, 'https://entitlements.internal/operator-run-budget')
      assert.equal(request.headers.get('X-WORLDIFACT-Verified-Account'), UID)
      const body = request.method === 'POST' ? await request.json() : undefined
      calls.push(request.method)
      if (body) assert.deepEqual(body, terms())
      const pending = queue.then(async () => {
        const next = structuredClone(data)
        const result = await evaluateOperatorRunBudget(storage(next), UID, body, clock,
          (store, user, at) => generationFundingSnapshot(store, user, at), OWNER)
        data = next
        return modify ? await modify(result, request.method, calls.length) : result
      })
      queue = pending.catch(() => {})
      const result = await pending
      return Response.json(result.body, { status: result.status })
    } }
  } }
  return { namespace, calls, now: () => clock, advance: ms => { clock += ms }, data: () => data, intercept: value => { modify = value } }
}
async function invoke(f, currentScope = scope(), method = 'POST', path = '/reserve', headers = {}) {
  return operatorBudgetBridge(new Request('https://temporary.invalid' + path, { method, headers: { 'X-WORLDIFACT-Operator-Budget-Proof': PROOF, ...headers } }),
    f.namespace, currentScope, { ownerHash: OWNER, now: f.now })
}

test('empty HTTP body validation rejects bytes, misleading length, broken and stalled streams', async () => {
  const request = (body, headers = {}) => new Request('https://temporary.invalid/reserve', { method: 'POST', body, headers, duplex: 'half' })
  assert.equal(await hasEmptyBridgeBody(request('')), true)
  assert.equal(await hasEmptyBridgeBody(request('{}')), false)
  assert.equal(await hasEmptyBridgeBody(request('x', { 'Content-Length': '0' })), false)
  assert.equal(await hasEmptyBridgeBody(request('', { 'Content-Length': '1' })), false)
  assert.equal(await hasEmptyBridgeBody(request(new ReadableStream({ start(controller) { controller.error(new Error('read failed')) } }))), false)
  let cancelled = false
  assert.equal(await hasEmptyBridgeBody(request(new ReadableStream({ cancel() { cancelled = true } })), 10), false)
  assert.equal(cancelled, true)
})

test('fresh single reservation includes a final live account read, even when it consumes the full remaining cap', async () => {
  const f = ledger(), result = await (await invoke(f)).json()
  assert.equal(result.fresh, true); assert.equal(result.state.remainingCents, 0); assert.equal(result.state.canReserve, false)
  assert.deepEqual(f.calls, ['GET', 'POST', 'GET']); assert.deepEqual(result.reservation.breakdown, terms().breakdown)
  assert.equal(f.data().get('balance'), 1200); assert.equal(f.data().get('customer-reserved-credits:v1'), 150)
  assert.equal(result.reservation.pointDebit, 0); assert.equal(result.reservation.pointHold, 0)
})

test('repeating the same job reconciles by GET only and cannot produce a fresh dispatch', async () => {
  const f = ledger(); assert.equal((await (await invoke(f)).json()).fresh, true)
  const before = structuredClone(f.data()), second = await (await invoke(f)).json()
  assert.equal(second.fresh, false); assert.equal(second.repeated, true); assert.equal(second.postAttempted, false)
  assert.deepEqual(f.calls, ['GET', 'POST', 'GET', 'GET']); assert.deepEqual(f.data(), before)
  const changed = scope(); changed.terms.fingerprint = 'e'.repeat(64)
  const conflict = await (await invoke(f, changed)).json()
  assert.equal(conflict.fresh, false); assert.equal(conflict.phase, 'TERMS_CHANGED'); assert.equal(f.calls.at(-1), 'GET')
})

test('concurrent duplicate bridges yield at most one fresh dispatch and one full run liability', async () => {
  const f = ledger(), answers = await Promise.all([invoke(f), invoke(f)])
  const bodies = await Promise.all(answers.map(answer => answer.json()))
  assert.equal(bodies.filter(body => body.fresh).length, 1)
  assert.equal(bodies.every(body => body.state.committedCents === 2000), true)
  assert.equal(bodies.every(body => body.state.reservations.length === 1), true)
})

test('lost internal POST acknowledgement preserves the liability and performs only a GET reconciliation', async () => {
  const f = ledger(); f.intercept((result, method) => { if (method === 'POST') throw new Error('lost acknowledgement'); return result })
  const answer = await (await invoke(f)).json()
  assert.equal(answer.fresh, false); assert.equal(answer.phase, 'POST_ACK_UNCONFIRMED'); assert.equal(answer.state.committedCents, 2000)
  assert.deepEqual(f.calls, ['GET', 'POST', 'GET'])
  await invoke(f); assert.deepEqual(f.calls, ['GET', 'POST', 'GET', 'GET'])
})

test('failed reservation, incomplete account data and concurrent billing review never become dispatch permission', async () => {
  for (const failure of ['post-refused', 'malformed-status', 'billing-review']) {
    const f = ledger()
    f.intercept((result, method, count) => {
      if (failure === 'post-refused' && method === 'POST') return { status: 429, body: { reserved: false } }
      if (failure === 'malformed-status' && count === 1) result.body.account.customerPoints.available = 1200
      if (failure === 'billing-review' && method === 'POST') f.data().set('billingHold', true)
      return result
    })
    const answer = await (await invoke(f)).json(); assert.equal(answer.fresh, false, failure)
    assert.ok(f.calls.filter(method => method === 'POST').length <= 1)
    if (failure === 'malformed-status') assert.deepEqual(f.calls, ['GET'])
  }
})

test('foreign owner, caller-controlled terms, expired proof and wrong routes never access the account binding', async () => {
  for (const change of [value => { value.uid = FOREIGN }, value => { value.terms.scope = 'b'.repeat(64) },
    value => { value.terms.breakdown.gpuCents = 1 }, value => { value.expiresAt = NOW }, value => { value.jobExpiresAt = NOW }]) {
    const f = ledger(), current = scope(); change(current)
    assert.equal((await invoke(f, current)).status, 403); assert.deepEqual(f.calls, [])
  }
  for (const [method, path] of [['GET', '/reserve'], ['POST', '/status'], ['POST', '/reserve?retry=1'], ['POST', '/external']]) {
    const f = ledger(); assert.equal((await invoke(f, scope(), method, path)).status, 403); assert.deepEqual(f.calls, [])
  }
})

function unseal(value) {
  const key = privateDecrypt({ key: keys.privateKey, padding: constants.RSA_PKCS1_OAEP_PADDING, oaepHash: 'sha256' }, Buffer.from(value.wrappedKey, 'base64'))
  const decipher = createDecipheriv('aes-256-gcm', key, Buffer.from(value.iv, 'base64'))
  decipher.setAAD(Buffer.from(value.aad, 'base64')); decipher.setAuthTag(Buffer.from(value.tag, 'base64'))
  return JSON.parse(Buffer.concat([decipher.update(Buffer.from(value.ciphertext, 'base64')), decipher.final()]).toString())
}
function runner(f = ledger(), options = {}) {
  const files = new Map(), output = [], requests = []; let stopped = 0
  const dependencies = { ownerHash: OWNER, now: f.now, checkOutputs: async () => {}, readRequest: async () => input(),
    output: value => output.push(value), persist: async (name, value) => { assert.equal(files.has(name), false); files.set(name, value) },
    fetcher: async (url, init) => {
      assert.equal(url, 'https://api.cloudflare.com/client/v4/accounts/' + env.CLOUDFLARE_ACCOUNT_ID + '/workers/scripts/worldifact/settings')
      assert.equal(init.method, 'GET'); assert.equal(init.redirect, 'error')
      return Response.json({ success: true, result: { bindings: [
        { name: 'WORLDIFACT_ASTRA_PROJECT_BUDGET', type: 'plain_text', text: JSON.stringify({ accountId: options.foreignOwner ? FOREIGN : UID }) },
        { name: 'WORLDIFACT_ADMIN_ALLOCATION', type: 'json', json: { accountId: options.foreignOwner ? FOREIGN : UID } },
        { name: 'ACCOUNT_ENTITLEMENTS', type: 'durable_object_namespace', class_name: 'AccountEntitlements' },
        options.ledgerBinding ?? { name: 'ACCOUNT_LEDGER_MODE', type: 'plain_text', text: 'live' },
      ] } })
    },
    startPreview: async (entry, config) => {
      assert.equal(config.local, false); assert.equal(config.logLevel, 'none')
      const source = await readFile(entry, 'utf8'), current = JSON.parse(source.match(/const scope=(.*);\n/)[1])
      assert.equal(source.includes(env.CLOUDFLARE_API_TOKEN), false)
      const settings = JSON.parse(await readFile(config.config, 'utf8'))
      assert.equal(settings.observability.enabled, false); assert.equal(Object.hasOwn(settings, 'migrations'), false)
      return { async fetch(path, init) {
        requests.push(init.method)
        const result = await operatorBudgetBridge(new Request('https://temporary.invalid' + path, init), f.namespace, current, { ownerHash: OWNER, now: f.now })
        if (options.lostOuterAck && init.method === 'POST') throw new Error('private transport diagnostic')
        return result
      }, async stop() { stopped++; if (options.stopFailure) throw new Error('private cleanup diagnostic'); if (options.stale) f.advance(60000) } }
    },
  }
  return { files, output, requests, f, stopped: () => stopped, run: (changes = {}, extra = {}) => main({ ...env, ...changes }, { ...dependencies, ...extra }) }
}

test('runner seals raw financial data, stops preview and emits only a same-job fresh receipt and boolean public status', async () => {
  const r = runner(); assert.equal(await r.run(), 0); assert.equal(r.stopped(), 1)
  const receipt = r.files.get(RECEIPT_FILE), evidence = unseal(r.files.get(SEALED_FILE))
  assert.deepEqual(receipt.terms, terms()); assert.equal(receipt.githubRunId, env.GITHUB_RUN_ID); assert.equal(receipt.jobExpiresAt, input().jobExpiresAt)
  assert.equal(Date.parse(receipt.dispatchExpiresAt), NOW + 60000); assert.equal(receipt.cleanupConfirmed, true)
  assert.equal(evidence.bridge.state.account.customerPoints.available, 1050)
  assert.deepEqual(r.output, [{ verified: true, encrypted: true, cleanupConfirmed: true }])
  assert.equal(JSON.stringify(r.files.get(SEALED_FILE)).includes(UID), false)
  assert.equal(JSON.stringify(receipt).includes('customerPoints'), false)
})

test('opaque ledger secret metadata requires authoritative live DO status before a reservation', async () => {
  const r = runner(ledger(), { ledgerBinding: { name: 'ACCOUNT_LEDGER_MODE', type: 'secret_text' } })
  assert.equal(await r.run(), 0); assert.deepEqual(r.f.calls, ['GET', 'POST', 'GET'])
  assert.equal(r.files.has(RECEIPT_FILE), true)
  for (const refusal of [403, 503]) {
    const f = ledger(); f.intercept(() => ({ status: refusal, body: { reserved: false, code: 'OPERATOR_ACCOUNT_NAMESPACE_INVALID' } }))
    const denied = runner(f, { ledgerBinding: { name: 'ACCOUNT_LEDGER_MODE', type: 'secret_text' } })
    assert.equal(await denied.run(), 1); assert.deepEqual(f.calls, ['GET'])
    assert.equal(denied.files.has(RECEIPT_FILE), false); assert.equal(denied.files.has(SEALED_FILE), true)
    assert.equal(denied.stopped(), 1)
  }
})

test('visible nonlive ledger values and unsupported metadata never reach the account binding', async () => {
  for (const ledgerBinding of [{ name: 'ACCOUNT_LEDGER_MODE', type: 'plain_text', text: 'sandbox' },
    { name: 'ACCOUNT_LEDGER_MODE', type: 'plain_text', text: 'other' },
    { name: 'ACCOUNT_LEDGER_MODE', type: 'json', json: 'live' }, { name: 'OTHER_SECRET', type: 'secret_text' }]) {
    const r = runner(ledger(), { ledgerBinding }); assert.equal(await r.run(), 1)
    assert.deepEqual(r.f.calls, []); assert.equal(r.files.has(RECEIPT_FILE), false)
  }
})

test('outer lost acknowledgement, repeated invocation, foreign owner, failed cleanup and expiry never emit a dispatch receipt', async () => {
  for (const options of [{ lostOuterAck: true }, { foreignOwner: true }, { stopFailure: true }, { stale: true }]) {
    const r = runner(ledger(), options); assert.equal(await r.run(), 1, JSON.stringify(options)); assert.equal(r.files.has(RECEIPT_FILE), false)
    assert.equal(r.files.has(SEALED_FILE), true); assert.equal(r.output.at(-1).verified, false)
    if (options.lostOuterAck) { assert.deepEqual(r.requests, ['POST', 'GET']); assert.equal(unseal(r.files.get(SEALED_FILE)).bridge.state.committedCents, 2000) }
    if (options.foreignOwner) assert.deepEqual(r.f.calls, [])
  }
  const f = ledger(), first = runner(f); assert.equal(await first.run(), 0)
  const second = runner(f); assert.equal(await second.run(), 1); assert.equal(second.files.has(RECEIPT_FILE), false)
  assert.deepEqual(f.calls, ['GET', 'POST', 'GET', 'GET'])
})

test('explicit reservation refusal and internal acknowledgement loss produce encrypted evidence without a dispatch receipt', async () => {
  for (const failure of ['refused', 'lost']) {
    const f = ledger(); f.intercept((result, method) => {
      if (method !== 'POST') return result
      if (failure === 'lost') throw new Error('lost internal acknowledgement')
      return { status: 409, body: { reserved: false, code: 'OPERATOR_REQUEST_TERMS_CHANGED' } }
    })
    const r = runner(f); assert.equal(await r.run(), 1); assert.equal(r.files.has(RECEIPT_FILE), false)
    assert.equal(r.files.has(SEALED_FILE), true); assert.equal(f.calls.filter(method => method === 'POST').length, 1)
    assert.equal(unseal(r.files.get(SEALED_FILE)).verified, false)
  }
})

test('branch, rerun, wrong event, changed immutable context and pre-existing receipt stop before account requests', async () => {
  for (const change of [{ GITHUB_REF: 'refs/heads/unreviewed' }, { GITHUB_RUN_ATTEMPT: '2' }, { GITHUB_EVENT_NAME: 'push' },
    { GITHUB_REPOSITORY: 'somewhere/else' }, { GITHUB_SHA: 'c'.repeat(40) }]) {
    const r = runner(); assert.equal(await r.run(change), 1); assert.equal(r.files.has(RECEIPT_FILE), false); assert.deepEqual(r.f.calls, [])
  }
  const r = runner(); assert.equal(await r.run({}, { checkOutputs: async () => { throw new Error('exists') } }), 1); assert.deepEqual(r.f.calls, [])
})

test('private request file rejects symlinks, hardlinks, broad permissions and oversized content', async () => {
  const directory = await mkdtemp(join(tmpdir(), 'operator-bridge-test-')), path = join(directory, 'request.json')
  try {
    await writeFile(path, JSON.stringify(input()), { mode: 0o600 }); assert.deepEqual(await readPrivateRequest(path), input())
    await symlink(path, join(directory, 'symlink.json')); await assert.rejects(readPrivateRequest(join(directory, 'symlink.json')))
    await link(path, join(directory, 'hardlink.json')); await assert.rejects(readPrivateRequest(path)); await rm(join(directory, 'hardlink.json'))
    await chmod(path, 0o644); await assert.rejects(readPrivateRequest(path)); await chmod(path, 0o600)
    await writeFile(path, 'x'.repeat(8193)); await assert.rejects(readPrivateRequest(path))
  } finally { await rm(directory, { recursive: true, force: true }) }
})
