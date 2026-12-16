import test from 'node:test'
import assert from 'node:assert/strict'
import { AccountEntitlements, type EntitlementStorage } from '../server/entitlements.ts'
import { boundBlueprintProviderModel } from '../server/blueprintModelBinding.ts'
import { BLUEPRINT_CATALOG, MODEL_CATALOG } from '../src/lib/modelCatalog.ts'
import { assetSpecForBlueprint, demoBlueprint } from '../src/lib/blueprint.ts'
import { handle, type Env } from '../server/worker.ts'

const fingerprint = 'a'.repeat(64)
function fixture() {
  const saved = new Map<string, unknown>()
  let queue: Promise<unknown> = Promise.resolve()
  const storage: EntitlementStorage = {
    async get<T>(key: string) { return structuredClone(saved.get(key)) as T | undefined },
    async put(key, value) { saved.set(key, structuredClone(value)) },
    async transaction<T>(callback: (storage: EntitlementStorage) => Promise<T>) {
      const result = queue.then(() => callback(storage)); queue = result.catch(() => {}); return result
    },
  }
  const account = new AccountEntitlements({ storage }, { ENABLE_ASTRA_PLANS: 'true' })
  const call = async (path: string, body: unknown) => {
    const response = await account.fetch(new Request('https://entitlement.internal' + path, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    }))
    return { status: response.status, body: await response.json() as Record<string, unknown> }
  }
  return { saved, call }
}
function result(id: string, model: string) {
  const blueprint = demoBlueprint('A small blue tower')
  return { mode: 'LIVE', provenance: 'GENERATED', blueprint, assetSpec: assetSpecForBlueprint(blueprint), requestId: id, model,
    limitation: 'Inert migration fixture. No provider request.',
    delivery: { kind: 'procedural-blueprint', referenceCount: 0, fallbackUsed: false },
    evidence: { providerResponseId: 'resp_astra63_fixture', receivedAt: new Date().toISOString(), blueprintSha256: 'b'.repeat(64), inputTokens: 100, outputTokens: 50, totalTokens: 150 } }
}
const reservation = (id: string) => ({ id, profile: 'slow', model: 'astra', fingerprint, channel: 'blueprint', blueprintDispatch: 'fenced-v1' })


test('Astra 6.3 binds only new blueprint receipts and rejects mismatched results', async () => {
  assert.equal(BLUEPRINT_CATALOG.astra.model, 'gpt-6.3-astra')
  assert.equal(MODEL_CATALOG.astra.model, 'gpt-6-astra')
  assert.equal(boundBlueprintProviderModel({profile:'slow'}), 'gpt-6-astra')
  assert.equal(boundBlueprintProviderModel({profile:'fast',blueprintProviderModel:'gpt-6.3-astra'}), null)
  const f = fixture(), id = crypto.randomUUID()
  await f.call('/grant', { id: 'in_astra63', credits: 4500, subscriptionId: 'sub_Astra63' })
  await f.call('/subscription', {id:'sub_Astra63', until:Date.now()+86_400_000, active:true, revision:1, plan:'pro', grantId:'in_astra63'})
  const reserved = await f.call('/reserve', { ...reservation(id), providerModel: 'gpt-6.3-astra' })
  assert.equal(reserved.status, 200)
  assert.equal(reserved.body.providerModel, 'gpt-6.3-astra')
  assert.equal(reserved.body.cost, 250)
  assert.equal((await f.call('/blueprint-complete', {id,result:result(id,'gpt-6-astra')})).body.saved, false)
  assert.equal((await f.call('/blueprint-complete', {id,result:result(id,'gpt-6.3-astra')})).body.saved, true)
  assert.equal(f.saved.get('balance'),4250)
})
test('new health with an inert key, no provider calls', async () => {
  const env: Env = { OPENAI_MODEL: 'gpt-6.3-astra', OPENAI_API_KEY: 'inert-test-only', ENABLE_PAID_GENERATION: 'true', PUBLIC_PILOT: 'true', GENERATION_REQUEST_LIMIT: 'unlimited',
    GENERATION_LIMITER: { async limit() { return { success: true } } },
    GENERATION_BUDGET: { idFromName: value => value, get: () => ({ async fetch() { return Response.json({ used: 0, unlimited: true, limit: null, remaining: null, enabled: true }) } }) } }
  const health = await (await handle(new Request('https://worldifact.test/api/health'), env, async () => { throw Error('unexpected request') })).json() as Record<string, unknown>
  assert.equal(health.model,'gpt-6.1-sol')
  assert.equal(health.qualityModel,'gpt-6.3-astra')
  assert.equal(health.astraBlueprintReady,false)
})
