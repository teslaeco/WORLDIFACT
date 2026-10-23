/** Conservative, read-only account storage allocation.
 * Financial figures are cents; all authorization inputs MUST come from a
 * verified server-side Stripe/PayPal entitlement ledger, NEVER client points.
 * This module grants no access and performs no R2 mutation. */
import { PLAN_CATALOG, type PlanId } from './generationEconomics.ts'

export const STORAGE_POLICY_REVISION = 'worldifact-storage-funded-v2'
export const STORAGE_GLOBAL_PLANNING_GB = 1000 // existing safety ceiling; not automatically increased
/** 10k paid Creator accounts at 5GB each + 30% operational headroom.
 * Planning target only, never a purchase or capacity admission grant. */
export const STORAGE_10K_ACCOUNT_TARGET_GB = 65_000
export const STORAGE_R2_CENTS_PER_GB_MONTH_X100 = 150 // $0.015 = 1.5 cents
export const STORAGE_PREPAID_MONTHS = 12
export const STORAGE_MIN_MARGIN_BPS = 2500 // target, not a guaranteed actual margin
export const STORAGE_RESERVED_BPS = Object.freeze({
  paymentAndFx: 500, infrastructure: 1500, freePromotion: 500, refundsAndRisk: 500,
  minimumProfit: STORAGE_MIN_MARGIN_BPS,
})
// Conservative worst-case for Studio extended generation: 400 cents / 500 pts.
// This is deliberately higher than the historical providerReserveCents().
export const GPU_CENTS_PER_POINT_X100 = 80
export const STORAGE_PLAN_GB: Readonly<Record<PlanId, number>> = Object.freeze({
  creator: 5, pro: 10, studio: 20,
})
const ceilRatio = (n: number, d: number) => Math.ceil(n / d)

export type VerifiedStoragePayment = Readonly<{
  source: 'verified-subscription-ledger'
  plan: PlanId
  amountCents: number
  awardedPoints: number
  active: boolean
  billingHold: boolean
  providerDebtCents: number
}>
export type StorageAllowance = Readonly<{
  revision: typeof STORAGE_POLICY_REVISION
  allowedNewBytes: number
  effectiveGb: number
  requiresAtomicUploadAdmission: true
  estimatedStorageReserveCents: number
  targetProfitReserveCents: number
  admission: 'eligible-for-backend-quota-check' | 'no-verified-funded-plan'
}>

function bps(n: number, rate: number): number { return ceilRatio(n * rate, 10000) }
function nonnegativeCents(value: number): boolean { return Number.isSafeInteger(value) && value >= 0 }

/** Example-only: a paid top-up does NOT automatically extend perpetual storage;
 * it must be booked as a new signed 12-month lease or an active subscription. */
export function storageAllowanceForPayment(payment: VerifiedStoragePayment | null): StorageAllowance {
  const blocked: StorageAllowance = { revision: STORAGE_POLICY_REVISION, allowedNewBytes: 0,
    effectiveGb: 0, requiresAtomicUploadAdmission: true, estimatedStorageReserveCents: 0,
    targetProfitReserveCents: 0, admission: 'no-verified-funded-plan' }
  if (!payment || payment.source !== 'verified-subscription-ledger' || !payment.active || payment.billingHold ||
      !Object.hasOwn(PLAN_CATALOG, payment.plan) ||
      !nonnegativeCents(payment.amountCents) || !nonnegativeCents(payment.awardedPoints) ||
      !nonnegativeCents(payment.providerDebtCents)) return blocked
  const plan = PLAN_CATALOG[payment.plan]
  if (payment.amountCents !== plan.amountCents || payment.awardedPoints !== plan.credits) return blocked
  const provider = ceilRatio(payment.awardedPoints * GPU_CENTS_PER_POINT_X100, 100)
  const fees = Object.values(STORAGE_RESERVED_BPS).reduce((sum, basis) => sum + bps(payment.amountCents, basis), 0)
  const targetProfit = bps(payment.amountCents, STORAGE_MIN_MARGIN_BPS)
  const storageCents = ceilRatio(STORAGE_PLAN_GB[payment.plan] * STORAGE_R2_CENTS_PER_GB_MONTH_X100 * STORAGE_PREPAID_MONTHS, 100)
  if (provider + fees + storageCents + payment.providerDebtCents > payment.amountCents) return blocked
  const gb = STORAGE_PLAN_GB[payment.plan]
  return { revision: STORAGE_POLICY_REVISION, allowedNewBytes: gb * 1_000_000_000,
    effectiveGb: gb, requiresAtomicUploadAdmission: true, estimatedStorageReserveCents: storageCents,
    targetProfitReserveCents: targetProfit, admission: 'eligible-for-backend-quota-check' }
}
/** This check is a prerequisite at immutable R2 upload admission (currently pending), but must be
 * used together with a transactionally reserved aggregate global cap. */
