/** Owner-only account reads through an existing remote Durable Object binding.
 * No provider, reservation, grant, reconciliation or settlement route exists here.
 */
export const OWNER_SCOPE_SHA256 = '55055d5f79ce5573d5fb08fb0b0ca7295fe32385ba172872dc2843b51d5d7249'
const UUID = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/
const MAX_PAGES = 16
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value)
const integer = value => Number.isSafeInteger(value) && value >= 0
const fail = () => { throw new Error('ACCOUNT_READ_UNAVAILABLE') }
const json = (value, status = 200) => Response.json(value, { status, headers: { 'Cache-Control': 'private, no-store', 'Referrer-Policy': 'no-referrer' } })

async function boundedJson(response) {
  if (response.status !== 200 || !response.headers.get('content-type')?.includes('application/json')) fail()
  const reader = response.body?.getReader()
  if (!reader) fail()
  const chunks = []; let size = 0
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      size += value.byteLength
      if (size > 131072) fail()
      chunks.push(value)
    }
    const bytes = new Uint8Array(size); let offset = 0
    for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.byteLength }
    return JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes))
  } finally { await reader.cancel().catch(() => {}) }
}

export function validPoints(value) {
  return object(value) && value.status === 'known' && integer(value.balance) && integer(value.held) &&
    value.balance <= 1_000_000 && value.held <= 1_000_000 && Number.isSafeInteger(value.available) && value.balance - value.held === value.available
}

function funding(value) {
  if (!object(value) || value.version !== 1 || value.readOnly !== true || value.currency !== 'USD' || !validPoints(value.customerPoints) ||
      !object(value.providerBudget) || !object(value.jobs) || !['partial', 'complete', 'unavailable', 'invalid'].includes(value.jobs.scanStatus) ||
      typeof value.jobs.partial !== 'boolean' || !integer(value.jobs.scanned) || value.jobs.scanned > 256) fail()
  // Only the documented read-only projection is retained, never extra fields.
  return Object.fromEntries(['version', 'readOnly', 'currency', 'customerPoints', 'providerBudget', 'jobs', 'supportGrantClaims', 'paidMembershipLiability']
    .filter(key => Object.hasOwn(value, key)).map(key => [key, value[key]]))
}

function pageCursor(value, previous) {
  if (typeof value.hasMore !== 'boolean' || (value.hasMore
    ? typeof value.nextCursor !== 'string' || !UUID.test(value.nextCursor) || previous !== null && value.nextCursor <= previous
    : value.nextCursor !== null)) fail()
  return value.nextCursor
}

