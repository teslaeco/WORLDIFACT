/** Exact-job accounting read only. No import, reservation, provider or R2 calls. */
import { OWNER_SCOPE_SHA256 } from '../owner_account_read/worker.mjs'
import { JOB_ID, validImportBudget } from '../operator_import_bridge/worker.mjs'

const HASH = /^[a-f0-9]{64}$/
const UUID = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/
const object = value => !!value && typeof value === 'object' && !Array.isArray(value)
const json = (value, status = 200) => Response.json(value, { status, headers: { 'Cache-Control': 'private, no-store' } })
export function validRecoveryBudgetRead(value, ownerHash = OWNER_SCOPE_SHA256, now = Date.now()) {
  const at = Date.parse(value?.readAt)
  return object(value) && Object.keys(value).length === 8 && value.providerCalls === 0 && value.revision === 'general3d-recovery-budget-read-v1' &&
    value.verified === true && value.readOnly === true && value.jobId === JOB_ID && value.ownerScopeSha256 === ownerHash &&
    Number.isFinite(at) && at <= now && now - at < 300000 && validImportBudget(value.budget, ownerHash, now)
}
export async function recoveryBudgetBridge(request, namespace, scope, { ownerHash = OWNER_SCOPE_SHA256, now = Date.now } = {}) {
  const at = now(), url = new URL(request.url)
  if (!object(scope) || Object.keys(scope).length !== 3 || !UUID.test(scope.uid ?? '') || !HASH.test(scope.proof ?? '') ||
      !Number.isSafeInteger(scope.expiresAt) || scope.expiresAt <= at || scope.expiresAt > at + 180000 ||
      request.method !== 'GET' || url.pathname !== '/budget' || url.search || request.body !== null ||
      request.headers.get('X-WORLDIFACT-Recovery-Budget-Proof') !== scope.proof)
    return json({ verified: false, readOnly: true }, 403)
  const digest = [...new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(scope.uid)))].map(byte => byte.toString(16).padStart(2, '0')).join('')
  if (digest !== ownerHash) return json({ verified: false, readOnly: true }, 403)
  try {
    const stub = namespace.get(namespace.idFromName('account:v1:' + scope.uid))
    const response = await stub.fetch(new Request('https://entitlements.internal/operator-run-budget', { method: 'GET', redirect: 'manual',
      headers: { 'X-WORLDIFACT-Verified-Account': scope.uid }, signal: AbortSignal.timeout(Math.min(15000, scope.expiresAt - now())) }))
    if (response.status !== 200 || !response.headers.get('content-type')?.includes('application/json')) throw new Error('READ_UNAVAILABLE')
    const reader = response.body?.getReader(); if (!reader) throw new Error('READ_UNAVAILABLE')
    const chunks = []; let size = 0
    try {
      for (;;) {
        const { done, value } = await reader.read(); if (done) break
        size += value.byteLength; if (size > 196608) throw new Error('READ_TOO_LARGE'); chunks.push(value)
      }
    } finally { await reader.cancel().catch(() => {}) }
    const raw = new Uint8Array(size); let offset = 0
    for (const chunk of chunks) { raw.set(chunk, offset); offset += chunk.byteLength }
    const budget = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(raw))
    if (now() >= scope.expiresAt || !validImportBudget(budget, ownerHash, now())) throw new Error('READ_UNVERIFIED')
    return json({ revision: 'general3d-recovery-budget-read-v1', verified: true, readOnly: true, jobId: JOB_ID,
      ownerScopeSha256: ownerHash, readAt: new Date(now()).toISOString(), budget, providerCalls: 0 })
  } catch { return json({ verified: false, readOnly: true }, 503) }
}
