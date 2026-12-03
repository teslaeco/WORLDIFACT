import test from 'node:test'
import assert from 'node:assert/strict'
import { balance, capacity, count, hierarchy, multiply, pieces, quotient } from '../public/tools/kalkulator-81632/calculator.mjs'

test('examples from WORLDIFACT, including exact water volume and occupancy', () => {
  assert.deepEqual([1, 2, 8, 16, 32].map(d => capacity(81632, d).full), [81632n, 40816n, 10204n, 5102n, 2551n])
  assert.deepEqual(capacity(81632, 4096), { full: 19n, remaining: 3808n, needed: 20n, vacant: 288n, allocated: 77824n })
  assert.deepEqual(balance(81632, 4096), { each: 19n, larger: 3808n, smaller: 288n, reserve: 3808n, allocated: 77824n })
  assert.equal(quotient(81632, 4096), '19,9296875')
  const h = hierarchy(81632, 32, 8, 16)
  assert.deepEqual(h.reserves, [0n, 224n, 3584n])
  assert.deepEqual([h.teams, h.assigned, h.remaining], [4864n, 77824n, 3808n])
})

test('one effective cut per original object versus one cut in the whole batch', () => {
  assert.equal(pieces(1, 1), 2n)
  assert.equal(pieces(8, 1), 16n)
  assert.equal(pieces(8, 1, 'total'), 9n)
  assert.equal(pieces(8, 0), 8n)
  assert.equal(pieces(0, 0, 'total'), 0n)
  assert.throws(() => pieces(0, 1, 'total'))
  assert.throws(() => pieces(8, 1, 'other'))
  assert.equal(multiply(1, 1), 1n)
  assert.equal(quotient(1, 1), '1')
})

test('empty groups, zeros, odd counts, exact fractions and numbers above 2^53', () => {
  assert.equal(capacity(0, 32).needed, 0n)
  assert.equal(balance(3, 8).smaller, 5n)
  assert.equal(quotient(8, 3), '8/3')
  assert.equal(quotient(0, 999), '0')
  assert.equal(quotient(4, 6), '2/3')
  assert.equal(count('81 632'), 81632n)
  assert.equal(count('8 000 000 000 000 000 001'), 8000000000000000001n)
  assert.equal(multiply('9007199254740993', 3), 27021597764222979n)
  for (const bad of ['1.1', '1e3', '3 4', '', '-2', 9007199254740992]) assert.throws(() => count(bad))
  assert.throws(() => capacity(1, 0))
})

test('all people accounted for across group sizes and hierarchy stages', () => {
  for (let n = 0n; n < 260n; n++) {
    for (let g = 1n; g <= 12n; g++) {
      const c = capacity(n, g)
      const b = balance(n, g)
      assert.equal(c.full * g + c.remaining, n)
      assert.equal(c.needed * g - c.vacant, n)
      assert.ok(c.remaining >= 0n && c.remaining < g)
      assert.equal(b.smaller * b.each + b.larger * (b.each + 1n), n)
      const h = hierarchy(n, g, 3, 4)
      assert.equal(h.assigned + h.remaining, n)
      assert.equal(h.teams * 4n, h.assigned)
    }
  }
})