/** The optional ownerHash/clock are internal fixture seams; requests cannot set them. */
export async function ownerAccountSnapshot(request, namespace, scope, { now = Date.now, ownerHash = OWNER_SCOPE_SHA256 } = {}) {
  const startedAt = now()
  if (request.method !== 'GET' || new URL(request.url).pathname !== '/snapshot' || new URL(request.url).search ||
      !object(scope) || typeof scope.uid !== 'string' || !UUID.test(scope.uid) ||
      !/^[a-f0-9]{64}$/.test(scope.proof ?? '') || request.headers.get('X-WORLDIFACT-Owner-Read-Proof') !== scope.proof ||
      !Number.isSafeInteger(scope.expiresAt) || startedAt >= scope.expiresAt || scope.expiresAt - startedAt > 240000)
    return json({ error: 'OWNER_READ_DENIED' }, 403)
  const hash = [...new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(scope.uid)))].map(byte => byte.toString(16).padStart(2, '0')).join('')
  if (hash !== ownerHash) return json({ error: 'OWNER_READ_DENIED' }, 403)
  try {
    const stub = namespace.get(namespace.idFromName(`account:v1:${scope.uid}`))
    async function read(path, body) {
      if (now() >= scope.expiresAt) fail()
      // This small allowlist is independent of externally supplied URLs/bodies.
      if (!/^\/generation-funding(?:\?pendingAfter=[a-f0-9-]{36})?$/.test(path) && !['/provider-reconciliation-pending', '/admin-history'].includes(path)) fail()
      return boundedJson(await stub.fetch(new Request(`https://entitlements.internal/generation-v3${path}`, {
        method: body === undefined ? 'GET' : 'POST', headers: { 'X-WORLDIFACT-Verified-Account': scope.uid },
        ...(body === undefined ? {} : { body: JSON.stringify(body) }), signal: AbortSignal.timeout(Math.min(5000, scope.expiresAt - now())),
      })))
    }
    const first = await read('/generation-funding')
    const initialFunding = funding(first)
    const heldJobs = [], heldIds = new Set()
    let heldPage = first.pendingCostReviews, heldCursor = null, heldComplete = false, heldPages = 0
    for (; heldPages < MAX_PAGES; heldPages++) {
      if (!object(heldPage) || heldPage.version !== 1 || !Array.isArray(heldPage.items) || heldPage.items.length > 8 ||
          !['partial', 'complete', 'unavailable'].includes(heldPage.scanStatus)) fail()
      const next = pageCursor(heldPage, heldCursor)
      for (const row of heldPage.items) {
        if (!object(row) || !UUID.test(row.id ?? '') || heldIds.has(row.id) || heldCursor !== null && row.id <= heldCursor ||
            !['studio', 'blueprint'].includes(row.channel) || !['astra', 'sol', 'luna'].includes(row.model) ||
            !['held', 'pending-cost'].includes(row.state) || !integer(row.at) || !integer(row.heldPoints) || row.heldPoints === 0) fail()
        heldIds.add(row.id); heldJobs.push(row)
      }
      if (!heldPage.hasMore) { heldComplete = heldPage.scanStatus === 'complete'; heldPages++; break }
      if (heldPages + 1 === MAX_PAGES) { heldPages++; break }
      heldCursor = next
      const following = await read('/generation-funding?pendingAfter=' + heldCursor)
      funding(following)
      heldPage = following.pendingCostReviews
    }
    const pendingStudioIds = [], pendingBlueprintIds = [], pendingIds = new Set()
    let pendingCursor = null, pendingComplete = false, pendingPages = 0
    for (; pendingPages < MAX_PAGES; pendingPages++) {
      const page = await read('/provider-reconciliation-pending', { cursor: pendingCursor })
      if (!object(page) || !Array.isArray(page.ids) || !Array.isArray(page.blueprintIds) || page.ids.length + page.blueprintIds.length > 8) fail()
      const next = pageCursor(page, pendingCursor)
      for (const id of [...page.ids, ...page.blueprintIds]) {
        if (!UUID.test(id) || pendingIds.has(id) || pendingCursor !== null && id <= pendingCursor) fail()
        pendingIds.add(id)
      }
      pendingStudioIds.push(...page.ids); pendingBlueprintIds.push(...page.blueprintIds)
      if (!page.hasMore) { pendingComplete = true; pendingPages++; break }
      pendingCursor = next
    }
    const admin = await read('/admin-history')
    if (!object(admin) || admin.costsAreInvoices !== false || !Array.isArray(admin.history) || admin.history.length > 100 || typeof admin.truncated !== 'boolean') fail()
    for (const row of admin.history) {
      if (!object(row) || !UUID.test(row.id ?? '') || !['reserved', 'completed', 'failed'].includes(row.state) ||
          !['studio', 'blueprint'].includes(row.channel) || !['astra', 'sol', 'luna'].includes(row.model) || !integer(row.at) ||
          !integer(row.reservedProviderCents) || row.reservedProviderCents > 100000 || row.actualProviderCents !== null ||
          row.maximumLiabilityMicroUsd !== null && (!integer(row.maximumLiabilityMicroUsd) || row.maximumLiabilityMicroUsd > row.reservedProviderCents * 10000) ||
          !['authenticated-oracle-liability-bound', 'reserved-ceiling'].includes(row.costEvidence)) fail()
    }
    const latestFunding = funding(await read('/generation-funding'))
    const stablePoints = JSON.stringify(initialFunding.customerPoints) === JSON.stringify(latestFunding.customerPoints)
    const completeScan = latestFunding.jobs.scanStatus === 'complete' && latestFunding.jobs.partial === false
    const snapshotComplete = heldComplete && pendingComplete && !admin.truncated && stablePoints && completeScan
    const historicalLiabilitiesFullyKnown = snapshotComplete && latestFunding.jobs.states?.unknown === 0 &&
      latestFunding.jobs.fundingEvidence?.unknownAmountRecords === 0 && latestFunding.paidMembershipLiability?.unresolvedJobs === 0 &&
      pendingStudioIds.length === 0 && pendingBlueprintIds.length === 0 && admin.history.every(row => row.maximumLiabilityMicroUsd !== null)
    return json({ revision: 'worldifact-owner-account-snapshot-v1', readOnly: true, ownerScopeSha256: hash,
      startedAt: new Date(startedAt).toISOString(), readAt: new Date(now()).toISOString(), atomicAcrossPages: false,
      snapshotComplete, historicalLiabilitiesFullyKnown,
      stablePoints, initialFunding, latestFunding, heldJobs, heldScan: { complete: heldComplete, pages: heldPages, limit: MAX_PAGES },
      pendingStudioIds, pendingBlueprintIds, pendingScan: { complete: pendingComplete, pages: pendingPages, limit: MAX_PAGES }, admin })
  } catch { return json({ error: 'ACCOUNT_READ_UNAVAILABLE' }, 503) }
}
