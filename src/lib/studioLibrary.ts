import { STUDIO_MODEL_LIMIT, readStudioGenerationTiming, type StudioLibraryModel, type StudioLibraryPage } from './studioProtocol.ts'
import { validateStudioArtifactHeader, type StudioArtifactFormat } from './studioArtifact.ts'
import { isStudioExecution } from './studioExecution.ts'
import { isStudioProviderEvidence } from './studioProviderEvidence.ts'
import { isImportedStudioArtifactId, readImportedStudioModel, validateImportedStudioArtifact, type ImportedStudioArtifact } from './studioImportedModel.ts'

const uuid = /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/
const cursorPattern = /^[A-Za-z0-9_-]+\.[a-f0-9]{64}$/
const object = (value: unknown): value is Record<string, unknown> => !!value && typeof value === 'object' && !Array.isArray(value)
const date = (value: unknown): value is string => typeof value === 'string' && value.length <= 40 && Number.isFinite(Date.parse(value))
type Fetcher = typeof fetch
const browserFetch: Fetcher = (input, init) => fetch(input, init)

export const isStudioLibraryId = (value: string) => uuid.test(value)
export class StudioLibraryAccountError extends Error {}
/** A selected model may keep its still-valid receipt only for these transient
 * metadata failures. Ownership, malformed responses and caller aborts still fail. */
export class StudioLibraryMetadataUnavailableError extends Error {}
export const isStudioLibraryTemporaryError = (error: unknown): boolean => error instanceof StudioLibraryMetadataUnavailableError

class LibraryError extends Error {
  status: number
  code?: string
  constructor(message: string, status: number, code?: string) { super(message); this.status = status; this.code = code }
}

function parseModel(value: unknown): StudioLibraryModel {
  if (!object(value) || typeof value.id !== 'string' || !isStudioLibraryId(value.id) ||
    typeof value.prompt !== 'string' || value.prompt.length > 4000 || !date(value.createdAt) || !date(value.completedAt) ||
    value.review !== 'UNREVIEWED' || typeof value.downloadAllowed !== 'boolean' || !object(value.receipt) ||
    value.receipt.id !== value.id || !date(value.receipt.createdAt) || typeof value.receipt.ticket !== 'string' ||
    !new RegExp(`^library\\.${value.id}\\.[0-9]{13}\\.[a-f0-9]{64}\\.[a-f0-9]{64}$`).test(value.receipt.ticket)) {
    throw new Error('The account model record could not be verified. Refresh the gallery to try again.')
  }
  if (value.studioExecution !== undefined && !isStudioExecution(value.studioExecution)) throw new Error('Invalid model provenance. Refresh the library.')
  if (value.providerEvidence !== undefined && !isStudioProviderEvidence(value.providerEvidence, value.studioExecution))
    throw new Error('Oracle provider evidence does not match this model. Refresh the library.')
  const imported = readImportedStudioModel(value.imported)
  if (value.imported !== undefined && (!imported || value.studioExecution !== undefined || value.providerEvidence !== undefined || value.generationTiming !== undefined))
    throw new Error('Imported model provenance could not be verified. Refresh the library.')
  const generationTiming = readStudioGenerationTiming(value.generationTiming)
  return { id: value.id, prompt: value.prompt, createdAt: value.createdAt, completedAt: value.completedAt,
    ...(isStudioExecution(value.studioExecution) ? { studioExecution: value.studioExecution } : {}),
    ...(isStudioProviderEvidence(value.providerEvidence, value.studioExecution) ? { providerEvidence: value.providerEvidence } : {}),
    ...(generationTiming ? { generationTiming } : {}),
    ...(imported ? { imported } : {}),
    review: 'UNREVIEWED', downloadAllowed: value.downloadAllowed,
    receipt: { id: value.id, ticket: value.receipt.ticket, createdAt: value.receipt.createdAt } }
}

