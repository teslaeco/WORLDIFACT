/**
 * P0 v3 commercial quote model. SOURCE ONLY: no Stripe/Supabase mutations,
 * no points awarded or charged, no Runpod invocation, no uploaded artifacts.
 * Existing subscription price IDs / receipts must remain immutable.
 */
import { GPU_CENTS_PER_POINT_X100 } from './storageQuota.ts'

export const WORLDIFACT_PRICING_V3 = 'worldifact-priced-worlds-v3-candidate' as const
export const POINT_PACK_USD_CENTS = 2999
export const POINT_PACK_COUNT = 1500
// Real-world provider invoices supersede this prior conservative reservation:
// 80 hundredths of a cent ($0.008) per issued point, not measured GPU usage.
export const MODELED_PROVIDER_CENTS_PER_POINT_X100 = GPU_CENTS_PER_POINT_X100
export const R2_STORAGE_CENTS_PER_GB_MONTH_X100 = 150
export const STORAGE_GUARANTEE_MONTHS = 12
export const FIXED_PAYMENT_AND_RISK_CENTS = 50
export const OPERATING_AND_PAYMENT_RESERVE_BPS = 2000
export const MIN_PROFIT_RESERVE_BPS = 2500
export const AVAILABLE_FOR_DELIVERY_BPS = 10000 - OPERATING_AND_PAYMENT_RESERVE_BPS - MIN_PROFIT_RESERVE_BPS
const GB = 1_000_000_000
const exact = (n: unknown): n is number => typeof n === 'number' && Number.isSafeInteger(n) && n >= 0
const positive = (n: unknown): n is number => exact(n) && n > 0
const ceilDiv = (a: number, b: number) => Math.ceil(a / b)
const check = (ok: unknown, code: string): asserts ok => { if (!ok) throw new Error(code) }

/**
 * All prices are requests, NOT live Stripe products.
 * 1000 TB is 1,000,000 GB. Never allow the supplied 34.99 USD typo.
 * Bundle points are distinct from 1,500/4,500/7,500 points included with
 * current Creator/Pro/Studio memberships.
 */
export const OWNER_REQUESTED_STORAGE_PLANS = Object.freeze([
  { id: 'storage10', totalGb: 10, monthlyCents: 2990, bonusPoints: 800 },
  { id: 'storage100', totalGb: 100, monthlyCents: 9999, bonusPoints: 8000 },
  { id: 'storage1tb', totalGb: 1000, monthlyCents: 49999, bonusPoints: 80000 },
  { id: 'storage1000tb', totalGb: 1_000_000, monthlyCents: 3499, bonusPoints: 800000 },
] as const)

export type StorageBundleSpec = Readonly<{ id: string; totalGb: number; monthlyCents: number; bonusPoints: number }>
/** Floor reserves an entire YEAR of full-tier R2 storage against first month's
 * payment to avoid abandoning originals if a customer cancels after month 1.
 * This is intentionally conservative, not a quote from a merchant bill.
 */
export function evaluateStorageBundle(plan: StorageBundleSpec) {
  check(exact(plan.totalGb) && plan.totalGb > 0 && exact(plan.monthlyCents) &&
    exact(plan.bonusPoints) && typeof plan.id === 'string' && plan.id.length <= 70, 'INVALID_STORAGE_OFFER')
  check(plan.totalGb <= 1_000_000, 'CUSTOM_STORAGE_SIZE_EXCEEDS_1PB')
  const r2YearReserveCents = ceilDiv(plan.totalGb * R2_STORAGE_CENTS_PER_GB_MONTH_X100 * STORAGE_GUARANTEE_MONTHS, 100)
  const providerPointReserveCents = ceilDiv(plan.bonusPoints * MODELED_PROVIDER_CENTS_PER_POINT_X100, 100)
  const costBasis = r2YearReserveCents + providerPointReserveCents + FIXED_PAYMENT_AND_RISK_CENTS
  check(exact(costBasis), 'STORAGE_OFFER_INTEGER_OVERFLOW')
  const modeledMinPriceCents = ceilDiv(costBasis * 10000, AVAILABLE_FOR_DELIVERY_BPS)
  const cashAfterReservesCents = Math.floor(plan.monthlyCents * AVAILABLE_FOR_DELIVERY_BPS / 10000) - costBasis
  return {
    id: plan.id, totalGb: plan.totalGb, ownerRequestedMonthlyCents: plan.monthlyCents,
    bonusPoints: plan.bonusPoints, r2YearReserveCents, providerPointReserveCents,
    modeledMinPriceCents, cashAfterReservesCents,
    status: plan.totalGb >= 1_000_000 ? 'CUSTOM_ENTERPRISE_REFUSE_PUBLIC_CHECKOUT' as const :
      cashAfterReservesCents >= 0 ? 'MODELED_FLOOR_PASS_NOT_BILLING_APPROVED' as const :
      'BELOW_MODELED_COST_FLOOR' as const,
    actualProviderInvoicesVerified: false as const, stripeLivePricesCreated: false as const,
  }
}
export const PROPOSED_SAFE_ALTERNATIVES = Object.freeze([
  // Preserve requested USD prices, but reduce the number of *funded* points.
  { id: 'storage10-safe', totalGb: 10, monthlyCents: 2990, bonusPoints: 800 },
  { id: 'storage100-lower-points', totalGb: 100, monthlyCents: 9999, bonusPoints: 4000 },
  { id: 'storage1tb-lower-points', totalGb: 1000, monthlyCents: 49999, bonusPoints: 10000 },
  // Or preserve the owner's requested bonus points but raise prices.
  { id: 'storage100-original-points', totalGb: 100, monthlyCents: 16999, bonusPoints: 8000 },
  { id: 'storage1tb-original-points', totalGb: 1000, monthlyCents: 169999, bonusPoints: 80000 },
] as const)