export function mayReserveUserStorage(allowance: StorageAllowance, usedBytes: number, heldBytes: number, incomingBytes: number): boolean {
  if (allowance.admission !== 'eligible-for-backend-quota-check') return false
  if (![usedBytes, heldBytes, incomingBytes].every(value => Number.isSafeInteger(value) && value >= 0)) return false
  if (incomingBytes === 0) return false
  const required = usedBytes + heldBytes + incomingBytes
  return Number.isSafeInteger(required) && required <= allowance.allowedNewBytes
}

/** One-time $29.99 / 1500-point top-ups have a finite 12-month storage lease.
 * Multiple receipts are deduplicated; admin promo codes are never payment.
 * Before production use, the caller must reconcile *authoritative* Stripe /
 * PayPal receipts and expiration inside the account's atomic funding ledger. */
export type VerifiedTopupStorageReceipt = Readonly<{
  source: 'verified-topup-ledger'
  paymentId: string
  amountCents: 2999
  awardedPoints: 1500
  paidAt: number
  leaseExpiresAt: number
  reversed: boolean
  providerDebtCents: number
}>
const TOPUP_ID = /^(?:pi_|cs_|pp_)[A-Za-z0-9_]{10,120}$/
export function storageAllowanceForPaidTopups(purchases: readonly VerifiedTopupStorageReceipt[], now: number): StorageAllowance {
  const empty = storageAllowanceForPayment(null)
  if (!Number.isSafeInteger(now) || now <= 0 || !Array.isArray(purchases) || purchases.length === 0 || purchases.length > 10)
    return empty
  const ids = new Set<string>()
  let gb = 0, storageCents = 0, profitCents = 0
  for (const payment of purchases) {
    if (!payment || payment.source !== 'verified-topup-ledger' ||
      !TOPUP_ID.test(payment.paymentId) || ids.has(payment.paymentId) ||
      payment.amountCents !== 2999 || payment.awardedPoints !== 1500 ||
      !Number.isSafeInteger(payment.paidAt) || !Number.isSafeInteger(payment.leaseExpiresAt) ||
      payment.paidAt > now || payment.leaseExpiresAt <= now ||
      payment.leaseExpiresAt <= payment.paidAt ||
      payment.leaseExpiresAt - payment.paidAt > 366 * 86400000 ||
      payment.reversed || !nonnegativeCents(payment.providerDebtCents)) return empty
    ids.add(payment.paymentId)
    const allowance = storageAllowanceForPayment({source:'verified-subscription-ledger',plan:'creator',
      amountCents:payment.amountCents,awardedPoints:payment.awardedPoints,active:true,
      billingHold:false,providerDebtCents:payment.providerDebtCents})
    if (allowance.admission !== 'eligible-for-backend-quota-check') return empty
    gb += allowance.effectiveGb
    storageCents += allowance.estimatedStorageReserveCents
    profitCents += allowance.targetProfitReserveCents
  }
  if (gb > 50) return empty
  return {revision:STORAGE_POLICY_REVISION,allowedNewBytes:gb*1_000_000_000,
    effectiveGb:gb,requiresAtomicUploadAdmission:true,estimatedStorageReserveCents:storageCents,
    targetProfitReserveCents:profitCents,admission:'eligible-for-backend-quota-check'}
}
