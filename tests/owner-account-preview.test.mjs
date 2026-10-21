import assert from 'node:assert/strict'
import { constants, createDecipheriv, createHash, generateKeyPairSync, privateDecrypt } from 'node:crypto'
import { readFile, stat } from 'node:fs/promises'
import test from 'node:test'
import { main, recipientKey, sealSnapshot, selectOwnerAccount, ownerBindingDiagnostics } from '../scripts/read-owner-account-preview.mjs'
import { ownerAccountSnapshot } from '../tools/owner_account_read/worker.mjs'

const UID = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'
const OTHER = 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb'
const HASH = createHash('sha256').update(UID).digest('hex')
const NOW = Date.parse('2026-10-21T07:00:00Z')
const PROOF = 'e'.repeat(64)
const scope = { uid: UID, proof: PROOF, expiresAt: NOW + 240000 }
const recipient = generateKeyPairSync('rsa', { modulusLength: 3072 })
const pem = recipient.publicKey.export({ format: 'pem', type: 'spki' })
const encoded = Buffer.from(pem).toString('base64')
const id = number => `00000000-0000-4000-8000-${String(number).padStart(12, '0')}`
const bindings = [
  { name: 'WORLDIFACT_ASTRA_PROJECT_BUDGET', type: 'plain_text', text: JSON.stringify({ accountId: UID, expiresAt: '2026-10-01T00:00:00Z' }) },
  { name: 'ACCOUNT_ENTITLEMENTS', type: 'durable_object_namespace', class_name: 'AccountEntitlements' },
  { name: 'ACCOUNT_LEDGER_MODE', type: 'plain_text', text: 'live' },
]
const env = {
  OWNER_ACCOUNT_READ_APPROVAL: 'OWNER-ACCOUNT-READ-ONLY', RECEIPT_PUBLIC_KEY_B64: encoded,
  GITHUB_REPOSITORY: 'teslaeco/WORLDIFACT', GITHUB_EVENT_NAME: 'workflow_dispatch', GITHUB_RUN_ATTEMPT: '1',
  GITHUB_REF: 'refs/heads/codex/owner-read', GITHUB_RUN_ID: '12345678', GITHUB_SHA: 'f'.repeat(40),
  CLOUDFLARE_ACCOUNT_ID: 'a'.repeat(32), CLOUDFLARE_API_TOKEN: 'inert-token-never-sent-to-cloudflare',
}
function funding({ after = false, unknown = false } = {}) {
  return { version: 1, readOnly: true, currency: 'USD', customerPoints: { status: 'known', balance: 1200, held: 250, available: 950 },
    providerBudget: { status: 'uninitialized', unreservedCents: null },
    jobs: { scanned: 2, partial: false, scanStatus: 'complete', states: { unknown: unknown ? 1 : 0 }, fundingEvidence: { unknownAmountRecords: unknown ? 1 : 0 } },
    paidMembershipLiability: { version: 1, jobs: 1, unresolvedJobs: 1, maximumLiabilityCents: 175 },
    pendingCostReviews: { version: 1, items: after ? [] : [{ id: id(1), channel: 'studio', model: 'astra', state: 'pending-cost', at: NOW - 1000, heldPoints: 250 }],
      nextCursor: after ? null : id(1), hasMore: !after, scanStatus: after ? 'complete' : 'partial' } }
}
function namespace({ endless = false, corrupt = false, unknown = false } = {}) {
  const calls = []; let generated = 0
  return { calls, idFromName(name) { assert.equal(name, 'account:v1:' + UID); return name }, get(name) {
    assert.equal(name, 'account:v1:' + UID)
    return { async fetch(request) {
      const url = new URL(request.url)
      calls.push({ path: url.pathname + url.search, method: request.method, ...(request.method === 'POST' ? { body: await request.json() } : {}) })
      assert.equal(request.headers.get('X-WORLDIFACT-Verified-Account'), UID)
      if (url.pathname === '/generation-v3/generation-funding') {
        const value = funding({ after: url.searchParams.has('pendingAfter'), unknown })
        if (corrupt) value.customerPoints.available++
        if (endless) value.pendingCostReviews = { version: 1, items: [], nextCursor: id(++generated), hasMore: true, scanStatus: 'partial' }
        return Response.json(value)
      }
      if (url.pathname === '/generation-v3/provider-reconciliation-pending')
        return Response.json({ ids: [id(2)], blueprintIds: [], nextCursor: null, hasMore: false })
      if (url.pathname === '/generation-v3/admin-history') return Response.json({ costsAreInvoices: false, history: [], truncated: false })
      throw new Error('Unexpected route must never execute')
    } }
  } }
}
function request(headers = { 'X-WORLDIFACT-Owner-Read-Proof': PROOF }, path = '/snapshot') {
  return new Request('https://preview.invalid' + path, { headers })
}
function decrypt(envelope) {
  const key = privateDecrypt({ key: recipient.privateKey, padding: constants.RSA_PKCS1_OAEP_PADDING, oaepHash: 'sha256' }, Buffer.from(envelope.wrappedKey, 'base64'))
  const decipher = createDecipheriv('aes-256-gcm', key, Buffer.from(envelope.iv, 'base64'))
  decipher.setAAD(Buffer.from(envelope.aad, 'base64')); decipher.setAuthTag(Buffer.from(envelope.tag, 'base64'))
  return JSON.parse(Buffer.concat([decipher.update(Buffer.from(envelope.ciphertext, 'base64')), decipher.final()]))
}

