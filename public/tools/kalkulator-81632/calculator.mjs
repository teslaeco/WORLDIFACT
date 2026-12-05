// Exact integer operations for counts. All result fields representing quantities are BigInt.
export function count(value) {
  if (typeof value === 'number' && !Number.isSafeInteger(value)) {
    throw new RangeError('Podaj dużą liczbę jako tekst lub BigInt.')
  }
  const text = String(value).trim()
  if (!/^(?:\d+|\d{1,3}(?:[ \u00A0\u202F]\d{3})+)$/.test(text)) {
    throw new RangeError('Wpisz nieujemną liczbę całkowitą.')
  }
  return BigInt(text.replace(/[ \u00A0\u202F]/g, ''))
}

function positive(value) {
  const n = count(value)
  if (n === 0n) throw new RangeError('Dzielnik musi być większy od zera.')
  return n
}

export function capacity(total, size) {
  const n = count(total)
  const d = positive(size)
  const full = n / d
  const remaining = n % d
  const needed = full + (remaining > 0n ? 1n : 0n)
  return { full, remaining, needed, vacant: needed * d - n, allocated: full * d }
}

export function balance(total, groups) {
  const n = count(total)
  const g = positive(groups)
  const each = n / g
  const larger = n % g
  return { each, larger, smaller: g - larger, reserve: larger, allocated: each * g }
}

export function hierarchy(total, groups, subgroups, teamSize) {
  const n = count(total)
  const g = positive(groups)
  const s = positive(subgroups)
  const t = positive(teamSize)
  const first = balance(n, g)
  const second = balance(first.each, s)
  const last = capacity(second.each, t)
  const reserves = [first.reserve, second.reserve * g, last.remaining * g * s]
  const teams = last.full * g * s
  return { first, second, last, reserves, teams, assigned: teams * t,
    remaining: reserves.reduce((sum, reserve) => sum + reserve, 0n) }
}

// A single effective cut splits exactly one existing piece into two.
export function pieces(objects, cuts, scope = 'each') {
  const n = count(objects)
  const k = count(cuts)
  if (scope === 'each') return n * (k + 1n)
  if (scope !== 'total') throw new RangeError('Wybierz sposób liczenia cięć.')
  if (n === 0n && k > 0n) throw new RangeError('Do wykonania cięcia potrzebny jest co najmniej jeden przedmiot.')
  return n + k
}

export function multiply(sets, perSet) {
  return count(sets) * count(perSet)
}

// Give an exact decimal when it terminates; otherwise return the reduced fraction.
export function quotient(total, divisor) {
  const n = count(total)
  const d = positive(divisor)
  let a = n, b = d
  while (b !== 0n) [a, b] = [b, a % b]
  const numerator = n / a
  const denominator = d / a
  let rest = denominator
  for (const factor of [2n, 5n]) {
    while (rest % factor === 0n) rest /= factor
  }
  if (rest !== 1n) return numerator + '/' + denominator
  let r = numerator % denominator
  let result = String(numerator / denominator)
  if (r === 0n) return result
  result += ','
  while (r !== 0n) {
    r *= 10n
    result += String(r / denominator)
    r %= denominator
  }
  return result
}