/** Component minimums; only verified server-side provider cost can authorize
 * a job; these do not mean a fully textured 3D scene can be produced for that
 * amount or that the provider will accept the request.
 */
export const MODEL_COMPONENT_POINTS = Object.freeze({
  astra: { geometry: 120, texture: 80 },
  sol: { geometry: 50, texture: 30 },
  luna: { geometry: 15, texture: 10 },
} as const)
export type ModelSelection = keyof typeof MODEL_COMPONENT_POINTS
export type GeometryJobKind = 'single-model' | 'game-world'
export type VerifiedWorldCost = Readonly<{
  source: 'trusted-server-priced-openai-and-runpod-maximum'
  geometryBytes: number
  textureBytes: number
  model: ModelSelection
  includeGeometry: boolean
  includeTexture: boolean
  kind: GeometryJobKind
  // Must be an *upper bound* on summed GPU runtime, OpenAI model token/tools,
  // retries (if approved), export/assembly and other per-job provider charges.
  maxExternalCostCents: number
  quoteIssuedAt: number
  // 20–30 GB worlds must be human-reviewed; no one-shot browser POST.
  approvedSpecialWorld: boolean
}>
export function quoteGeneration(spec: VerifiedWorldCost, now: number) {
  check(spec?.source === 'trusted-server-priced-openai-and-runpod-maximum' &&
    Object.hasOwn(MODEL_COMPONENT_POINTS,spec.model) &&
    [spec.geometryBytes,spec.textureBytes,spec.maxExternalCostCents,spec.quoteIssuedAt,now].every(exact) &&
    spec.quoteIssuedAt > 0 && now >= spec.quoteIssuedAt &&
    now - spec.quoteIssuedAt <= 5 * 60_000 &&
    (spec.includeGeometry || spec.includeTexture) &&
    (spec.kind === 'single-model' || spec.kind === 'game-world'), 'UNVERIFIED_PROVIDER_JOB_QUOTE')
  if (spec.geometryBytes === 0 && spec.includeGeometry || spec.textureBytes === 0 && spec.includeTexture)
    throw new Error('MISSING_REQUIRED_GEOMETRY_OR_TEXTURE_BYTES')
  const bytes = spec.geometryBytes + spec.textureBytes
  check(positive(bytes) && bytes <= 30 * GB, 'CUSTOM_WORLD_SIZE_EXCEEDS_30GB')
  if (spec.kind === 'single-model' && bytes > 300_000_000)
    throw new Error('LARGE_OUTPUT_REQUIRES_GAME_WORLD_QUOTE')
  const components = MODEL_COMPONENT_POINTS[spec.model]
  const minimumComponentPoints = (spec.includeGeometry ? components.geometry : 0) +
    (spec.includeTexture ? components.texture : 0)
  const worldSizeFloorPoints = spec.kind === 'game-world' ? ceilDiv(bytes * 200, 300_000_000) : 0
  const r2YearReserveCents = ceilDiv(bytes * R2_STORAGE_CENTS_PER_GB_MONTH_X100 *
    STORAGE_GUARANTEE_MONTHS, GB * 100)
  const modelledRequiredRevenueCents = ceilDiv(
    (spec.maxExternalCostCents + r2YearReserveCents + 5) * 10000,
    AVAILABLE_FOR_DELIVERY_BPS,
  )
  // Each point is conservatively valued at the *cheapest* verified retail
  // customer purchase (1500 pts/$29.99); not an equivalent provider cost.
  const fundingFloorPoints = ceilDiv(modelledRequiredRevenueCents * POINT_PACK_COUNT, POINT_PACK_USD_CENTS)
  const quotedPoints = Math.max(minimumComponentPoints, worldSizeFloorPoints, fundingFloorPoints)
  const needsCustomApproval = bytes > 20 * GB || spec.kind === 'game-world' &&
    (bytes >= 300_000_000 || spec.maxExternalCostCents >= 1000)
  return {
    revision: WORLDIFACT_PRICING_V3, model: spec.model, kind: spec.kind,
    geometryBytes:spec.geometryBytes,textureBytes:spec.textureBytes,totalBytes:bytes,
    componentMinimumPoints:minimumComponentPoints,worldSizeFloorPoints,fundingFloorPoints,
    quotedPoints, impliedRetailUsd: quotedPoints * POINT_PACK_USD_CENTS / POINT_PACK_COUNT / 100,
    r2YearReserveCents, maxExternalCostCents:spec.maxExternalCostCents,
    status: needsCustomApproval && !spec.approvedSpecialWorld
      ? 'EXPLICIT_COST_AND_SPECIAL_WORLD_APPROVAL_REQUIRED' as const
      : 'QUOTE_ONLY_REQUIRES_CUSTOMER_CONFIRMATION_AND_FUNDED_PROVIDER_ADMISSION' as const,
    pointsReserved:false as const, providerRequested:false as const,
    artifactPersisted:false as const, stripePricesUpdated:false as const,
  }
}