test('owner identity is pinned and conflicting or secret-only candidates fail before access', () => {
  assert.equal(selectOwnerAccount(bindings, HASH), UID)
  assert.throws(() => selectOwnerAccount(bindings), /OWNER_IDENTITY_UNAVAILABLE/)
  assert.throws(() => selectOwnerAccount([...bindings, { name: 'WORLDIFACT_ADMIN_ALLOCATION', type: 'plain_text', text: JSON.stringify({ accountId: OTHER }) }], HASH))
  assert.throws(() => selectOwnerAccount([{ name: 'WORLDIFACT_ADMIN_ALLOCATION', type: 'secret_text' }], HASH))
  assert.throws(() => selectOwnerAccount([...bindings, bindings[0]], HASH))
})

test('actual deployed grant selector names and Cloudflare JSON bindings identify only the pinned owner', () => {
  const names = ['WORLDIFACT_ASTRA_SUPPORT_ONCE', 'WORLDIFACT_ASTRA_SUPPLEMENTAL_GRANT', 'WORLDIFACT_ASTRA_REPAIRED_MCC_GRANT',
    'WORLDIFACT_OVERNIGHT_TEST_BUDGET', 'WORLDIFACT_ASTRA_PROJECT_BUDGET', 'WORLDIFACT_ADMIN_ALLOCATION']
  for (const name of names) {
    assert.equal(selectOwnerAccount([{ name, type: 'plain_text', text: JSON.stringify({ accountId: UID.toUpperCase(), expiresAt: '2026-10-01T00:00:00Z' }) }], HASH), UID)
    assert.equal(selectOwnerAccount([{ name, type: 'json', json: { accountId: UID } }], HASH), UID)
    assert.equal(selectOwnerAccount([{ name, type: 'json', json: JSON.stringify({ accountId: UID }) }], HASH), UID)
    assert.throws(() => selectOwnerAccount([...bindings, { name, type: 'json', json: { accountId: OTHER } }], HASH))
  }
  for (const name of ['OWNER_POINTS_GRANT', 'WORLDIFACT_OWNER_POINTS_GRANT', 'UNRELATED_SETTING'])
    assert.throws(() => selectOwnerAccount([{ name, type: 'plain_text', text: JSON.stringify({ accountId: UID }) }], HASH))
})

test('email-only, empty and masked settings cannot manufacture owner identity or override conflicting visible IDs', () => {
  const email = { name: 'WORLDIFACT_ASTRA_REPAIRED_MCC_GRANT', type: 'plain_text', text: JSON.stringify({ accountEmail: 'inert@example.test' }) }
  assert.throws(() => selectOwnerAccount([email], HASH))
  assert.equal(selectOwnerAccount([...bindings, email], HASH), UID)
  assert.equal(selectOwnerAccount([...bindings, { name: 'WORLDIFACT_ASTRA_SUPPORT_ONCE', type: 'plain_text', text: '' }], HASH), UID)
  assert.equal(selectOwnerAccount([...bindings, { name: 'WORLDIFACT_ASTRA_SUPPORT_ONCE', type: 'secret_text' }], HASH), UID)
  for (const json of [null, [], { accountId: UID, accountEmail: 'inert@example.test' }, { accountId: UID, padding: 'x'.repeat(4096) }])
    assert.throws(() => selectOwnerAccount([{ name: 'WORLDIFACT_ADMIN_ALLOCATION', type: 'json', json }], HASH))
  assert.throws(() => selectOwnerAccount([{ name: 'WORLDIFACT_ADMIN_ALLOCATION', type: 'json', value: { accountId: UID } }], HASH))
})

