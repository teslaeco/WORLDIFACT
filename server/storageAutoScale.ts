/** Paid account storage auto-scale QUOTER ONLY.
 * NO Stripe mutation, provider call, user invoice, account quota or R2 write.
 * Until a verified paid recurring invoice and the existing global R2QuotaLedger
 * reservation both succeed, the current customer's archive quota is unchanged.
 */
export const STORAGE_AUTOSCALE_REVISION = 'worldifact-optin-archive-autoscale-v1'
export const STORAGE_TIER_GB = [5, 10, 25, 50, 100] as const
export type StorageTierGb = (typeof STORAGE_TIER_GB)[number]
export type CurrentStorageTierGb = StorageTierGb | 20
export type IncludedPlanStorageGb = 5 | 10 | 20
// Total user storage, EXTRA to the existing monthly membership fee.
// USD cents; provisional catalog, NOT published/live Stripe prices.
export const STORAGE_ADDON_MONTHLY_CENTS: Readonly<Record<StorageTierGb, number>> = Object.freeze({
  5: 0, 10: 499, 25: 999, 50: 1799, 100: 3499,
})
export const STORAGE_GB = 1_000_000_000
export const STORAGE_ALERT_BPS = 8000
export const STORAGE_PROPOSAL_BPS = 8500
export const STORAGE_PRICE_STRESS = Object.freeze({
  // Conservative nominal USD-equivalent simulation, NOT a Stripe quote.
  r2StandardCentsPerGbMonthX100: 150,
  paymentAndFxBps: 500, paymentFixedCents: 50,
  oracleAndInfrastructureBps: 600, supabaseBps: 400,
  r2OperationsAndDownloadsBps: 300, refundsAndRiskBps: 200,
  minimumProfitBps: 2500,
  // Hold enough for up to a YEAR of full-tier storage if a single payment
  // was collected and the customer later cancelled. No silent model deletion.
  retentionMonthsPerPayment: 12,
})
const percentCeil = (cents: number, bps: number) => Math.ceil(cents * bps / 10000)
const safe = (n: number) => Number.isSafeInteger(n) && n >= 0
const gbBytes = (gb: number) => gb * STORAGE_GB
export type VerifiedStorageUsage = Readonly<{
  source: 'server-verified-same-owner-r2-usage'
  currentTierGb: CurrentStorageTierGb
  /** Included by verified existing Creator/Pro/Studio membership (5/10/20GB). */
  baseIncludedGb: IncludedPlanStorageGb
  usedBytes: number
  heldBytes: number
  expectedNewBytesNext30Days: number
  // Guaranteed availability is determined by the production global ledger,
  // not by unused theoretical R2 bucket size or Oracle boot disk capacity.
  globalReservationHeadroomBytes: number
  baseSubscriptionAndProviderBudgetVerified: boolean
  reconciledAtMs: number
}>
export type StorageAutoScaleConsent = Readonly<{
  source: 'server-verified-signed-autoscale-opt-in'
  active: boolean
  maxTotalGb: StorageTierGb
  maxAdditionalMonthlyCents: number
  expiresAtMs: number
}>
export type VerifiedPaidCapacity = Readonly<{
  source: 'server-verified-stripe-paid-invoice-with-unique-id'
  totalGb: StorageTierGb
  monthlyAdditionalCents: number
  invoiceId: string
  paidAtMs: number
}>
export type StorageAutoScaleProposal = Readonly<{
  revision: typeof STORAGE_AUTOSCALE_REVISION
  status: 'NO_UPGRADE_NEEDED' | 'OFFER_ONLY' | 'CONSENT_REQUIRED' |
    'PAID_CAPACITY_REQUIRES_LEDGER_COMMIT' | 'BLOCKED'
  currentTierGb: CurrentStorageTierGb
  nextTierGb: StorageTierGb | null
  monthlyAdditionalCents: number
  amountDueAboveCurrentMonthlyAddonCents: number
  usedAndHeldBytes: number
  projected30DayBytes: number
  warningAt80Percent: boolean
  reason: string
  customerModelsPreserved: true
  autoChargeExecuted: false
  actualStorageIncreased: false
}>
const validTier = (n: number): n is StorageTierGb =>
  STORAGE_TIER_GB.some(x => x === n)
