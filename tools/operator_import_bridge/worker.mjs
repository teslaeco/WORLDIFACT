/** One reviewed owner asset, one import POST. This bridge cannot generate,
 * reserve, settle, refund, accept arbitrary keys, or call an external provider. */
import { OWNER_SCOPE_SHA256 } from '../owner_account_read/worker.mjs'
import { IMAGE, RUN_ID, APPROVAL_ID, validSummary, same, hasEmptyBridgeBody } from '../operator_budget_bridge/worker.mjs'
import { readImportedStudioModel } from '../../src/lib/studioImportedModel.ts'

export const JOB_ID = 'd36f2ef3-0dc8-4a60-bcec-8362b4cab896'
export const ADMISSION_FINGERPRINT = '4318462f7c2fb8df4362c39382c7bd01876837ede7ecde04212c845f1128b2cd'
export const PROMPT = 'Original friendly sandstone character wearing a backward black cap, dark green hoodie, black cargo trousers, green sneakers and gold accessories. Preserve the supplied front silhouette. Single-image conditioning; unseen surfaces are inferred. Digital GAME asset; manufacturing unvalidated.'
const HASH = /^[a-f0-9]{64}$/
const UUID = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/
const attempted = new WeakSet()
const object = value => !!value && typeof value === 'object' && !Array.isArray(value)
const exact = (value, fields) => object(value) && Object.keys(value).length === fields.length && fields.every(key => Object.hasOwn(value, key))
const integer = value => Number.isSafeInteger(value) && value > 0
const fail = () => { throw new Error('OPERATOR_IMPORT_UNVERIFIED') }
const json = (value, status = 200) => Response.json(value, { status, headers: { 'Cache-Control': 'private, no-store', 'Referrer-Policy': 'no-referrer' } })

export function validImportBudget(value, ownerHash = OWNER_SCOPE_SHA256, now = Date.now()) {
  if (!validSummary(value, ownerHash, now) || value.readOnly !== true || value.blockReasons.length ||
      value.committedCents !== 2000 || value.remainingCents !== 0 || value.reservations.length !== 1) return false
  const row = value.reservations[0]
  return row.runId === RUN_ID && row.approvalId === APPROVAL_ID && row.jobId === JOB_ID && row.image === IMAGE &&
    row.scope === ownerHash && row.fingerprint === ADMISSION_FINGERPRINT && row.capCents === 2000 &&
    same(row.breakdown, { planningCents: 0, imageCents: 0, gpuCents: 600, storageCents: 1400, transferCents: 0 })
}

function validModel(model, expectedResultSha256, now) {
  return exact(model, ['id', 'fingerprint', 'prompt', 'at', 'completedAt', 'resultSha256', 'downloadAllowed', 'preview', 'imported']) &&
    model.id === JOB_ID && HASH.test(model.fingerprint ?? '') && model.prompt === PROMPT &&
    integer(model.at) && model.at <= now && integer(model.completedAt) && model.completedAt >= model.at && model.completedAt <= now &&
    model.resultSha256 === expectedResultSha256 && model.downloadAllowed === true &&
    exact(model.preview, ['sha256', 'bytes', 'mime']) && HASH.test(model.preview.sha256 ?? '') &&
    integer(model.preview.bytes) && model.preview.bytes >= 20 && model.preview.bytes <= 50_000_000 &&
    model.preview.mime === 'model/gltf-binary' && !!readImportedStudioModel(model.imported)
}

function modelProjection(value, expectedResultSha256, now) {
  if (!exact(value, ['model'])) fail()
  if (value.model === null) return null
  const raw = value.model, saved = raw?.importedRecord
  if (!object(saved) || saved.revision !== 'general3d-owner-library-v1' || raw.id !== JOB_ID || raw.fingerprint !== saved.fingerprint ||
      raw.prompt !== saved.prompt || raw.at !== saved.at || raw.completedAt !== saved.completedAt) fail()
  const model = { id: saved.id, fingerprint: saved.fingerprint, prompt: saved.prompt, at: saved.at, completedAt: saved.completedAt,
    resultSha256: saved.resultSha256, downloadAllowed: raw.downloadAllowed,
    preview: { sha256: saved.preview?.sha256, bytes: saved.preview?.bytes, mime: saved.preview?.mime },
    imported: readImportedStudioModel(saved.imported) }
  if (!validModel(model, expectedResultSha256, now)) fail()
  return model
}

export function validImportEnvelope(value, expectedResultSha256, ownerHash = OWNER_SCOPE_SHA256, now = Date.now()) {
  if (!HASH.test(expectedResultSha256 ?? '') || !exact(value, ['revision', 'ownerScopeSha256', 'jobId', 'verified', 'phase', 'postAttempted', 'readOnly', 'readAt', 'model', 'budget']) ||
      value.revision !== 'worldifact-operator-import-bridge-v1' || value.ownerScopeSha256 !== ownerHash || value.jobId !== JOB_ID ||
      value.verified !== true || typeof value.postAttempted !== 'boolean' || value.readOnly !== !value.postAttempted ||
      !['EXISTING_IMPORT_VERIFIED', 'IMPORT_VERIFIED', 'IMPORT_ACK_RECONCILED', 'STATUS_VERIFIED'].includes(value.phase) ||
      ['IMPORT_VERIFIED', 'IMPORT_ACK_RECONCILED'].includes(value.phase) !== value.postAttempted ||
      !Number.isFinite(Date.parse(value.readAt)) || Date.parse(value.readAt) > now || now - Date.parse(value.readAt) >= 180000 ||
      !validImportBudget(value.budget, ownerHash, now) || !validModel(value.model, expectedResultSha256, now)) return false
  return true
}