test('wrong owner, expired proof, arbitrary path and unsigned requests cannot touch a ledger', async () => {
  const denied = { get() { assert.fail('No ledger access permitted') }, idFromName() { assert.fail('No ledger access permitted') } }
  for (const [req, input, options] of [
    [request({}), scope, {}], [request(undefined, '/reserve'), scope, {}],
    [request(), { ...scope, expiresAt: NOW }, {}], [request(), scope, { ownerHash: 'b'.repeat(64) }],
  ]) assert.equal((await ownerAccountSnapshot(req, denied, input, { now: () => NOW, ownerHash: HASH, ...options })).status, 403)
})

test('actual reader scans existing held jobs with only allowlisted read operations and retains unknown costs', async () => {
  const store = namespace()
  const response = await ownerAccountSnapshot(request(), store, scope, { now: () => NOW, ownerHash: HASH })
  assert.equal(response.status, 200)
  const value = await response.json()
  assert.equal(value.snapshotComplete, true)
  assert.equal(value.historicalLiabilitiesFullyKnown, false)
  assert.deepEqual(value.latestFunding.customerPoints, { status: 'known', balance: 1200, held: 250, available: 950 })
  assert.equal(value.latestFunding.providerBudget.unreservedCents, null)
  assert.equal(value.latestFunding.paidMembershipLiability.unresolvedJobs, 1)
  assert.equal(value.heldJobs[0].heldPoints, 250)
  assert.equal(value.heldScan.pages, 2)
  assert.deepEqual(value.pendingStudioIds, [id(2)])
  assert.deepEqual(store.calls.filter(call => call.method === 'POST'), [{ path: '/generation-v3/provider-reconciliation-pending', method: 'POST', body: { cursor: null } }])
  assert.ok(!JSON.stringify(value).includes(UID))
})

test('bounded scans distinguish missing pages from enumerated historical cost uncertainty', async () => {
  for (const options of [{ endless: true }, { unknown: true }]) {
    const store = namespace(options)
    const response = await ownerAccountSnapshot(request(), store, scope, { now: () => NOW, ownerHash: HASH })
    assert.equal(response.status, 200)
    const value = await response.json()
    assert.equal(value.snapshotComplete, !options.endless)
    assert.equal(value.historicalLiabilitiesFullyKnown, false)
    if (options.endless) { assert.equal(value.heldScan.pages, 16); assert.equal(value.heldScan.complete, false) }
    assert.ok(store.calls.length <= 35)
  }
})

test('inconsistent point balance fails closed without returning financial data', async () => {
  const response = await ownerAccountSnapshot(request(), namespace({ corrupt: true }), scope, { now: () => NOW, ownerHash: HASH })
  assert.equal(response.status, 503)
  assert.deepEqual(await response.json(), { error: 'ACCOUNT_READ_UNAVAILABLE' })
})

test('sealed snapshots use authenticated encryption and reveal no private balances or IDs', () => {
  const payload = { balance: 950, job: id(1), uid: UID }
  const sealed = sealSnapshot(payload, recipientKey(encoded))
  assert.deepEqual(decrypt(sealed), payload)
  assert.ok(!JSON.stringify(sealed).includes(UID))
  assert.notEqual(sealSnapshot(payload, recipient.publicKey).iv, sealed.iv)
  const tampered = { ...sealed, tag: Buffer.alloc(16).toString('base64') }
  assert.throws(() => decrypt(tampered))
})

