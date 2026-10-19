import test from 'node:test'
import assert from 'node:assert/strict'
import { parseStudioJob } from '../src/lib/studioClient.ts'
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

test('client shows verified stalled alert and retains original job identity', () => {
  const id = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'
  const job = parseStudioJob({ job: { id, state: 'pending', admissionPhase: 'staged',
    admissionAlert: { revision: 'studio-admission-stall-v1', reason: 'STAGED_START_UNCONFIRMED', ageSeconds: 110, operatorReviewRequired: true } } }, id)
  assert.equal(job.id, id)
  assert.equal(job.admissionAlert?.operatorReviewRequired, true)
  assert.match(job.detail, /Operator review is required/)
})

test('client rejects a forged conflicting-phase stall alert', () => {
  const id = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'
  const job = parseStudioJob({ job: { id, state: 'pending', admissionPhase: 'staged',
    admissionAlert: { revision: 'studio-admission-stall-v1', reason: 'AUTHORIZED_QUEUE_UNCONFIRMED', ageSeconds: 110, operatorReviewRequired: true } } }, id)
  assert.equal(job.admissionAlert, undefined)
})