async function bytes(response: Response, maximum: number, signal: AbortSignal): Promise<Uint8Array<ArrayBuffer>[]> {
  signal.throwIfAborted()
  const declared = Number(response.headers.get('content-length') || 0)
  if (declared > maximum) { await response.body?.cancel(); throw new Error('This model response exceeds the download size limit.') }
  const reader = response.body?.getReader()
  if (!reader) throw new Error('The model service returned an empty response.')
  const chunks: Uint8Array<ArrayBuffer>[] = []
  let length = 0
  try {
    for (;;) {
      signal.throwIfAborted()
      const result = await reader.read()
      signal.throwIfAborted()
      if (result.done) break
      length += result.value.byteLength
      if (length > maximum) throw new Error('This model response exceeds the download size limit.')
      chunks.push(new Uint8Array(result.value))
    }
    if (!length || (declared && length !== declared)) throw new Error('The model download was interrupted. Try opening the same model again.')
    return chunks
  } catch (error) { await reader.cancel().catch(() => {}); throw error }
}

async function json(response: Response, signal: AbortSignal): Promise<unknown> {
  if (!response.headers.get('content-type')?.includes('application/json')) throw new Error('The account model service did not return a valid response.')
  const body: unknown = JSON.parse(await new Blob(await bytes(response, 1024 * 1024, signal)).text())
  signal.throwIfAborted()
  if (!response.ok) {
    const message = object(body) && typeof body.error === 'string' ? body.error.slice(0, 600) : `The account model is unavailable (${response.status}).`
    const code = object(body) && typeof body.code === 'string' ? body.code : undefined
    if (response.status === 401 && code !== 'STUDIO_LIBRARY_RECEIPT_EXPIRED') throw new StudioLibraryAccountError(message)
    throw new LibraryError(message, response.status, code)
  }
  return body
}

function options(signal: AbortSignal): RequestInit {
  return { method: 'GET', credentials: 'same-origin', cache: 'no-store', redirect: 'error', signal }
}

/** Metadata reads only. The cursor is opaque, signed and bounded by the server. */
export async function listStudioLibrary(accountId: string, cursor: string | null, signal: AbortSignal, fetcher: Fetcher = browserFetch): Promise<StudioLibraryPage> {
  if (cursor !== null && (cursor.length > 12000 || !cursorPattern.test(cursor))) throw new Error('The account gallery page link is invalid. Refresh the gallery.')
  const requestSignal = AbortSignal.any([signal, AbortSignal.timeout(40_000)])
  const response = await fetcher(`/api/studio/library${cursor ? `?cursor=${encodeURIComponent(cursor)}` : ''}`, options(requestSignal))
  const value = await json(response, requestSignal)
  if (!accountId || !object(value) || value.accountId !== accountId) throw new StudioLibraryAccountError('Your signed-in account changed. Refresh your account before opening its models.')
  if (!object(value) || !Array.isArray(value.models) || value.models.length > 64 || typeof value.hasMore !== 'boolean' ||
    !(value.nextCursor === null || (typeof value.nextCursor === 'string' && value.nextCursor.length <= 12000 && cursorPattern.test(value.nextCursor))) ||
    value.hasMore !== (value.nextCursor !== null) || (cursor !== null && value.nextCursor === cursor) ||
    (value.recentModels !== undefined && (cursor !== null || !Array.isArray(value.recentModels) || value.recentModels.length > 6))) {
    throw new Error('The account gallery page could not be verified. Refresh the gallery to try again.')
  }
  return { accountId, models: value.models.map(parseModel),
    ...(Array.isArray(value.recentModels) ? { recentModels: value.recentModels.map(parseModel) } : {}),
    nextCursor: value.nextCursor, hasMore: value.hasMore }
}