async function run({ badRead = false, badStop = false, badOwner = false, settingsBindings } = {}) {
  const written = new Map(), outputs = []; let stopped = 0, configPath, entryPath, started = 0
  const result = await main(env, { ownerHash: HASH, now: () => NOW, stopTimeoutMs: 10,
    fetcher: async (url, options) => {
      assert.equal(url, `https://api.cloudflare.com/client/v4/accounts/${env.CLOUDFLARE_ACCOUNT_ID}/workers/scripts/worldifact/settings`)
      assert.equal(options.method, 'GET'); assert.equal(options.redirect, 'error')
      return Response.json({ success: true, result: { bindings: settingsBindings ?? (badOwner ? [{ ...bindings[0], text: JSON.stringify({ accountId: OTHER }) }, ...bindings.slice(1)] : bindings) } })
    },
    startPreview: async (entry, options) => {
      started++; configPath = options.config; entryPath = entry
      const config = JSON.parse(await readFile(configPath, 'utf8')), source = await readFile(entry, 'utf8')
      assert.equal((await stat(entry)).mode & 0o777, 0o600)
      assert.equal((await stat(configPath)).mode & 0o777, 0o600)
      assert.equal(config.vars, undefined); assert.equal(config.migrations, undefined)
      assert.deepEqual(config.durable_objects.bindings, [{ name: 'ACCOUNT_ENTITLEMENTS', class_name: 'AccountEntitlements', script_name: 'worldifact' }])
      assert.equal(options.local, false); assert.equal(options.logLevel, 'none')
      assert.ok(!JSON.stringify(config).includes(UID)); assert.ok(!source.includes(env.CLOUDFLARE_API_TOKEN))
      const injected = JSON.parse(source.match(/const scope=(.*);\n/)[1])
      return { fetch: async (url, init) => {
        assert.equal(url, '/snapshot')
        if (badRead) throw new Error('PRIVATE ERROR ' + UID)
        return ownerAccountSnapshot(new Request('https://preview.invalid' + url, init), namespace(), injected, { now: () => NOW, ownerHash: HASH })
      }, stop: async () => { stopped++; if (badStop === 'hang') return new Promise(() => {}); if (badStop) throw new Error('PRIVATE CLEANUP ERROR') } }
    },
    persist: async (name, data) => { assert.ok(!written.has(name)); written.set(name, data) }, output: value => outputs.push(value),
  })
  if (configPath) await assert.rejects(stat(configPath))
  if (entryPath) await assert.rejects(stat(entryPath))
  return { result, written, outputs, stopped, started }
}

test('runner keeps credentials private, tears down preview, then emits sealed snapshot and same-run status', async () => {
  const value = await run()
  assert.equal(value.result, 0); assert.equal(value.stopped, 1)
  assert.deepEqual(value.outputs, [{ verified: true, encrypted: true }])
  const status = value.written.get('owner-account-read-status.json')
  assert.equal(status.githubRunId, env.GITHUB_RUN_ID); assert.equal(status.githubSha, env.GITHUB_SHA)
  assert.equal(status.ownerScopeSha256, HASH); assert.equal(status.snapshotComplete, true)
  assert.ok(!JSON.stringify(status).includes(UID)); assert.ok(!JSON.stringify(status).includes('950'))
  const snapshot = decrypt(value.written.get('owner-account-snapshot.sealed.json'))
  assert.equal(snapshot.latestFunding.customerPoints.available, 950)
  assert.equal(snapshot.readNamespace, 'account:v1'); assert.equal(snapshot.ledgerModeEvidence, 'live'); assert.equal(snapshot.runtimeAdmissionVerified, false)
})

test('documented secret ledger binding permits only a fixed-namespace read and never claims runtime admission was verified', async () => {
  const masked = { name: 'ACCOUNT_LEDGER_MODE', type: 'secret_text', text: 'PRIVATE_SECRET_VALUE_MUST_NOT_BE_READ' }
  const value = await run({ settingsBindings: [bindings[0], bindings[1], masked] })
  assert.equal(value.result, 0); assert.equal(value.started, 1); assert.equal(value.stopped, 1)
  assert.deepEqual(value.outputs, [{ verified: true, encrypted: true }])
  const snapshot = decrypt(value.written.get('owner-account-snapshot.sealed.json'))
  assert.equal(snapshot.readNamespace, 'account:v1')
  assert.equal(snapshot.ledgerModeEvidence, 'secret-runtime-unverified')
  assert.equal(snapshot.runtimeAdmissionVerified, false)
  assert.equal(snapshot.latestFunding.customerPoints.available, 950)
  assert.ok(!JSON.stringify(snapshot).includes(masked.text))
  assert.equal(ownerBindingDiagnostics([masked], HASH).ledgerMode, 'secret-runtime-unverified')
  for (const text of ['sandbox', 'unknown-mode']) {
    const denied = await run({ settingsBindings: [bindings[0], bindings[1], { ...bindings[2], text }] })
    assert.equal(denied.result, 1); assert.equal(denied.started, 0)
    assert.equal(decrypt(denied.written.get('owner-account-snapshot.sealed.json')).phase, 'LEDGER_MODE')
  }
})

