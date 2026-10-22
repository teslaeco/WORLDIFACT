import test from 'node:test'
import assert from 'node:assert/strict'
import { PLAN_CATALOG } from '../server/generationEconomics.ts'
import { STORAGE_PLAN_GB, STORAGE_PREPAID_MONTHS, STORAGE_POLICY_REVISION,
  STORAGE_MIN_MARGIN_BPS, storageAllowanceForPayment, mayReserveUserStorage } from '../server/storageQuota.ts'

const receipt = (plan = 'creator') => ({
  source: 'verified-subscription-ledger', plan, amountCents: PLAN_CATALOG[plan].amountCents,
  awardedPoints: PLAN_CATALOG[plan].credits, active: true, billingHold: false, providerDebtCents: 0,
})

test('verified funded plans reserve worst-case GPU, overhead, target profit and 12 months of R2', () => {
  assert.equal(STORAGE_PREPAID_MONTHS, 12)
  assert.equal(STORAGE_MIN_MARGIN_BPS, 2500)
  assert.equal(STORAGE_POLICY_REVISION, 'worldifact-storage-funded-v1')
  for (const [plan, gb] of Object.entries(STORAGE_PLAN_GB)) {
    const allowance = storageAllowanceForPayment(receipt(plan))
    assert.equal(allowance.admission, 'eligible-for-backend-quota-check')
    assert.equal(allowance.effectiveGb, gb)
    assert.equal(allowance.allowedNewBytes, gb * 1_000_000_000)
    assert.equal(allowance.requiresAtomicUploadAdmission, true)
    assert.ok(allowance.targetProfitReserveCents >= Math.ceil(PLAN_CATALOG[plan].amountCents * .25))
    assert.ok(allowance.estimatedStorageReserveCents > 0)
  }
})
test('free, expired, admin promo, disputed, underpaid and unsettled accounts get no new quota', () => {
  for (const value of [null, {}, { ...receipt(), active:false }, { ...receipt(), billingHold:true },
    { ...receipt(), amountCents:2998 }, { ...receipt(), awardedPoints:1499 },
    { ...receipt(), providerDebtCents:3000 }, { ...receipt(), source:'admin-promo' },
    { ...receipt(), source:'paid-topup-unverified' }, { ...receipt(), plan:'constructor' },
    { ...receipt(), providerDebtCents:NaN }, { ...receipt(), providerDebtCents:-1 }]) {
    const allowance = storageAllowanceForPayment(value)
    assert.equal(allowance.allowedNewBytes, 0)
    assert.equal(allowance.admission, 'no-verified-funded-plan')
    assert.equal(mayReserveUserStorage(allowance, 0, 0, 1), false)
  }
})
test('strict quota admission handles existing bytes and in-flight reservations', () => {
  const a = storageAllowanceForPayment(receipt())
  assert.equal(mayReserveUserStorage(a, 0, 0, a.allowedNewBytes), true)
  assert.equal(mayReserveUserStorage(a, 0, 1, a.allowedNewBytes), false)
  assert.equal(mayReserveUserStorage(a, a.allowedNewBytes - 10, 5, 5), true)
  assert.equal(mayReserveUserStorage(a, a.allowedNewBytes - 10, 5, 6), false)
  for (const bad of [-1, NaN, Infinity, 1.5]) {
    assert.equal(mayReserveUserStorage(a, bad, 0, 1), false)
    assert.equal(mayReserveUserStorage(a, 0, bad, 1), false)
    assert.equal(mayReserveUserStorage(a, 0, 0, bad), false)
  }
  assert.equal(mayReserveUserStorage(a, 0, 0, Number.MAX_SAFE_INTEGER), false)
  assert.equal(mayReserveUserStorage(a, 0, 0, 0), false)
})
