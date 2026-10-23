import test from 'node:test'
import assert from 'node:assert/strict'
import {
  GB, TB, STORAGE_PRICES, STORAGE_UNITS_PER_GB_MONTH, STORAGE_PRICE_METER_IS_GENERATION_CREDITS,
  GENERATION_POINTS_PER_300MB, MAX_INDIVIDUAL_WORLD_PART_BYTES, MAX_SPECIAL_WORLD_BUNDLE_BYTES,
  CHECKOUT_ENABLED, PROPOSED_MODEL_POINT_PRICES, storagePriceAudit, storageDollarsPerUnit,
  modelSizePoints, worldBundleQuote, minimumFundedGenerationPoints,
} from '../src/lib/worldifactEnterprisePrices.ts'

test('no proposed storage or model price may activate payment or customer entitlements',()=>{
  assert.equal(CHECKOUT_ENABLED,false)
  assert.equal(STORAGE_PRICE_METER_IS_GENERATION_CREDITS,false)
  assert.equal(STORAGE_UNITS_PER_GB_MONTH,80)
  assert.ok(STORAGE_PRICES.every(p=>p.checkoutReady===false))
  assert.deepEqual(STORAGE_PRICES.map(p=>p.storageUnitsPerMonth),
    [400,800,8000,80000,800000,8000000,80000000])
})
test('monthly storage tier values are exact; 1 PB malformed requested retail is quote-only',()=>{
  assert.deepEqual(STORAGE_PRICES.map(p=>p.totalGb),
    [5,10,100,1000,10000,100000,1000000])
  assert.deepEqual(STORAGE_PRICES.map(p=>p.monthlyUsdCents),
    [0,2990,9999,49999,499999,4999999,null])
  assert.equal(TB,1000*GB)
  assert.equal(storageDollarsPerUnit(STORAGE_PRICES[1]),29.9/800)
  assert.equal(storageDollarsPerUnit(STORAGE_PRICES[2]),99.99/8000)
  assert.notEqual(storageDollarsPerUnit(STORAGE_PRICES[1]),storageDollarsPerUnit(STORAGE_PRICES[2]),
    'storage units are quota meters, not fungible fiat / AI cash')
  assert.equal(storageDollarsPerUnit(STORAGE_PRICES[6]),null)
})
test('all explicit storage offers cover R2 and conservative fee/opex/risk/30% target reserves on a fully used tier',()=>{
  for(const tier of STORAGE_PRICES.slice(1,-1)){
    const q=storagePriceAudit(tier)
    assert.equal(q.r2MonthlyUsdCents,Math.ceil(tier.totalGb*1.5))
    assert.equal(q.modeledMarginTargetMet,true)
    assert.ok(q.modeledAmountRemainingCents!==null && q.modeledAmountRemainingCents>0)
    assert.equal(q.quoteOnly,true)
  }
  assert.equal(storagePriceAudit(STORAGE_PRICES[6]).modeledMarginTargetMet,false)
})
test('model/texture starting points match owner request but are NOT approved GPU costs',()=>{
  assert.deepEqual(Object.values(PROPOSED_MODEL_POINT_PRICES).map(p=>[p.model3d,p.texture]),
    [[120,80],[50,30],[15,10]])
  assert.equal(GENERATION_POINTS_PER_300MB,200)
  assert.equal(modelSizePoints(300_000_000),200)
  assert.equal(modelSizePoints(3*GB),2000)
  assert.equal(modelSizePoints(20*GB),13334)
  assert.throws(()=>modelSizePoints(30*GB),/SIZE_NEEDS_ENTERPRISE_QUOTE/)
})
test('one 10GB map plus 10GB textures is a valid QUOTE but blocked for actual current upload',()=>{
  assert.equal(MAX_INDIVIDUAL_WORLD_PART_BYTES,20*GB)
  assert.equal(MAX_SPECIAL_WORLD_BUNDLE_BYTES,20*GB)
  const w=worldBundleQuote('astra',10*GB,10*GB)
  assert.equal(w.modelPoints,120)
  assert.equal(w.texturePoints,80)
  assert.equal(w.totalBytes,20*GB)
  assert.equal(w.proposedMinimumPoints,13334)
  assert.equal(w.canStartPaidJob,false)
  assert.equal(w.costVerificationRequired,true)
  assert.throws(()=>worldBundleQuote('astra',11*GB,10*GB),/WORLD_BUNDLE_EXCEEDS_20_GB/)
  assert.throws(()=>worldBundleQuote('astra',0,2*GB),/INVALID_WORLD_PART_SIZE/)
})
test('real provider GPU and storage reserves determine financially allowed FINAL point quote',()=>{
  const minimum=minimumFundedGenerationPoints({
    openaiUsdCents:175,gpuUsdCents:40,r2RetentionUsdCents:6,supportAndOperationUsdCents:20
  },2) // $0.02 nominal verified paid plan point; conservative variable-spend fraction 35%
  assert.equal(minimum,345)
  assert.ok(minimum>120,'advertised Astra 120 must not bypass real provider economics')
  assert.throws(()=>minimumFundedGenerationPoints({
    openaiUsdCents:-1,gpuUsdCents:40,r2RetentionUsdCents:6,supportAndOperationUsdCents:20
  },2),/INVALID_VERIFIED_PROVIDER_COST/)
})
