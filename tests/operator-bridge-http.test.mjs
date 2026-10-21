import test from 'node:test'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { fileURLToPath } from 'node:url'
import { build } from 'esbuild'
import { Miniflare, convertV4MiniflareOptions } from 'miniflare'
import { RUN_ID, APPROVAL_ID, IMAGE } from '../tools/operator_budget_bridge/worker.mjs'

// Native workerd behind real loopback HTTP, with synthetic owner identity and
// an inert namespace. Every outbound fetch is intercepted; no live DO, account,
// provider, reservation, or model import is available in this fixture.
const UID = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'
const FOREIGN = 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb'
const OWNER = createHash('sha256').update(UID).digest('hex')
const PROOF = 'd'.repeat(64), NOW = Date.parse('2026-10-21T12:00:00.000Z')
const bridges = [
  { name: 'budget', method: 'POST', path: '/reserve', proofHeader: 'X-WORLDIFACT-Operator-Budget-Proof', denied: 'OPERATOR_BRIDGE_DENIED', phase: 'READ_BEFORE' },
  { name: 'import', method: 'POST', path: '/import', proofHeader: 'X-WORLDIFACT-Operator-Import-Proof', denied: 'OPERATOR_IMPORT_DENIED', phase: 'READ_BUDGET' },
  { name: 'recovery', method: 'GET', path: '/budget', proofHeader: 'X-WORLDIFACT-Recovery-Budget-Proof' },
]

async function runtime(t, uid = UID, ledgerStatus = 503) {
  const common = { uid, proof: PROOF, expiresAt: NOW + 180000 }
  const budgetScope = { ...common, jobExpiresAt: NOW + 3600000,
    terms: { runId: RUN_ID, approvalId: APPROVAL_ID, jobId: '12345678-1234-4123-8123-123456789abc',
      fingerprint: 'f'.repeat(64), image: IMAGE, scope: OWNER, capCents: 2000,
      breakdown: { planningCents: 0, imageCents: 0, gpuCents: 600, storageCents: 1400, transferCents: 0 } } }
  const importScope = { ...common, expectedResultSha256: 'a'.repeat(64) }
  const bundle = await build({ stdin: {
    contents: `import { operatorBudgetBridge } from './tools/operator_budget_bridge/worker.mjs';
      import { operatorImportBridge } from './tools/operator_import_bridge/worker.mjs';
      import { recoveryBudgetBridge } from './tools/general3d_recovery_budget/worker.mjs';
      const budgetScope=${JSON.stringify(budgetScope)}, importScope=${JSON.stringify(importScope)}, recoveryScope=${JSON.stringify(common)};
      export default { async fetch(request) {
        const bodyPresent=request.body!==null, contentLength=request.headers.get('content-length'), calls=[], redirectModes=[];
        const namespace={idFromName(name){calls.push('idFromName');if(name!==${JSON.stringify('account:v1:' + UID)})throw Error('Wrong fixture owner');return name},
          get(){calls.push('get');return {async fetch(inner){
            calls.push(inner.method+' '+new URL(inner.url).pathname);
            redirectModes.push(inner.redirect);
            return Response.json({fixture:'inert-ledger-read-refusal'},{status:${ledgerStatus},headers:{Location:'https://forbidden.invalid/never-follow'}});
          }}}};
        const options={ownerHash:${JSON.stringify(OWNER)},now:()=>${NOW}};
        const response=await (new URL(request.url).pathname==='/budget'
          ? recoveryBudgetBridge(request,namespace,recoveryScope,options)
          : new URL(request.url).pathname==='/import'
          ? operatorImportBridge(request,namespace,importScope,options)
          : operatorBudgetBridge(request,namespace,budgetScope,options));
        return Response.json({bodyPresent,contentLength,calls,redirectModes,result:await response.json()},{status:response.status});
      }};`,
    resolveDir: fileURLToPath(new URL('..', import.meta.url)), sourcefile: 'operator-bridge-http-fixture.mjs',
  }, bundle: true, write: false, format: 'esm', platform: 'neutral' })
  const outbound = []
  const mf = new Miniflare(convertV4MiniflareOptions({ modules: true, compatibilityDate: '2026-09-14', cf: false, port: 0,
    script: bundle.outputFiles[0].text,
    outboundService: async request => { outbound.push(request.url); return new Response('Outbound requests disabled', { status: 503 }) },
  }))
  t.after(async () => { await mf.dispose(); assert.deepEqual(outbound, []) })
  const origin = await mf.ready
  return async (bridge, init = {}) => {
    const response = await fetch(new URL(bridge.path, origin), { method: bridge.method, ...init,
      headers: { [bridge.proofHeader]: PROOF, ...init.headers }, redirect: 'error' })
    return { status: response.status, ...await response.json() }
  }
}