const validCurrentTier = (n: number): n is CurrentStorageTierGb => n === 20 || validTier(n)
const includedPrice = (tier: CurrentStorageTierGb, baseIncludedGb: IncludedPlanStorageGb) =>
  tier <= baseIncludedGb ? 0 : STORAGE_ADDON_MONTHLY_CENTS[tier as StorageTierGb]
export function priceStress(tier: StorageTierGb) {
  if (!validTier(tier)) throw new Error('INVALID_STORAGE_TIER')
  const s = STORAGE_PRICE_STRESS
  const price = STORAGE_ADDON_MONTHLY_CENTS[tier]
  if (tier === 5) return { tier, addonCents: 0, r2YearReserveCents: 0, allReservesCents: 0, leftAfterReservesCents: 0, coversStress: true }
  const fullYearR2 = Math.ceil(tier * s.r2StandardCentsPerGbMonthX100 * s.retentionMonthsPerPayment / 100)
  const payment = percentCeil(price, s.paymentAndFxBps) + s.paymentFixedCents
  const overhead = percentCeil(price, s.oracleAndInfrastructureBps) +
    percentCeil(price, s.supabaseBps) +
    percentCeil(price, s.r2OperationsAndDownloadsBps)
  const risk = percentCeil(price, s.refundsAndRiskBps)
  const profit = percentCeil(price, s.minimumProfitBps)
  const allReservesCents = fullYearR2 + payment + overhead + risk + profit
  return {
    tier, addonCents: price, r2YearReserveCents: fullYearR2,
    allReservesCents, leftAfterReservesCents: price - allReservesCents,
    coversStress: allReservesCents <= price,
  }
}
export function proposeStorageAutoScale(
  usage: VerifiedStorageUsage, nowMs: number,
  consent: StorageAutoScaleConsent | null = null,
  invoice: VerifiedPaidCapacity | null = null,
): StorageAutoScaleProposal {
  if (!usage || usage.source !== 'server-verified-same-owner-r2-usage' ||
    !validCurrentTier(usage.currentTierGb) ||
    ![5, 10, 20].includes(usage.baseIncludedGb) ||
    (usage.currentTierGb === 20 && usage.baseIncludedGb !== 20) ||
    usage.currentTierGb < usage.baseIncludedGb || !Number.isSafeInteger(nowMs) || nowMs <= 0 ||
    ![usage.usedBytes, usage.heldBytes, usage.expectedNewBytesNext30Days,
      usage.globalReservationHeadroomBytes, usage.reconciledAtMs].every(safe) ||
    usage.reconciledAtMs <= 0 || usage.reconciledAtMs > nowMs ||
    nowMs - usage.reconciledAtMs > 24 * 3600_000) throw new Error('STORAGE_USAGE_NOT_VERIFIED')
  const usedAndHeldBytes = usage.usedBytes + usage.heldBytes
  const projected30DayBytes = usedAndHeldBytes + usage.expectedNewBytesNext30Days
  if (!safe(usedAndHeldBytes) || !safe(projected30DayBytes)) throw new Error('STORAGE_PROJECTION_OVERFLOW')
  const currentTierGb = usage.currentTierGb
  const warningAt80Percent = usedAndHeldBytes * 10000 >= gbBytes(currentTierGb) * STORAGE_ALERT_BPS
  const base = {
    revision: STORAGE_AUTOSCALE_REVISION, currentTierGb, usedAndHeldBytes,
    projected30DayBytes, warningAt80Percent, customerModelsPreserved: true,
    autoChargeExecuted: false, actualStorageIncreased: false,
  } as const
  const refuse = (reason: string): StorageAutoScaleProposal => ({
    ...base, status: 'BLOCKED', nextTierGb: null,
    monthlyAdditionalCents: 0, amountDueAboveCurrentMonthlyAddonCents: 0, reason,
  })
  if (!usage.baseSubscriptionAndProviderBudgetVerified)
    return refuse('BASE_SUBSCRIPTION_OR_AI_GPU_LIABILITY_NOT_RECONCILED')
  const needUpgrade = projected30DayBytes * 10000 >=
    gbBytes(currentTierGb) * STORAGE_PROPOSAL_BPS
  if (!needUpgrade) return {
    ...base, status: 'NO_UPGRADE_NEEDED', nextTierGb: null,
    monthlyAdditionalCents: includedPrice(currentTierGb, usage.baseIncludedGb),
    amountDueAboveCurrentMonthlyAddonCents: 0, reason: 'CAPACITY_WITHIN_THRESHOLD',
  }
  const nextTierGb = STORAGE_TIER_GB.find(tier =>
    tier > currentTierGb && gbBytes(tier) >= projected30DayBytes &&
    // Leave 15% projection headroom inside the proposed tier.
    projected30DayBytes * 10000 <= gbBytes(tier) * STORAGE_PROPOSAL_BPS
  )
  if (!nextTierGb) return refuse('OVER_100_GB_REQUIRES_CUSTOM_QUOTE_OR_NO_HIGHER_TIER')
  const extraReservation = gbBytes(nextTierGb - currentTierGb)
  if (extraReservation > usage.globalReservationHeadroomBytes)
    return refuse('GLOBAL_R2_LEDGER_HEADROOM_NOT_VERIFIED')
  const stress = priceStress(nextTierGb)
  if (!stress.coversStress) return refuse('PROPOSED_PRICE_DOES_NOT_FUND_12_MONTH_RETENTION')
  const nextTierTotalMonthlyCents = includedPrice(nextTierGb, usage.baseIncludedGb)
  const amountDueAboveCurrentMonthlyAddonCents =
    nextTierTotalMonthlyCents - includedPrice(currentTierGb, usage.baseIncludedGb)
  const quote = {
    ...base, nextTierGb, monthlyAdditionalCents: nextTierTotalMonthlyCents,
    amountDueAboveCurrentMonthlyAddonCents,
  }
  const opted = consent?.source === 'server-verified-signed-autoscale-opt-in' &&
    consent.active === true && validTier(consent.maxTotalGb) &&
    safe(consent.maxAdditionalMonthlyCents) && safe(consent.expiresAtMs) &&
    consent.expiresAtMs >= nowMs &&
    nextTierGb <= consent.maxTotalGb &&
    nextTierTotalMonthlyCents <= consent.maxAdditionalMonthlyCents
  if (opted && invoice?.source === 'server-verified-stripe-paid-invoice-with-unique-id' &&
    invoice.totalGb === nextTierGb && invoice.monthlyAdditionalCents === nextTierTotalMonthlyCents &&
    typeof invoice.invoiceId === 'string' && /^in_[A-Za-z0-9]{12,120}$/.test(invoice.invoiceId) &&
    safe(invoice.paidAtMs) && invoice.paidAtMs <= nowMs &&
    nowMs - invoice.paidAtMs <= 31 * 86400_000) {
    // Still no quota mutation: caller must prove an idempotent atomic
    // reservation/commit in R2QuotaLedger and reconcile recurring entitlements.
    return { ...quote, status: 'PAID_CAPACITY_REQUIRES_LEDGER_COMMIT',
      reason: 'PAID_INVOICE_CONFIRMED_NEEDS_ATOMIC_ENTITLEMENT_AND_R2_RESERVATION' }
  }
  return {
    ...quote, status: opted ? 'OFFER_ONLY' : 'CONSENT_REQUIRED',
    reason: opted ? 'SIGNED_OPT_IN_REQUIRES_NEW_VERIFIED_STRIPE_PAYMENT' :
      'SHOW_EXACT_MONTHLY_PRICE_AND_GET_LIMITED_OPT_IN_BEFORE_BILLING',
  }
}