/** The URL identifies a model; only the authenticated server establishes ownership. */
export async function getStudioLibraryModel(accountId: string, id: string, signal: AbortSignal, fetcher: Fetcher = browserFetch): Promise<StudioLibraryModel> {
  if (!isStudioLibraryId(id)) throw new Error('This account model link is invalid.')
  const requestSignal = AbortSignal.any([signal, AbortSignal.timeout(40_000)])
  let value: unknown
  let response: Response | undefined
  try {
    response = await fetcher(`/api/studio/library/${id}`, options(requestSignal))
    signal.throwIfAborted()
    if (response.status === 401) {
      await response.body?.cancel().catch(() => {})
      throw new StudioLibraryAccountError('Sign in again to read your saved model.')
    }
    if (response.status === 429 || response.status >= 500 && response.status <= 599) {
      await response.body?.cancel().catch(() => {})
      throw new StudioLibraryMetadataUnavailableError('Saved model metadata is temporarily unavailable.')
    }
    value = await json(response, requestSignal)
  } catch (error) {
    signal.throwIfAborted()
    if ((!response || response.ok) && (requestSignal.aborted || error instanceof TypeError || error instanceof DOMException && error.name === 'TimeoutError'))
      throw new StudioLibraryMetadataUnavailableError('Saved model metadata is temporarily unavailable.')
    throw error
  }
  if (!accountId || !object(value) || value.accountId !== accountId) throw new StudioLibraryAccountError('Your signed-in account changed. Refresh your account before opening its models.')
  const model = parseModel(value.model)
  if (model.id !== id) throw new Error('The response belongs to a different model. No file was opened.')
  return model
}

export type SavedFileProgress = (loadedBytes: number, totalBytes: number) => void

/** Fetch only the explicitly selected GLB. Local records never prove ownership. */
export async function readStudioLibraryModel(accountId: string, model: StudioLibraryModel, signal: AbortSignal, fetcher: Fetcher = browserFetch, maximum = STUDIO_MODEL_LIMIT, onProgress?: SavedFileProgress): Promise<Blob> {
  if (model.imported) {
    if (!accountId) throw new Error('Sign in to open an account model.')
    signal.throwIfAborted()
    const verified = parseModel(model), imported = verified.imported!
    // List metadata must select its recorded file, not a larger server derivative.
    const id = imported.preview === 'downsampled-2k' ? 'preview-2k'
      : imported.preview === 'untextured-geometry' ? 'geometry' : 'original'
    const file = imported.artifacts.find(value => value.id === id)
    if (!file || file.bytes > Math.min(maximum, STUDIO_MODEL_LIMIT)) throw new Error('This model exceeds the preview file limit.')
    return readStudioLibraryArtifact(accountId, verified, id, signal, fetcher, onProgress)
  }
  return readLibraryArtifact(accountId, model, 'model', signal, fetcher, Math.min(maximum, STUDIO_MODEL_LIMIT))
}

/** Read an original stored export with the same account-bound, renewable ticket.
 * Missing formats remain unavailable; this never generates or converts a file. */
export async function readStudioLibraryExport(accountId: string, model: StudioLibraryModel, format: Exclude<StudioArtifactFormat, 'model'>, signal: AbortSignal, fetcher: Fetcher = browserFetch): Promise<Blob> {
  if (!['fbx', 'blend', 'pbr'].includes(format)) throw new Error('Unsupported saved model export format.')
  return readLibraryArtifact(accountId, model, format, signal, fetcher, 512 * 1024 * 1024)
}

/** Read an allowlisted immutable imported file. Receipt renewal retains the
 * original artifact identity; a metadata change cannot substitute another file. */
