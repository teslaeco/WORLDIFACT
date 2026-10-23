/** Public WORLDIFACT future price proposal — never an entitlement or checkout authority.
 * No generated model, texture, VAT/tax, GPU budget or Stripe product is activated here.
 * The current customer-facing 3D/Oracle route remains on historical immutable pricing.
 * Prices are total recurring storage ADD-ONS above existing verified membership.
 */
export const ENTERPRISE_STORAGE_REVISION = 'worldifact-storage-map-price-proposal-20261023-v1'
export const GB = 1_000_000_000
export const TB = 1_000 * GB
export const STORAGE_UNITS_PER_GB_MONTH = 80
export const GENERATION_POINTS_PER_300MB = 200
export const GENERATION_REFERENCE_BYTES = 300_000_000
export const MAX_INDIVIDUAL_WORLD_PART_BYTES = 20 * GB
export const MAX_SPECIAL_WORLD_BUNDLE_BYTES = 20 * GB
export const STORAGE_PRICE_METER_IS_GENERATION_CREDITS = false
export const CHECKOUT_ENABLED = false

export type StorageSku = 'creator-included'|'storage-10gb'|'storage-100gb'|'storage-1tb'|
  'storage-10tb'|'storage-100tb'|'storage-1000tb'
export type StoragePriceRow = Readonly<{
  id: StorageSku
  label: string
  totalGb: number
  monthlyUsdCents: number | null
  storageUnitsPerMonth: number
  existingStripeStatus: 'inactive-draft'|'not-created'|'custom-quote'
  checkoutReady: false
}>
export const STORAGE_PRICES: readonly StoragePriceRow[] = Object.freeze([
  {id:'creator-included',label:'Creator included',totalGb:5,monthlyUsdCents:0,storageUnitsPerMonth:400,existingStripeStatus:'not-created',checkoutReady:false},
  {id:'storage-10gb',label:'10 GB',totalGb:10,monthlyUsdCents:2990,storageUnitsPerMonth:800,existingStripeStatus:'inactive-draft',checkoutReady:false},
  {id:'storage-100gb',label:'100 GB',totalGb:100,monthlyUsdCents:9999,storageUnitsPerMonth:8_000,existingStripeStatus:'inactive-draft',checkoutReady:false},
  {id:'storage-1tb',label:'1 TB',totalGb:1_000,monthlyUsdCents:49_999,storageUnitsPerMonth:80_000,existingStripeStatus:'inactive-draft',checkoutReady:false},
  {id:'storage-10tb',label:'10 TB',totalGb:10_000,monthlyUsdCents:499_999,storageUnitsPerMonth:800_000,existingStripeStatus:'not-created',checkoutReady:false},
  {id:'storage-100tb',label:'100 TB',totalGb:100_000,monthlyUsdCents:4_999_999,storageUnitsPerMonth:8_000_000,existingStripeStatus:'custom-quote',checkoutReady:false},
  // Owner input $499,999,999.99 does not follow the $0.50/GB large-plan
  // slope ($499,999.99). Do not silently publish either amount.
  {id:'storage-1000tb',label:'1,000 TB / 1 PB',totalGb:1_000_000,
   monthlyUsdCents:null,storageUnitsPerMonth:80_000_000,
   existingStripeStatus:'custom-quote',checkoutReady:false},
])
export const PROPOSED_MODEL_POINT_PRICES = Object.freeze({
  astra: {model3d:120,texture:80,providerModel:'gpt-6-astra'},
  sol: {model3d:50,texture:30,providerModel:'gpt-6.1-sol'},
  luna: {model3d:15,texture:10,providerModel:'gpt-6-luna'},
})
export type ModelName = keyof typeof PROPOSED_MODEL_POINT_PRICES

// USD nominal estimates, NOT an invoice or a promise of positive profit.
// Contract quotas, FX, taxes, Stripe fees, provider-usage bill and all GPU
// seconds still require a live, independent finance/admission check.
export const PRICING_SIMULATION = Object.freeze({
  r2StandardUsdCentsPerGbMonthX100:150, // $0.015/GB month
  stripePercentBps:500, stripeFixedUsdCents:50,
  operationalReserveBps:1000, // Oracle, Supabase, Cloudflare Workers, support
  refundsFraudReserveBps:500,
  targetProfitBps:3000,
  maxAffordableVariableSpendBps:3500, // after above 65% reserves
})
function check(condition: unknown, code: string): asserts condition { if (!condition) throw new Error(code) }
const safeInteger = (n:unknown):n is number=>typeof n==='number' && Number.isSafeInteger(n) && n>=0
const ceilDiv = (n:number,d:number)=>Math.ceil(n/d)
const pct = (n:number,bps:number)=>Math.ceil(n*bps/10_000)

