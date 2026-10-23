import test from 'node:test'
import assert from 'node:assert/strict'
import { PLAN_CATALOG } from '../server/generationEconomics.ts'
import { STORAGE_PLAN_GB, STORAGE_PREPAID_MONTHS, STORAGE_POLICY_REVISION,
  STORAGE_MIN_MARGIN_BPS, STORAGE_10K_ACCOUNT_TARGET_GB, storageAllowanceForPayment, storageAllowanceForPaidTopups, mayReserveUserStorage } from '../server/storageQuota.ts'

const receipt = (plan = 'creator') => ({
  source: 'verified-subscription-ledger', plan, amountCents: PLAN_CATALOG[plan].amountCents,
  awardedPoints: PLAN_CATALOG[plan].credits, active: true, billingHold: false, providerDebtCents: 0,
})

test('verified funded plans reserve worst-case GPU, overhead, target profit and 12 months of R2', () => {
  assert.equal(STORAGE_PREPAID_MONTHS, 12)
  assert.equal(STORAGE_MIN_MARGIN_BPS, 2500)
  assert.equal(STORAGE_PLAN_GB.creator, 5)
  assert.equal(STORAGE_10K_ACCOUNT_TARGET_GB, 65_000)
  assert.equal(STORAGE_POLICY_REVISION, 'worldifact-storage-funded-v2')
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

test('verified one-time 1500-point topups grant finite R2 storage, deduped and not perpetual', () => {
  const now = 1800000000000
  const paid = now - 10000
  const one = {source:'verified-topup-ledger',paymentId:'pi_AB123456789123',amountCents:2999,
    awardedPoints:1500,paidAt:paid,leaseExpiresAt:now+360*86400000,reversed:false,providerDebtCents:0}
  const good = storageAllowanceForPaidTopups([one],now)
  assert.equal(good.effectiveGb,5)
  assert.equal(good.allowedNewBytes,5e9)
  assert.equal(storageAllowanceForPaidTopups([{...one,paymentId:'pi_XY123456789123'},one],now).effectiveGb,10)
  for (const bad of [
    [one,one], [{...one,reversed:true}], [{...one,source:'admin-promo'}],
    [{...one,amountCents:0}], [{...one,leaseExpiresAt:now-1}],
    [{...one,leaseExpiresAt:paid+370*86400000}],
    [{...one,providerDebtCents:5000}], [{...one,paymentId:'forged'}],
  ]) assert.equal(storageAllowanceForPaidTopups(bad,now).allowedNewBytes,0)
  assert.equal(storageAllowanceForPaidTopups([],now).allowedNewBytes,0)
})