export async function readStudioLibraryArtifact(accountId: string, model: StudioLibraryModel, artifactId: string, signal: AbortSignal, fetcher: Fetcher = browserFetch, onProgress?: SavedFileProgress): Promise<Blob> {
  if (!accountId) throw new Error('Sign in to open an account model.')
  if (!isImportedStudioArtifactId(artifactId)) throw new Error('Unsupported saved model artifact.')
  let verified = parseModel(model)
  const artifact = verified.imported?.artifacts.find(item => item.id === artifactId)
  if (!artifact) throw new Error('This artifact is not recorded for the selected model.')
  if (artifact.bytes > LIBRARY_CHUNK_BYTES) return readChunkedLibraryArtifact(accountId, verified, artifact, signal, fetcher, onProgress)
  for (let attempt = 0; attempt < 2; attempt++) {
    signal.throwIfAborted()
    const current = verified.imported?.artifacts.find(item => item.id === artifactId)
    if (!current || JSON.stringify(current) !== JSON.stringify(artifact)) throw new Error('The saved artifact identity changed. Refresh the library.')
    const requestSignal = AbortSignal.any([signal, AbortSignal.timeout(180_000)])
    const response = await fetcher(`/api/studio/jobs/${verified.id}/artifacts/${artifactId}`, {
      ...options(requestSignal), headers: { 'X-WORLDIFACT-Job': verified.receipt.ticket },
    })
    if (!response.ok) {
      try { await json(response, requestSignal) }
      catch (error) {
        if (attempt === 0 && error instanceof LibraryError && error.status === 401 && error.code === 'STUDIO_LIBRARY_RECEIPT_EXPIRED') {
          verified = await getStudioLibraryModel(accountId, verified.id, signal, fetcher)
          continue
        }
        throw error
      }
      throw new Error('This saved artifact is unavailable.')
    }
    const blob = new Blob(await bytes(response, artifact.bytes, requestSignal), { type: artifact.mime })
    await validateImportedStudioArtifact(blob, artifact)
    signal.throwIfAborted()
    onProgress?.(artifact.bytes, artifact.bytes)
    return blob
  }
  throw new Error('The account model receipt expired. Refresh the gallery and try again.')
}

const LIBRARY_CHUNK_BYTES = 4 * 1024 * 1024
// Fallback is read-only and retains the same immutable object/ETag + final SHA-256.
const LIBRARY_FALLBACK_CHUNK_BYTES = 1 * 1024 * 1024
const SAVED_FILE_DIAGNOSTIC_CODES = new Set([
  'SAVED_FILE_UNVERIFIED', 'SAVED_FILE_OBJECT_MISSING',
  'SAVED_FILE_METADATA_KEY_MISMATCH', 'SAVED_FILE_METADATA_SIZE_MISMATCH',
  'SAVED_FILE_METADATA_HASH_MISMATCH', 'SAVED_FILE_METADATA_MIME_MISMATCH',
  'SAVED_FILE_RANGE_READ_FAILED', 'SAVED_FILE_RANGE_INCOMPLETE', 'SAVED_FILE_RANGE_OVERFLOW',
  'SAVED_FILE_AUTH_UNAVAILABLE', 'SAVED_FILE_LIBRARY_UNAVAILABLE', 'SAVED_FILE_LIMITER_UNAVAILABLE',
  'SAVED_FILE_REQUEST_UNAVAILABLE',
])
type SavedFileDiagnostic = {
  attempt: number; status: number
  diagnosticKind: 'known-code' | 'non-json' | 'unreadable-json' | 'missing-or-unknown-code'
  code: string | null
  cloudflare: 'CLOUDFLARE_WORKER_EXCEPTION' | 'CLOUDFLARE_WORKER_RESOURCE_LIMIT' | null
}

/** Only a bounded, known category can reach the download error. Upstream HTML,
 * exception text, storage keys and credentials must never be shown here. */
async function savedFileDiagnostic(response: Response, attempt: number, readSignal: AbortSignal, signal: AbortSignal): Promise<SavedFileDiagnostic> {
  signal.throwIfAborted()
  const edge = response.headers.get('cf-error-type')
  const base = { attempt: attempt + 1, status: response.status,
    cloudflare: edge === '1101' ? 'CLOUDFLARE_WORKER_EXCEPTION' as const : edge === '1102' ? 'CLOUDFLARE_WORKER_RESOURCE_LIMIT' as const : null }
  if (response.headers.get('content-type')?.split(';', 1)[0].trim().toLowerCase() !== 'application/json') {
    await response.body?.cancel().catch(() => {})
    signal.throwIfAborted()
    return { ...base, diagnosticKind: 'non-json', code: null }
  }
  try {
    const value: unknown = JSON.parse(await new Blob(await bytes(response, 2048, readSignal)).text())
    signal.throwIfAborted()
    const code = object(value) && typeof value.code === 'string' && SAVED_FILE_DIAGNOSTIC_CODES.has(value.code) ? value.code : null
    return { ...base, diagnosticKind: code ? 'known-code' : 'missing-or-unknown-code', code }
  } catch {
    signal.throwIfAborted()
    return { ...base, diagnosticKind: 'unreadable-json', code: null }
  }
}

