import test from 'node:test'
import assert from 'node:assert/strict'
import { STUDIO_AUTO_POLL_LIMIT_MS, studioAutoPollExpired } from '../src/lib/studioProtocol.ts'

test('automatic status polling is bounded by the immutable server receipt', () => {
  const issued = '2026-10-23T10:00:00.000Z'
  const start = Date.parse(issued)
  assert.equal(STUDIO_AUTO_POLL_LIMIT_MS, 45 * 60_000)
  assert.equal(studioAutoPollExpired(issued, start + 24 * 60_000), false)
  assert.equal(studioAutoPollExpired(issued, start + 35 * 60_000), false)
  assert.equal(studioAutoPollExpired(issued, start + STUDIO_AUTO_POLL_LIMIT_MS - 1), false)
  assert.equal(studioAutoPollExpired(issued, start + STUDIO_AUTO_POLL_LIMIT_MS), true)
  assert.equal(studioAutoPollExpired(issued, start + 477 * 60_000), true)
  assert.equal(studioAutoPollExpired('invalid-date', start + 477 * 60_000), false)
  assert.equal(studioAutoPollExpired(issued, Number.NaN), false)
  assert.equal(studioAutoPollExpired(issued, start - 1), false)
})
