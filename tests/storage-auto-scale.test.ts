import test from 'node:test'
import assert from 'node:assert/strict'
import {
  STORAGE_AUTOSCALE_REVISION, STORAGE_TIER_GB, STORAGE_ADDON_MONTHLY_CENTS,
  STORAGE_PRICE_STRESS, proposeStorageAutoScale, priceStress, type VerifiedStorageUsage,
} from '../server/storageAutoScale.ts'

const NOW=1792742400000
function usage(overrides: Partial<VerifiedStorageUsage> = {}): VerifiedStorageUsage {
  return {
    source: 'server-verified-same-owner-r2-usage',
    currentTierGb: 5, baseIncludedGb: 5, usedBytes: 4_200_000_000, heldBytes: 10_000_000,
    expectedNewBytesNext30Days: 2_000_000_000,
    globalReservationHeadroomBytes: 991_000_000_000,
    baseSubscriptionAndProviderBudgetVerified: true,
    reconciledAtMs: NOW - 3000, ...overrides,
  }
}
const consent=(maxTotalGb:5|10|25|50|100 = 100, maxAdditionalMonthlyCents=3499)=>({
  source:'server-verified-signed-autoscale-opt-in' as const,
  active:true, maxTotalGb, maxAdditionalMonthlyCents, expiresAtMs:NOW+86400_000,
})
const paid=(totalGb:5|10|25|50|100,monthlyAdditionalCents:number)=>({
  source:'server-verified-stripe-paid-invoice-with-unique-id' as const,
  invoiceId:'in_AB1234567890123',totalGb,monthlyAdditionalCents,paidAtMs:NOW-1000,
})
test('5/10/25/50/100 GB proposed add-ons all fund one whole year of storage with conservative buffers',()=>{
  assert.equal(STORAGE_AUTOSCALE_REVISION,'worldifact-optin-archive-autoscale-v1')
  assert.deepEqual(STORAGE_TIER_GB,[5,10,25,50,100])
  assert.equal(STORAGE_PRICE_STRESS.retentionMonthsPerPayment,12)
  for(const tier of STORAGE_TIER_GB){
    const q=priceStress(tier)
    assert.equal(q.tier,tier)
    assert.equal(q.addonCents,STORAGE_ADDON_MONTHLY_CENTS[tier])
    assert.equal(q.coversStress,true)
    assert.ok(q.leftAfterReservesCents>=0)
  }
})
test('base storage stays funded and no extra invoice is required below the limit',()=>{
  const q=proposeStorageAutoScale(usage({usedBytes:1_000_000_000,heldBytes:0,expectedNewBytesNext30Days:200_000_000}),NOW)
  assert.equal(q.status,'NO_UPGRADE_NEEDED')
  assert.equal(q.currentTierGb,5)
  assert.equal(q.nextTierGb,null)
  assert.equal(q.autoChargeExecuted,false)
  assert.equal(q.customerModelsPreserved,true)
})
test('80 percent emits warning, and forecast safely selects the minimal 10 GB tier',()=>{
  const q=proposeStorageAutoScale(usage(),NOW)
  assert.equal(q.status,'CONSENT_REQUIRED')
  assert.equal(q.warningAt80Percent,true)
  assert.equal(q.nextTierGb,10)
  assert.equal(q.monthlyAdditionalCents,499)
  assert.equal(q.amountDueAboveCurrentMonthlyAddonCents,499)
  assert.equal(q.actualStorageIncreased,false)
})
test('a signed limited opt-in offers upgrade but neither charges nor grants new storage',()=>{
  const offered=proposeStorageAutoScale(usage(),NOW,consent(10,499))
  assert.equal(offered.status,'OFFER_ONLY')
  assert.equal(offered.autoChargeExecuted,false)
  assert.equal(offered.actualStorageIncreased,false)
  assert.equal(proposeStorageAutoScale(usage(),NOW,consent(10,498)).status,'CONSENT_REQUIRED')
  assert.equal(proposeStorageAutoScale(usage(),NOW,{...consent(),expiresAtMs:NOW-1}).status,'CONSENT_REQUIRED')
  assert.equal(proposeStorageAutoScale(usage(),NOW,{...consent(),active:false}).status,'CONSENT_REQUIRED')
})
test('only an independently confirmed paid invoice with valid opt-in is eligible for future atomic ledger commit',()=>{
  const p=paid(10,499)
  assert.equal(proposeStorageAutoScale(usage(),NOW,null,p).status,'CONSENT_REQUIRED')
  assert.equal(proposeStorageAutoScale(usage(),NOW,consent(),p).status,'PAID_CAPACITY_REQUIRES_LEDGER_COMMIT')
  assert.equal(proposeStorageAutoScale(usage(),NOW,consent(),{...p,invoiceId:'forged'}).status,'OFFER_ONLY')
  assert.equal(proposeStorageAutoScale(usage(),NOW,consent(),{...p,monthlyAdditionalCents:1}).status,'OFFER_ONLY')
  assert.equal(proposeStorageAutoScale(usage(),NOW,consent(),{...p,paidAtMs:NOW-32*86400_000}).status,'OFFER_ONLY')
})
test('future use near 100 GB chooses 100 GB and >100GB fails closed',()=>{
  const q=proposeStorageAutoScale(usage({usedBytes:42_000_000_000,heldBytes:0,
    currentTierGb:25,expectedNewBytesNext30Days:20_000_000_000}),NOW,consent())
  assert.equal(q.nextTierGb,100)
  assert.equal(q.monthlyAdditionalCents,3499)
  assert.equal(q.status,'OFFER_ONLY')
  const tooMuch=proposeStorageAutoScale(usage({usedBytes:98_000_000_000,
    currentTierGb:100,heldBytes:0,expectedNewBytesNext30Days:15_000_000_000}),NOW,consent())
  assert.equal(tooMuch.status,'BLOCKED')
  assert.match(tooMuch.reason,/OVER_100_GB/)
})
test('global R2 cap, unpaid GPU, fake or stale account usage block; never delete customer models',()=>{
  assert.equal(proposeStorageAutoScale(usage({globalReservationHeadroomBytes:1}),NOW,consent()).status,'BLOCKED')
  assert.equal(proposeStorageAutoScale(usage({baseSubscriptionAndProviderBudgetVerified:false}),NOW,consent()).status,'BLOCKED')
  for(const broken of [
    {source:'browser-supplied-usage'},
    {usedBytes:-1},
    {usedBytes:NaN},
    {heldBytes:Number.MAX_SAFE_INTEGER},
    {reconciledAtMs:NOW-25*3600_000},
  ]){
    assert.throws(()=>proposeStorageAutoScale({...usage(),...broken} as VerifiedStorageUsage,NOW),/STORAGE_/)
  }
})
test('concurrent planning is pure and never initiates payment or storage increases',async()=>{
  const result=await Promise.all(Array.from({length:100},()=>Promise.resolve(proposeStorageAutoScale(usage(),NOW,consent()))))
  assert.equal(result.length,100)
  assert.ok(result.every(x=>x.status==='OFFER_ONLY' && x.autoChargeExecuted===false && x.actualStorageIncreased===false))
})