function savedFileHistory(diagnostics: SavedFileDiagnostic[]): string {
  return diagnostics.length ? ` Attempts: ${diagnostics.map(item => `${item.attempt}: HTTP ${item.status}; ${item.diagnosticKind}${item.code ? `; ${item.code}` : ''}${item.cloudflare ? `; ${item.cloudflare}` : ''}`).join(' | ')}.` : ''
}

/** Back off only an existing immutable GET; caller cancellation also cancels
 * the wait. Retry-After cannot shorten the base delay or exceed thirty seconds. */
async function waitForSavedFileRetry(attempt: number, signal: AbortSignal, response?: Response): Promise<void> {
  signal.throwIfAborted()
  let delay = attempt === 0 ? 1000 : 3000
  const value = response?.headers.get('retry-after')
  if (value && value.length <= 128) {
    const date = Date.parse(value)
    const requested = /^\d{1,10}$/.test(value) ? Number(value) * 1000
      : Number.isFinite(date) && new Date(date).toUTCString() === value ? date - Date.now() : NaN
    if (Number.isFinite(requested) && requested > 0) delay = Math.max(delay, Math.min(30_000, requested))
  }
  await new Promise<void>((resolve, reject) => {
    const abort = () => { clearTimeout(timer); signal.removeEventListener('abort', abort); reject(signal.reason) }
    const timer = setTimeout(() => { signal.removeEventListener('abort', abort); resolve() }, delay)
    signal.addEventListener('abort', abort, { once: true })
  })
  signal.throwIfAborted()
}

/** Only retries a bounded GET of the same immutable byte range. Completed
 * ranges survive an expired receipt or interrupted subsequent response. */