for (const bridge of bridges.filter(value => value.method === 'POST')) {
  test(`${bridge.name}: empty POST over actual HTTP has a non-null body and reaches only the fixed account GET`, async t => {
    const call = await runtime(t)
    for (const init of [{}, { body: '' }, { body: new ReadableStream({ start(controller) { controller.close() } }), duplex: 'half' }]) {
      const response = await call(bridge, init)
      assert.equal(response.bodyPresent, true, 'Native HTTP transport exposes an empty readable body')
      assert.equal(response.status, 503, 'The inert account read deliberately refuses admission')
      assert.equal(response.result.phase, bridge.phase)
      assert.equal(response.result.error, undefined)
      assert.deepEqual(response.calls, ['idFromName', 'get', 'GET /operator-run-budget'])
      assert.equal(response.result.postAttempted, false)
    }
  })

  test(`${bridge.name}: nonempty and wrong-proof HTTP requests are denied before any account access`, async t => {
    const call = await runtime(t)
    for (const init of [{ body: 'caller-controlled terms' },
      { body: new ReadableStream({ start(controller) { controller.enqueue(new Uint8Array([1])); controller.close() } }), duplex: 'half' },
      { headers: { [bridge.proofHeader]: 'wrong-proof' } }]) {
      const response = await call(bridge, init)
      assert.equal(response.status, 403)
      assert.equal(response.result.error, bridge.denied)
      assert.deepEqual(response.calls, [])
    }
  })

  test(`${bridge.name}: a forged owner with a valid proof and empty HTTP body cannot access the account`, async t => {
    const call = await runtime(t, FOREIGN), response = await call(bridge)
    assert.equal(response.bodyPresent, true)
    assert.equal(response.status, 403)
    assert.equal(response.result.error, bridge.denied)
    assert.deepEqual(response.calls, [])
  })
}

test('recovery: real HTTP GET reaches only the fixed account read while forged owner and wrong proof fail closed', async t => {
  const bridge = bridges[2], call = await runtime(t), response = await call(bridge)
  assert.equal(response.status, 503)
  assert.deepEqual(response.calls, ['idFromName', 'get', 'GET /operator-run-budget'])
  assert.deepEqual(response.result, { verified: false, readOnly: true })
  const denied = await call(bridge, { headers: { [bridge.proofHeader]: 'wrong-proof' } })
  assert.equal(denied.status, 403); assert.deepEqual(denied.calls, [])
  const foreignCall = await runtime(t, FOREIGN), foreign = await foreignCall(bridge)
  assert.equal(foreign.status, 403); assert.deepEqual(foreign.calls, [])
})

for (const bridge of bridges) {
  test(`${bridge.name}: internal redirects use native manual mode and never authorize or follow a 3xx response`, async t => {
    for (const status of [301, 302, 303, 307, 308]) {
      await t.test(String(status), async subtest => {
        const call = await runtime(subtest, UID, status), response = await call(bridge)
        assert.equal(response.status, 503)
        assert.deepEqual(response.calls, ['idFromName', 'get', 'GET /operator-run-budget'])
        assert.deepEqual(response.redirectModes, ['manual'])
        assert.equal(response.result.verified === true || response.result.fresh === true, false)
      })
    }
  })
}