test('Pro and Studio base membership capacity is included; no duplicate storage charge',()=>{
  const pro=proposeStorageAutoScale(usage({baseIncludedGb:10,currentTierGb:10,usedBytes:1_000_000_000,
    heldBytes:0,expectedNewBytesNext30Days:0}),NOW)
  assert.equal(pro.status,'NO_UPGRADE_NEEDED')
  assert.equal(pro.monthlyAdditionalCents,0)
  const proExpansion=proposeStorageAutoScale(usage({baseIncludedGb:10,currentTierGb:10,usedBytes:9_000_000_000,
    heldBytes:0,expectedNewBytesNext30Days:3_000_000_000}),NOW,consent(25,999))
  assert.equal(proExpansion.nextTierGb,25)
  assert.equal(proExpansion.monthlyAdditionalCents,999)
  assert.equal(proExpansion.amountDueAboveCurrentMonthlyAddonCents,999)
  const studio=proposeStorageAutoScale(usage({baseIncludedGb:20,currentTierGb:20,
    usedBytes:10_000_000_000,heldBytes:0,expectedNewBytesNext30Days:0}),NOW)
  assert.equal(studio.status,'NO_UPGRADE_NEEDED')
  assert.equal(studio.monthlyAdditionalCents,0)
  const studioExpansion=proposeStorageAutoScale(usage({baseIncludedGb:20,currentTierGb:20,
    usedBytes:18_000_000_000,heldBytes:0,expectedNewBytesNext30Days:10_000_000_000}),NOW,consent())
  assert.equal(studioExpansion.nextTierGb,50)
  assert.equal(studioExpansion.amountDueAboveCurrentMonthlyAddonCents,1799)
})