async function readChunkedLibraryArtifact(accountId: string, model: StudioLibraryModel, artifact: ImportedStudioArtifact, signal: AbortSignal, fetcher: Fetcher, onProgress?: SavedFileProgress): Promise<Blob> {
  let verified = model, renewed = false
  const chunks: Blob[] = []
  let chunkSize = LIBRARY_CHUNK_BYTES, switchedToSmallRanges = false
  for (let offset = 0; offset < artifact.bytes;) {
    const size = Math.min(chunkSize, artifact.bytes - offset), end = offset + size - 1
    let completed = false, retryAsSmallRange = false
    const diagnostics: SavedFileDiagnostic[] = []
    for (let attempt = 0; attempt < 3; attempt++) {
      signal.throwIfAborted()
      const requestSignal = AbortSignal.any([signal, AbortSignal.timeout(180_000)])
      let response: Response
      try {
        response = await fetcher(`/api/studio/jobs/${verified.id}/artifacts/${artifact.id}`, {
          ...options(requestSignal), headers: { 'X-WORLDIFACT-Job': verified.receipt.ticket,
            'Range': `bytes=${offset}-${end}`, 'If-Match': `"${artifact.sha256}"` },
        })
      } catch {
        signal.throwIfAborted()
        if (attempt < 2) { await waitForSavedFileRetry(attempt, signal); continue }
        throw new Error(`The saved file connection failed (bytes ${offset}-${end}/${artifact.bytes}).${savedFileHistory(diagnostics)} Retry this file, not generation.`)
      }
      if (response.status === 401) {
        try { await json(response, requestSignal) } catch (error) {
          if (!renewed && error instanceof LibraryError && error.code === 'STUDIO_LIBRARY_RECEIPT_EXPIRED') {
            verified = await getStudioLibraryModel(accountId, verified.id, signal, fetcher)
            const current = verified.imported?.artifacts.find(item => item.id === artifact.id)
            if (!current || JSON.stringify(current) !== JSON.stringify(artifact)) throw new Error('The saved artifact identity changed. Refresh the library.')
            renewed = true; continue
          }
          throw error
        }
      }
      if (response.status >= 500 && response.status <= 599) {
        const diagnostic = await savedFileDiagnostic(response, attempt, requestSignal, signal)
        diagnostics.push(diagnostic)
        if (attempt < 2) { await waitForSavedFileRetry(attempt, signal, response); continue }
        // Cloudflare returned three non-JSON 503 pages for the SAME range.
        // Try the identical immutable artifact in smaller bounded reads exactly
        // once; a provider job is never submitted or retried by this path.
        if (!switchedToSmallRanges && size > LIBRARY_FALLBACK_CHUNK_BYTES &&
          diagnostics.length === 3 && diagnostics.every(item => item.status === 503 && item.diagnosticKind === 'non-json')) {
          switchedToSmallRanges = true
          chunkSize = LIBRARY_FALLBACK_CHUNK_BYTES
          retryAsSmallRange = true
          break
        }
        throw new Error(`The saved file service is temporarily unavailable (HTTP ${response.status}${diagnostic.code ? `; ${diagnostic.code}` : ''}; bytes ${offset}-${end}/${artifact.bytes}).${savedFileHistory(diagnostics)} Retry this file, not generation.`)
      }
      if (response.status !== 206 || response.headers.get('Content-Range') !== `bytes ${offset}-${end}/${artifact.bytes}` ||
        response.headers.get('ETag') !== `"${artifact.sha256}"`) {
        await response.body?.cancel().catch(() => {})
        throw new Error(response.status === 429 ? 'Please wait a minute before retrying this saved file.' : `The saved file range could not be verified (HTTP ${response.status}). Retry this file, not generation.`)
      }
      try {
        const chunk = new Blob(await bytes(response, size, requestSignal))
        if (chunk.size !== size) throw new Error('The saved file range was interrupted.')
        signal.throwIfAborted(); chunks.push(chunk); completed = true; break
      } catch {
        signal.throwIfAborted()
        if (attempt === 2) throw new Error(`The saved file range was interrupted (bytes ${offset}-${end}/${artifact.bytes}).${savedFileHistory(diagnostics)} Retry this file, not generation.`)
        await waitForSavedFileRetry(attempt, signal, response)
      }
    }
    if (retryAsSmallRange) continue
    if (!completed) throw new Error('The saved file range could not be completed. Retry this file, not generation.')
    offset += size
    // The final percentage is reported only after whole-file SHA-256 passes.
    if (offset < artifact.bytes) { signal.throwIfAborted(); onProgress?.(offset, artifact.bytes) }
  }
  const blob = new Blob(chunks, { type: artifact.mime })
  await validateImportedStudioArtifact(blob, artifact)
  signal.throwIfAborted()
  onProgress?.(artifact.bytes, artifact.bytes)
  return blob
}

async function readLibraryArtifact(accountId: string, model: StudioLibraryModel, format: StudioArtifactFormat, signal: AbortSignal, fetcher: Fetcher, maximum: number): Promise<Blob> {
  if (!accountId) throw new Error('Sign in to open an account model.')
  let verified = parseModel(model)
  for (let attempt = 0; attempt < 2; attempt++) {
    signal.throwIfAborted()
    const requestSignal = AbortSignal.any([signal, AbortSignal.timeout(180_000)])
    const response = await fetcher(`/api/studio/jobs/${verified.id}/${format === 'model' ? 'model' : `exports/${format}`}`, {
      ...options(requestSignal), headers: { 'X-WORLDIFACT-Job': verified.receipt.ticket },
    })
    if (!response.ok) {
      try { await json(response, requestSignal) }
      catch (error) {
        if (attempt === 0 && error instanceof LibraryError && error.status === 401 && error.code === 'STUDIO_LIBRARY_RECEIPT_EXPIRED') {
          verified = await getStudioLibraryModel(accountId, verified.id, signal, fetcher)
          continue
        }
        throw error
      }
      throw new Error('This account model is unavailable.')
    }
    const blob = new Blob(await bytes(response, maximum, requestSignal), { type: format === 'model' ? 'model/gltf-binary' : format === 'pbr' ? 'application/zip' : 'application/octet-stream' })
    await validateStudioArtifactHeader(format, blob)
    signal.throwIfAborted()
    return blob
  }
  throw new Error('The account model receipt expired. Refresh the gallery and try again.')
}