export function storagePriceAudit(row:StoragePriceRow){
  check(row && safeInteger(row.totalGb) && row.totalGb>0,'INVALID_CAPACITY')
  check(row.monthlyUsdCents === null || safeInteger(row.monthlyUsdCents),'INVALID_CENTS')
  const r2MonthlyUsdCents=ceilDiv(row.totalGb*PRICING_SIMULATION.r2StandardUsdCentsPerGbMonthX100,100)
  if (row.monthlyUsdCents===null) return {
    r2MonthlyUsdCents, stripeReserveCents: null, operatingReserveCents:null,
    refundsReserveCents:null, targetProfitCents:null, modeledAmountRemainingCents:null,
    modeledMarginTargetMet:false, quoteOnly:true,
  }
  if(row.monthlyUsdCents===0)return {
    r2MonthlyUsdCents, stripeReserveCents:0, operatingReserveCents:0,
    refundsReserveCents:0,targetProfitCents:0,modeledAmountRemainingCents:-r2MonthlyUsdCents,
    modeledMarginTargetMet:false,quoteOnly:true,
  }
  const stripeReserveCents=pct(row.monthlyUsdCents,PRICING_SIMULATION.stripePercentBps)+PRICING_SIMULATION.stripeFixedUsdCents
  const operatingReserveCents=pct(row.monthlyUsdCents,PRICING_SIMULATION.operationalReserveBps)
  const refundsReserveCents=pct(row.monthlyUsdCents,PRICING_SIMULATION.refundsFraudReserveBps)
  const targetProfitCents=pct(row.monthlyUsdCents,PRICING_SIMULATION.targetProfitBps)
  const modeledAmountRemainingCents=row.monthlyUsdCents-r2MonthlyUsdCents-stripeReserveCents-
    operatingReserveCents-refundsReserveCents-targetProfitCents
  return {r2MonthlyUsdCents,stripeReserveCents,operatingReserveCents,refundsReserveCents,
    targetProfitCents,modeledAmountRemainingCents,
    modeledMarginTargetMet:modeledAmountRemainingCents>=0,quoteOnly:true}
}
export function storageDollarsPerUnit(row:StoragePriceRow): number|null{
  return row.monthlyUsdCents===null?null:row.monthlyUsdCents/100/row.storageUnitsPerMonth
}
export function modelSizePoints(bytes:number):number{
  check(safeInteger(bytes) && bytes>0 && bytes<=MAX_SPECIAL_WORLD_BUNDLE_BYTES,'SIZE_NEEDS_ENTERPRISE_QUOTE')
  return ceilDiv(bytes*GENERATION_POINTS_PER_300MB,GENERATION_REFERENCE_BYTES)
}
export function worldBundleQuote(model:ModelName, geometryBytes:number, textureBytes:number){
  check(Object.prototype.hasOwnProperty.call(PROPOSED_MODEL_POINT_PRICES,model),'UNKNOWN_MODEL')
  check(safeInteger(geometryBytes) && safeInteger(textureBytes) &&
    geometryBytes>0 && geometryBytes<=MAX_INDIVIDUAL_WORLD_PART_BYTES &&
    textureBytes<=MAX_INDIVIDUAL_WORLD_PART_BYTES,'INVALID_WORLD_PART_SIZE')
  const total=geometryBytes+textureBytes
  check(safeInteger(total) && total<=MAX_SPECIAL_WORLD_BUNDLE_BYTES,'WORLD_BUNDLE_EXCEEDS_20_GB')
  const prices=PROPOSED_MODEL_POINT_PRICES[model]
  const basePoints=prices.model3d+(textureBytes>0?prices.texture:0)
  return {
    model,geometryBytes,textureBytes,totalBytes:total,
    modelPoints:prices.model3d,texturePoints:textureBytes>0?prices.texture:0,
    sizePoints:modelSizePoints(total),
    proposedMinimumPoints:Math.max(basePoints,modelSizePoints(total)),
    canStartPaidJob:false as const,
    costVerificationRequired:true as const,
    reason:'GPU_OPENAI_REAL_JOB_PRICE_STILL_MUST_PASS_PROVIDER_COST_AND_MARGIN_PREFLIGHT',
  }
}
// Final accepted price must cover variable model API cost, measured GPU seconds,
// R2 retention and allocated operational cost. A low advertised point figure
// must not bypass this strictly conservative economic floor.
export function minimumFundedGenerationPoints(cost:{
  openaiUsdCents:number; gpuUsdCents:number; r2RetentionUsdCents:number;
  supportAndOperationUsdCents:number;
}, verifiedNetUsdCentsPerPoint:number):number{
  check(Object.values(cost).every(safeInteger) && verifiedNetUsdCentsPerPoint>0 &&
    Number.isFinite(verifiedNetUsdCentsPerPoint),'INVALID_VERIFIED_PROVIDER_COST')
  const costCents=cost.openaiUsdCents+cost.gpuUsdCents+
    cost.r2RetentionUsdCents+cost.supportAndOperationUsdCents
  const revenueAfter30PctProfitAnd15PctPaymentInfra=
    verifiedNetUsdCentsPerPoint * PRICING_SIMULATION.maxAffordableVariableSpendBps / 10_000
  const requiredPoints=Math.ceil(costCents/revenueAfter30PctProfitAnd15PctPaymentInfra)
  check(Number.isSafeInteger(requiredPoints) && requiredPoints>=0,'PRICE_OVERFLOW')
  return requiredPoints
}
