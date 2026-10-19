import test from 'node:test'
import assert from 'node:assert/strict'
import { studioAdmissionAlert, STUDIO_ADMISSION_STALL_MS } from '../src/lib/studioAdmissionTriage.ts'

const t = 1_800_000_000_000

test('90-second staged hold is marked for review, without asserting cost or dispatch', () => {
  assert.deepEqual(studioAdmissionAlert({ phase: 'staged', accountState: 'reserved', accountCreatedAt: t, now: t + STUDIO_ADMISSION_STALL_MS }), {
    revision: 'studio-admission-stall-v1', reason: 'STAGED_START_UNCONFIRMED', ageSeconds: 90, operatorReviewRequired: true,
  })
})

test('authorized-but-unqueued request is a distinct operator review signal', () => {
  assert.deepEqual(studioAdmissionAlert({ phase: 'authorized', accountState: 'reserved', accountCreatedAt: t, now: t + 120_000 })?.reason,
    'AUTHORIZED_QUEUE_UNCONFIRMED')
})

test('fresh requests and jobs with terminal ledgers do not trigger the stalled-hold signal', () => {
  for (const phase of ['staged', 'authorized'] as const) {
    assert.equal(studioAdmissionAlert({ phase, accountState: 'reserved', accountCreatedAt: t, now: t + 89_999 }), undefined)
    for (const state of ['failed','completed'] as const)
      assert.equal(studioAdmissionAlert({ phase, accountState: state, accountCreatedAt: t, now: t + 180_000 }), undefined)
  }
})

test('missing or untrusted timestamps are never presented as proof of an incident', () => {
  for (const stamp of [undefined, 0, -1, NaN, Infinity, t + 100_000]) {
    assert.equal(studioAdmissionAlert({ phase: 'staged', accountState: 'reserved', accountCreatedAt: stamp, now: t }), undefined)
  }
  assert.equal(studioAdmissionAlert({ accountState: 'reserved', accountCreatedAt: t, now: t + 180_000 }), undefined)
})