test('failed read or cleanup cannot create an admission status or expose private error messages', async () => {
  for (const options of [{ badRead: true }, { badStop: true }, { badStop: 'hang' }, { badOwner: true }]) {
    const value = await run(options)
    assert.equal(value.result, 1)
    assert.equal(value.written.has('owner-account-read-status.json'), false)
    assert.deepEqual(value.outputs, [{ verified: false, encrypted: true, failurePhase: options.badOwner ? 'OWNER_IDENTITY' : options.badStop ? 'STOP_PREVIEW' : 'READ_ACCOUNT' }])
    assert.equal(value.stopped, options.badOwner ? 0 : 1)
    assert.ok(!JSON.stringify(value.outputs).includes('PRIVATE'))
    const failure = decrypt(value.written.get('owner-account-snapshot.sealed.json'))
    assert.equal(failure.verified, false)
    assert.equal(failure.phase, options.badOwner ? 'OWNER_IDENTITY' : options.badStop ? 'STOP_PREVIEW' : 'READ_ACCOUNT')
    assert.ok(!JSON.stringify(failure).includes('PRIVATE'))
  }
})

test('encrypted binding diagnostics distinguish identity, namespace and ledger failures without raw identities or settings', async () => {
  for (const [phase, settingsBindings] of [
    ['OWNER_IDENTITY', [{ name: 'WORLDIFACT_ASTRA_SUPPORT_ONCE', type: 'secret_text', text: 'PRIVATE_SECRET_NEVER_READ' }, ...bindings.slice(1)]],
    ['ACCOUNT_BINDING', [bindings[0], { ...bindings[1], script_name: 'PRIVATE_SCRIPT' }, bindings[2]]],
    ['LEDGER_MODE', [bindings[0], bindings[1], { ...bindings[2], text: 'sandbox' }]],
  ]) {
    const value = await run({ settingsBindings })
    assert.deepEqual(value.outputs, [{ verified: false, encrypted: true, failurePhase: phase }])
    assert.equal(value.started, 0); assert.equal(value.written.has('owner-account-read-status.json'), false)
    const failure = decrypt(value.written.get('owner-account-snapshot.sealed.json'))
    assert.equal(failure.phase, phase); assert.equal(failure.bindingDiagnostics.bindingsShapeValid, true)
    assert.ok(!JSON.stringify(value.outputs).includes('bindingDiagnostics'))
    for (const text of [UID, OTHER, 'PRIVATE_SCRIPT', 'PRIVATE_SECRET_NEVER_READ']) assert.ok(!JSON.stringify(failure).includes(text))
    if (phase === 'ACCOUNT_BINDING') {
      assert.equal(failure.bindingDiagnostics.accountBinding.scriptMatches, false)
      assert.equal(failure.bindingDiagnostics.selectors[0].candidateSha256, HASH)
    }
    if (phase === 'LEDGER_MODE') assert.equal(failure.bindingDiagnostics.ledgerMode, 'sandbox')
  }
  const diagnostics = ownerBindingDiagnostics([{ name: 'WORLDIFACT_ASTRA_SUPPORT_ONCE', type: 'json', json: { accountEmail: 'private@example.test' } }], HASH)
  assert.equal(diagnostics.selectors[0].emailOnly, true); assert.equal(diagnostics.selectors[0].candidateSha256, null)
  assert.ok(!JSON.stringify(diagnostics).includes('private@example.test'))
})

test('invalid recipient and untrusted workflow context fail before credentials or remote operations are used', async () => {
  for (const changed of [{ RECEIPT_PUBLIC_KEY_B64: 'invalid' }, { GITHUB_EVENT_NAME: 'pull_request' }, { GITHUB_RUN_ATTEMPT: '2' }]) {
    const outputs = []
    const result = await main({ ...env, ...changed }, { ownerHash: HASH,
      fetcher: () => assert.fail('No API call permitted'), startPreview: () => assert.fail('No preview permitted'),
      persist: async (name, envelope) => {
        assert.equal(name, 'owner-account-snapshot.sealed.json')
        const failure = decrypt(envelope)
        assert.equal(failure.verified, false); assert.equal(failure.phase, 'VALIDATE_CONTEXT')
      },
      output: value => outputs.push(value),
    })
    assert.equal(result, 1); assert.equal(outputs[0].verified, false)
  }
})
