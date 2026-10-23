import assert from 'node:assert/strict'
import test from 'node:test'
import {
  OWNER_REQUESTED_STORAGE_PLANS, PROPOSED_SAFE_ALTERNATIVES, MODEL_COMPONENT_POINTS,
  evaluateStorageBundle, quoteGeneration, type VerifiedWorldCost,
  POINT_PACK_USD_CENTS, POINT_PACK_COUNT,
} from '../server/worldifactCommercialPricingV3.ts'

const now=1792731000000
const world=(overrides: Partial<VerifiedWorldCost> = {}): VerifiedWorldCost => ({
  source:'trusted-server-priced-openai-and-runpod-maximum', model:'astra',
  geometryBytes:150_000_000, textureBytes:150_000_000,
  includeGeometry:true,includeTexture:true,kind:'game-world',
  maxExternalCostCents:100,quoteIssuedAt:now-1000,approvedSpecialWorld:false,...overrides,
})

test('owner prices: 10 GB can pass but 100 GB / 1 TB with requested bonus points lose money',()=>{
  const p=OWNER_REQUESTED_STORAGE_PLANS.map(evaluateStorageBundle)
  assert.deepEqual(p.map(x=>x.totalGb),[10,100,1000,1_000_000])
  assert.equal(p[0].status,'MODELED_FLOOR_PASS_NOT_BILLING_APPROVED')
  assert.equal(p[1].status,'BELOW_MODELED_COST_FLOOR')
  assert.equal(p[2].status,'BELOW_MODELED_COST_FLOOR')
  assert.equal(p[3].status,'CUSTOM_ENTERPRISE_REFUSE_PUBLIC_CHECKOUT')
  assert.equal(p[1].modeledMinPriceCents,15000)
  assert.equal(p[2].modeledMinPriceCents,149182)
  assert.equal(p[3].r2YearReserveCents,18_000_000)
  assert.equal(p[3].modeledMinPriceCents,33_891_000)
  assert.ok(p.every(x=>x.actualProviderInvoicesVerified===false && x.stripeLivePricesCreated===false))
})
test('economically safer alternatives preserve either requested price or requested bonus credits',()=>{
  assert.equal(PROPOSED_SAFE_ALTERNATIVES.length,5)
  for(const spec of PROPOSED_SAFE_ALTERNATIVES) {
    const q=evaluateStorageBundle(spec)
    assert.equal(q.status,'MODELED_FLOOR_PASS_NOT_BILLING_APPROVED',spec.id)
    assert.ok(q.cashAfterReservesCents>=0)
  }
  assert.equal(POINT_PACK_USD_CENTS,2999)
  assert.equal(POINT_PACK_COUNT,1500)
})
test('model and texture component bases reproduce requested Astra Sol 6.1 Luna points',()=>{
  assert.deepEqual(MODEL_COMPONENT_POINTS,{
    astra:{geometry:120,texture:80},
    sol:{geometry:50,texture:30},
    luna:{geometry:15,texture:10},
  })
  const models=['astra','sol','luna'] as const
  for(const name of models) {
    const q=quoteGeneration(world({kind:'single-model',model:name,
      geometryBytes:4_000_000,textureBytes:3_000_000,maxExternalCostCents:0}),now)
    assert.equal(q.componentMinimumPoints,
      MODEL_COMPONENT_POINTS[name].geometry+MODEL_COMPONENT_POINTS[name].texture)
    assert.equal(q.worldSizeFloorPoints,0)
    assert.equal(q.status,'QUOTE_ONLY_REQUIRES_CUSTOMER_CONFIRMATION_AND_FUNDED_PROVIDER_ADMISSION')
    assert.equal(q.pointsReserved,false)
  }
})
test('size-based 300 MB / 3 GB / 20 GB / 30 GB world quote is linear 200 points per 300 MB',()=>{
 const cases=[[300_000_000,200],[3_000_000_000,2000],[20_000_000_000,13334],[30_000_000_000,20000]] as const
 for(const [bytes,points] of cases) {
  const q=quoteGeneration(world({geometryBytes:Math.floor(bytes/2),
    textureBytes:Math.ceil(bytes/2),maxExternalCostCents:0}),now)
  assert.equal(q.worldSizeFloorPoints,points)
  assert.equal(q.quotedPoints,points)
  assert.equal(q.status,'EXPLICIT_COST_AND_SPECIAL_WORLD_APPROVAL_REQUIRED')
  assert.equal(q.providerRequested,false)
  assert.equal(q.artifactPersisted,false)
 }
})
test('real priced GPU and token upper bound can raise customer points above naive bytes multiplier',()=>{
 const q=quoteGeneration(world({maxExternalCostCents:250_00}),now)
 assert.ok(q.fundingFloorPoints>q.worldSizeFloorPoints)
 assert.equal(q.quotedPoints,q.fundingFloorPoints)
 assert.equal(q.status,'EXPLICIT_COST_AND_SPECIAL_WORLD_APPROVAL_REQUIRED')
 assert.equal(q.stripePricesUpdated,false)
})
test('no provider quote or oversize, stale timestamp, unsupported model or zero bytes can be accepted',()=>{
 const bad: Partial<VerifiedWorldCost>[] = [
  {source:'untrusted' as VerifiedWorldCost['source']},
  {model:'fake' as VerifiedWorldCost['model']},
  {quoteIssuedAt:now-6*60_000},
  {maxExternalCostCents:-1},
  {geometryBytes:0},
  {textureBytes:0},
  {geometryBytes:31_000_000_000,textureBytes:10},
  {geometryBytes:-1},
 ]
 for(const b of bad) assert.throws(()=>quoteGeneration(world(b),now))
 assert.throws(()=>quoteGeneration(world({kind:'single-model',geometryBytes:300_000_000,
     textureBytes:20_000_000}),now),/LARGE_OUTPUT/)
 assert.throws(()=>evaluateStorageBundle({id:'invalid',totalGb:-1,monthlyCents:0,bonusPoints:0}))
})