async function boundedJson(response) {
  if (![200, 201, 400, 403, 404, 405, 409, 429, 503].includes(response.status) || !response.headers.get('content-type')?.includes('application/json')) fail()
  const reader = response.body?.getReader(); if (!reader) fail()
  const chunks = []; let size = 0
  try {
    for (;;) {
      const { done, value } = await reader.read(); if (done) break
      size += value.byteLength; if (size > 196608) fail(); chunks.push(value)
    }
    const result = new Uint8Array(size); let offset = 0
    for (const chunk of chunks) { result.set(chunk, offset); offset += chunk.byteLength }
    return { status: response.status, body: JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(result)) }
  } finally { await reader.cancel().catch(() => {}) }
}

/** Fixture seams are construction-only; production source passes no overrides. */
export async function operatorImportBridge(request, namespace, scope, { ownerHash = OWNER_SCOPE_SHA256, now = Date.now } = {}) {
  const startedAt = now(), url = new URL(request.url)
  if (!exact(scope, ['uid', 'proof', 'expiresAt', 'expectedResultSha256']) || !UUID.test(scope.uid ?? '') || !HASH.test(scope.proof ?? '') ||
      !HASH.test(scope.expectedResultSha256 ?? '') || request.headers.get('X-WORLDIFACT-Operator-Import-Proof') !== scope.proof ||
      !integer(scope.expiresAt) || startedAt >= scope.expiresAt || scope.expiresAt - startedAt > 180000 || url.search ||
      !(request.method === 'POST' && url.pathname === '/import' || request.method === 'GET' && url.pathname === '/status'))
    return json({ verified: false, error: 'OPERATOR_IMPORT_DENIED' }, 403)
  const actualOwner = [...new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(scope.uid)))].map(byte => byte.toString(16).padStart(2, '0')).join('')
  if (actualOwner !== ownerHash || !await hasEmptyBridgeBody(request)) return json({ verified: false, error: 'OPERATOR_IMPORT_DENIED' }, 403)
  let budget = null, model = null, phase = 'READ_BUDGET', postAttempted = false
  const envelope = verified => ({ revision: 'worldifact-operator-import-bridge-v1', ownerScopeSha256: ownerHash, jobId: JOB_ID,
    verified, phase, postAttempted, readOnly: !postAttempted, readAt: new Date(now()).toISOString(), model, budget })
  const success = () => { if (now() >= scope.expiresAt) fail(); return json(envelope(true)) }
  try {
    const stub = namespace.get(namespace.idFromName('account:v1:' + scope.uid))
    async function call(path, method = 'GET') {
      const remaining = scope.expiresAt - now(); if (remaining <= 0) fail()
      const body = method === 'POST' ? JSON.stringify({ jobId: JOB_ID, prompt: PROMPT, resultSha256: scope.expectedResultSha256 }) : undefined
      return boundedJson(await stub.fetch(new Request('https://entitlements.internal' + path, {
        method, redirect: 'manual', headers: { 'X-WORLDIFACT-Verified-Account': scope.uid, ...(body ? {
          'X-WORLDIFACT-Import-Approval': 'IMPORT-VERIFIED-OWNER-MODEL', 'Content-Type': 'application/json',
          'Content-Length': String(new TextEncoder().encode(body).byteLength),
        } : {}) }, ...(body ? { body } : {}), signal: AbortSignal.timeout(Math.min(method === 'POST' ? 120000 : 15000, remaining)),
      })))
    }
    async function readBudget() {
      const answer = await call('/operator-run-budget')
      budget = answer.body
      if (answer.status !== 200 || !validImportBudget(budget, ownerHash, now())) fail()
    }
    async function readModel() {
      const answer = await call('/generation-v3/studio-library/' + JOB_ID)
      if (answer.status !== 200) fail()
      model = modelProjection(answer.body, scope.expectedResultSha256, now())
    }
    await readBudget()
    phase = 'READ_LIBRARY'; await readModel()
    if (model) { phase = request.method === 'GET' ? 'STATUS_VERIFIED' : 'EXISTING_IMPORT_VERIFIED'; return success() }
    if (request.method === 'GET') { phase = 'IMPORT_NOT_OBSERVED'; return json(envelope(false)) }
    if (attempted.has(scope)) { phase = 'POST_ALREADY_ATTEMPTED_READ_ONLY'; return json(envelope(false)) }
    phase = 'IMPORT_ONCE'; attempted.add(scope); postAttempted = true
    let acknowledged = false
    try {
      const answer = await call('/imported-model-library', 'POST')
      acknowledged = [200, 201].includes(answer.status) && answer.body?.imported === true && answer.body.id === JOB_ID && typeof answer.body.repeated === 'boolean'
    } catch { /* Read the same immutable record; never repeat an ambiguous POST. */ }
    phase = 'RECONCILE_IMPORT'
    const reservation = budget.reservations[0]
    await readBudget()
    if (!same(budget.reservations[0], reservation)) fail()
    await readModel()
    if (!model) { phase = 'IMPORT_UNCONFIRMED'; return json(envelope(false)) }
    phase = acknowledged ? 'IMPORT_VERIFIED' : 'IMPORT_ACK_RECONCILED'
    return success()
  } catch { return json(envelope(false), 503) }
}
