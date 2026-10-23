import type { EntitlementStorage } from './entitlements.ts'
import { inspectGLB } from '../src/lib/glb.ts'
import { hasStudioArtifactHeader } from '../src/lib/studioArtifact.ts'
import { readImportedStudioModel, type ImportedStudioArtifact, type ImportedStudioModel } from '../src/lib/studioImportedModel.ts'

/** Completed operator artifacts have their own namespace. They are never
 * customer jobs, point settlements, provider receipts, or generation authority. */
export const IMPORTED_MODEL_PREFIX = 'imported-model:v1:'
export const IMPORTED_MODEL_INDEX = 'imported-model-index:v1'
export const IMPORTED_MODEL_PATH = '/imported-model-library'
export const NATIVE_MODEL_PATH = '/native-text-model-library'
export const IMPORTED_OWNER_SHA = '55055d5f79ce5573d5fb08fb0b0ca7295fe32385ba172872dc2843b51d5d7249'
const REVISION = 'worldifact-general-3d-pbr-v1'
const UUID = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/
const HASH = /^[a-f0-9]{64}$/
const MAX_BYTES = 256 * 1024 * 1024
const MAX_PREVIEW_BYTES = 50_000_000
const MAX_HEADER_BYTES = 262_144
const record = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v)
const integer = (v: unknown, maximum = Number.MAX_SAFE_INTEGER): v is number => Number.isSafeInteger(v) && Number(v) > 0 && Number(v) <= maximum
const hash = async (v: ArrayBuffer | string) => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', typeof v === 'string' ? new TextEncoder().encode(v) : v)), n => n.toString(16).padStart(2, '0')).join('')
export type StoredArtifact = { key: string; bytes: number; sha256: string; mime: string }
export type ImportedModelRecord = { revision: 'general3d-owner-library-v1'; id: string; fingerprint: string; prompt: string; at: number; completedAt: number; resultSha256: string; imported: ImportedStudioModel; preview: StoredArtifact; files: Record<string, StoredArtifact> }
export interface ImportedArtifactObject {
  key: string; size: number; body: ReadableStream<Uint8Array>; customMetadata?: Record<string, string>; httpMetadata?: { contentType?: string }
}
export interface ImportedArtifactBucket { get(key: string, options?: { range: { offset: number; length: number } }): Promise<ImportedArtifactObject | null> }
export interface ImportedLibraryEnv { OWNER_MODEL_ARTIFACTS?: ImportedArtifactBucket }
const json = (value: unknown, status = 200) => Response.json(value, { status, headers: { 'Cache-Control': 'private, no-store' } })
function requireValue(condition: unknown): asserts condition { if (!condition) throw new Error('IMPORTED_ARTIFACT_UNVERIFIED') }
type SavedFileReadCode = 'SAVED_FILE_OBJECT_MISSING' | 'SAVED_FILE_METADATA_KEY_MISMATCH' |
  'SAVED_FILE_METADATA_SIZE_MISMATCH' | 'SAVED_FILE_METADATA_HASH_MISMATCH' | 'SAVED_FILE_METADATA_MIME_MISMATCH' |
  'SAVED_FILE_RANGE_READ_FAILED' | 'SAVED_FILE_RANGE_INCOMPLETE' | 'SAVED_FILE_RANGE_OVERFLOW'
class SavedFileReadError extends Error {
  readonly code: SavedFileReadCode
  constructor(code: SavedFileReadCode) { super('Saved file read could not be verified.'); this.code = code }
}
function requireSavedFile(condition: unknown, code: SavedFileReadCode): asserts condition {
  if (!condition) throw new SavedFileReadError(code)
}
function artifact(value: unknown, prefix: string): value is StoredArtifact {
  return record(value) && typeof value.key === 'string' && value.key.startsWith(prefix) && !value.key.includes('..') &&
    integer(value.bytes, MAX_BYTES) && typeof value.sha256 === 'string' && HASH.test(value.sha256) && typeof value.mime === 'string'
}
export function importedModelRecord(value: unknown, now: number): value is ImportedModelRecord {
  if (!record(value) || value.revision !== 'general3d-owner-library-v1' || typeof value.id !== 'string' || !UUID.test(value.id) ||
      typeof value.fingerprint !== 'string' || !HASH.test(value.fingerprint) || typeof value.resultSha256 !== 'string' || !HASH.test(value.resultSha256) ||
      typeof value.prompt !== 'string' || value.prompt.length < 3 || value.prompt.length > 4000 || !integer(value.at) || value.at > now ||
      !integer(value.completedAt) || value.completedAt < value.at || value.completedAt > now || !record(value.files)) return false
  const metadata = readImportedStudioModel(value.imported)
  const native = metadata?.revision === 'native-text-owner-library-v1'
  const prefix = native ? `jobs/native-text-pilot-v1/${IMPORTED_OWNER_SHA}/${value.id}/` : `jobs/${IMPORTED_OWNER_SHA}/${value.id}/outputs/`
  const previewSource = metadata?.preview === 'untextured-geometry' ? value.files.geometry : value.files.original
  return !!metadata && artifact(value.preview, prefix) && value.preview.bytes <= MAX_PREVIEW_BYTES && value.preview.mime === 'model/gltf-binary' &&
    record(previewSource) && ['key', 'bytes', 'sha256', 'mime'].every(key => previewSource[key] === (value.preview as StoredArtifact)[key as keyof StoredArtifact]) &&
    Object.keys(value.files).length === metadata.artifacts.length && metadata.artifacts.every(file => {
      const stored = (value.files as Record<string, unknown>)[file.id]
      return artifact(stored, prefix) && (!native || file.id === 'geometry' && stored.key === prefix + 'outputs/game.glb') && stored.bytes === file.bytes && stored.sha256 === file.sha256 && stored.mime === file.mime
    })
}
async function bytes(object: ImportedArtifactObject, limit: number, savedRange = false) {
  requireValue(integer(object.size, limit))
  const result = new Uint8Array(object.size), reader = object.body.getReader()
  let offset = 0
  try {
    for (;;) {
      const next = await reader.read()
      if (next.done) break
      if (savedRange) requireSavedFile(next.value.byteLength <= result.length - offset, 'SAVED_FILE_RANGE_OVERFLOW')
      else requireValue(next.value.byteLength <= result.length - offset)
      result.set(next.value, offset); offset += next.value.byteLength
    }
    if (savedRange) requireSavedFile(offset === result.length, 'SAVED_FILE_RANGE_INCOMPLETE')
    else requireValue(offset === result.length)
    return result.buffer
  } catch (error) { await reader.cancel().catch(() => {}); throw error }
}
async function readJson(bucket: ImportedArtifactBucket, key: string) {
  const object = await bucket.get(key)
  requireValue(object && object.key === key)
  const raw = await bytes(object, 262_144), value: unknown = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(raw))
  requireValue(record(value))
  return { value, sha256: await hash(raw) }
}
async function verifiedBytes(bucket: ImportedArtifactBucket, file: StoredArtifact) {
  const object = await bucket.get(file.key)
  requireValue(object && object.key === file.key && object.size === file.bytes && object.customMetadata?.sha256 === file.sha256 &&
    object.httpMetadata?.contentType === file.mime)
  const raw = await bytes(object, MAX_PREVIEW_BYTES)
  requireValue(await hash(raw) === file.sha256)
  return raw
}
type DigestWritable = WritableStream<Uint8Array> & { digest: Promise<ArrayBuffer> }
/** Cloudflare's native DigestStream computes a bounded-memory digest. No Node
 * compatibility flag, dependency, whole-file buffering, or signed public URL. */
async function verifiedArtifactStream(bucket: ImportedArtifactBucket, file: StoredArtifact,
  validateHeader: (header: ArrayBuffer) => void = () => {}) {
  requireValue(integer(file.bytes, MAX_BYTES))
  const object = await bucket.get(file.key)
  requireValue(object && object.key === file.key && object.size === file.bytes && object.customMetadata?.sha256 === file.sha256 && object.httpMetadata?.contentType === file.mime)
  const DigestStream = (crypto as typeof crypto & { DigestStream?: new (algorithm: string) => DigestWritable }).DigestStream
  requireValue(DigestStream)
  const digest = new DigestStream('SHA-256'), writer = digest.getWriter(), reader = object.body.getReader()
  // Abort and cancellation can reject digest independently of the body read.
  void digest.digest.catch(() => {})
  const header = new Uint8Array(Math.min(MAX_HEADER_BYTES, file.bytes))
  let received = 0, headerSize = 0
  const cancel = async () => { await Promise.allSettled([reader.cancel(), writer.abort()]) }
  const stream = new ReadableStream<Uint8Array>({
    async pull(controller) {
      try {
        const next = await reader.read()
        if (next.done) {
          requireValue(received === file.bytes)
          await writer.close()
          const checksum = Array.from(new Uint8Array(await digest.digest), n => n.toString(16).padStart(2, '0')).join('')
          requireValue(checksum === file.sha256)
          validateHeader(header.buffer)
          controller.close(); return
        }
        requireValue(next.value.byteLength <= file.bytes - received)
        received += next.value.byteLength
        const prefix = next.value.subarray(0, header.length - headerSize)
        header.set(prefix, headerSize); headerSize += prefix.byteLength
        // Await each hash write before reading another chunk. A tee would allow
        // one consumer to queue an entire 256 MiB original in Worker memory.
        await writer.write(next.value)
        controller.enqueue(next.value)
      } catch { await cancel(); controller.error(new Error('Saved artifact verification failed. Retry the download, not generation.')) }
    }, cancel,
  })
  return { stream, header }
}
async function verifyStream(bucket: ImportedArtifactBucket, file: StoredArtifact, validateHeader?: (header: ArrayBuffer) => void) {
  const verified = await verifiedArtifactStream(bucket, file, validateHeader)
  await verified.stream.pipeTo(new WritableStream({ write() { /* Full readback, no buffering. */ } }))
  return verified.header.buffer
}
function imageDimensions(buffer: ArrayBuffer, mime: string): [number, number] {
  const data = new Uint8Array(buffer), view = new DataView(buffer)
  if (mime === 'image/png') {
    requireValue(data.length >= 24 && [137, 80, 78, 71, 13, 10, 26, 10].every((v, i) => data[i] === v) && view.getUint32(12) === 0x49484452)
    return [view.getUint32(16), view.getUint32(20)]
  }
  requireValue(mime === 'image/jpeg' && data[0] === 255 && data[1] === 216)
  let at = 2
  while (at + 4 <= data.length) {
    requireValue(data[at++] === 255)
    while (data[at] === 255) at++
    const marker = data[at++]
    if (marker === 1 || marker >= 208 && marker <= 217) continue
    requireValue(at + 2 <= data.length)
    const length = view.getUint16(at)
    requireValue(length >= 2 && at + length <= data.length)
    if ([192, 193, 194, 195, 197, 198, 199, 201, 202, 203, 205, 206, 207].includes(marker)) {
      requireValue(length >= 7); return [view.getUint16(at + 5), view.getUint16(at + 3)]
    }
    at += length
  }
  throw new Error('IMPORTED_IMAGE_UNVERIFIED')
}
function inspectModel(raw: ArrayBuffer) {
  const model = inspectGLB(raw)
  requireValue(model.meshCount > 0 && model.triangles > 0 && model.renderedTriangles > 0)
  return model
}

/** Internal-only registration reads all selected bytes and their immutable
 * checkpoints before the single create-only write. Missing/interrupted uploads
 * leave no library row. The caller binds the actual Durable Object identity. */
export async function importOwnerModel(request: Request, storage: EntitlementStorage, env: ImportedLibraryEnv,
  account: string | null, bound: boolean, now: number, expectedOwnerSha = IMPORTED_OWNER_SHA): Promise<Response> {
  if (!bound || !account || !UUID.test(account) || await hash(account) !== expectedOwnerSha ||
      request.headers.get('X-WORLDIFACT-Import-Approval') !== 'IMPORT-VERIFIED-OWNER-MODEL') return json({ imported: false }, 403)
  if (request.method !== 'POST' || new URL(request.url).search) return json({ imported: false }, 405)
  try {
    requireValue(env.OWNER_MODEL_ARTIFACTS)
    const input: unknown = JSON.parse(new TextDecoder().decode(await bytes({ key: '', size: Number(request.headers.get('Content-Length')), body: request.body! }, 8192)))
    requireValue(record(input) && Object.keys(input).length === 3 && typeof input.jobId === 'string' && UUID.test(input.jobId) &&
      typeof input.prompt === 'string' && input.prompt.trim().length >= 3 && input.prompt.length <= 4000 &&
      typeof input.resultSha256 === 'string' && HASH.test(input.resultSha256))
    const id = input.jobId, prompt = input.prompt.trim(), key = IMPORTED_MODEL_PREFIX + id
    const previous = await storage.get<unknown>(key)
    if (previous !== undefined) {
      requireValue(importedModelRecord(previous, now) && previous.prompt === prompt && previous.resultSha256 === input.resultSha256)
      return json({ imported: true, repeated: true, id })
    }
    const bucket = env.OWNER_MODEL_ARTIFACTS, prefix = `jobs/${IMPORTED_OWNER_SHA}/${id}/`
    const result = await readJson(bucket, prefix + 'result.json'), value = result.value
    // The protected operator must name the exact reviewed immutable result.
    // Check before reading its artifacts or registering any owner-library row.
    requireValue(result.sha256 === input.resultSha256)
    requireValue(value.revision === REVISION && value.jobId === id && value.state === 'REVIEW_REQUIRED' &&
      typeof value.fingerprint === 'string' && HASH.test(value.fingerprint) && value.geometryEngine === 'microsoft/TRELLIS.2-4B' &&
      value.checkpointProtocol === 'immutable-artifact-receipts-v1' && value.engineConditioning === 'SINGLE_REFERENCE_IMAGE_NOT_MULTIVIEW' &&
      value.visualAccepted === false && value.printReady === false && value.supplierAccepted === false &&
      record(value.planner) && value.planner.model === 'no-astra-image-conditioned' && value.planner.responseId === 'not-requested' &&
      Array.isArray(value.artifacts) && value.artifacts.length <= 100)
    const files = new Map<string, StoredArtifact>()
    for (const file of value.artifacts) {
      // Large preserved native checkpoints are not preview files. Their bytes
      // remain untouched; only explicitly selected bounded exports are read.
      requireValue(record(file) && typeof file.key === 'string' && file.key.startsWith(prefix) && !files.has(file.key))
      files.set(file.key, file as StoredArtifact)
    }
    const selected = (relative: string, mime: string) => {
      const file = files.get(prefix + relative)
      requireValue(artifact(file, prefix + 'outputs/') && file.mime === mime)
      return file
    }
    const verifyCheckpoint = async (file: StoredArtifact) => {
      const checkpoint = (await readJson(bucket, prefix + 'checkpoints/' + file.key.slice(prefix.length) + '.json')).value
      requireValue(checkpoint.revision === REVISION && checkpoint.jobId === id && checkpoint.fingerprint === value.fingerprint &&
        checkpoint.state === 'ARTIFACT_DURABLE' && record(checkpoint.artifact) &&
        ['key', 'bytes', 'sha256', 'mime'].every(k => checkpoint.artifact && (checkpoint.artifact as Record<string, unknown>)[k] === file[k as keyof StoredArtifact]))
    }
    const verify = async (file: StoredArtifact) => { await verifyCheckpoint(file); return verifiedBytes(bucket, file) }
    const manifestFile = selected('outputs/separate/manifest.json', 'application/json')
    requireValue(manifestFile.bytes <= 262_144)
    const manifest: unknown = JSON.parse(new TextDecoder().decode(await verify(manifestFile)))
    requireValue(record(manifest) && manifest.revision === 'general3d-detached-v1' && manifest.state === 'DERIVED_FROM_EXISTING_MODEL_REVIEW_REQUIRED' &&
      manifest.newNeuralInference === false && record(manifest.input) && record(manifest.geometry) && manifest.geometry.file === 'model.geometry.glb' &&
      Array.isArray(manifest.images) && manifest.images.length > 0 && manifest.images.length <= 16)
    const original = selected('outputs/game.glb', 'model/gltf-binary')
    requireValue(manifest.input.sha256 === original.sha256 && manifest.input.bytes === original.bytes)
    if (original.bytes <= MAX_PREVIEW_BYTES) inspectModel(await verify(original))
    else {
      await verifyCheckpoint(original)
      await verifyStream(bucket, original, header => requireValue(hasStudioArtifactHeader('model', new Uint8Array(header).subarray(0, 12), original.bytes)))
    }
    const geometry = selected('outputs/separate/model.geometry.glb', 'model/gltf-binary')
    requireValue(geometry.bytes <= MAX_PREVIEW_BYTES)
    const inspected = inspectModel(await verify(geometry))
    requireValue(manifest.geometry.sha256 === geometry.sha256 && manifest.geometry.bytes === geometry.bytes && manifest.geometry.triangles === inspected.triangles)
    const preview = original.bytes <= MAX_PREVIEW_BYTES ? original : geometry
    const metadata: ImportedStudioArtifact[] = [], stored: Record<string, StoredArtifact> = {}
    const add = (id: string, name: string, file: StoredArtifact, dimensions?: [number, number]) => {
      requireValue(!stored[id]); stored[id] = file
      metadata.push({ id, name, mime: file.mime, bytes: file.bytes, sha256: file.sha256, ...(dimensions ? { width: dimensions[0], height: dimensions[1] } : {}) })
    }
    add('geometry', 'model.geometry.glb', geometry); add('manifest', 'manifest.json', manifestFile); add('original', 'model.textured.glb', original)
    for (const image of manifest.images) {
      requireValue(record(image) && typeof image.sha256 === 'string' && HASH.test(image.sha256) && typeof image.path === 'string' &&
        new RegExp(`^textures/${image.sha256}\\.(png|jpg)$`).test(image.path))
      const file = selected('outputs/separate/' + image.path, image.path.endsWith('.png') ? 'image/png' : 'image/jpeg')
      requireValue(file.sha256 === image.sha256 && file.bytes === image.bytes)
      if (stored['texture-' + file.sha256]) {
        const existing = metadata.find(item => item.id === 'texture-' + file.sha256)!
        requireValue(existing.width === image.width && existing.height === image.height)
        continue
      }
      await verifyCheckpoint(file)
      const dimensions = imageDimensions(await verifyStream(bucket, file), file.mime)
      requireValue(dimensions[0] === image.width && dimensions[1] === image.height)
      add('texture-' + file.sha256, image.path.slice('textures/'.length), file, dimensions)
    }
    const imported: ImportedStudioModel = { revision: 'general3d-owner-library-v1', geometryEngine: 'microsoft/TRELLIS.2-4B', planner: 'no-astra-image-conditioned', conditioning: 'single-image',
      preview: preview === geometry ? 'untextured-geometry' : 'textured', artifacts: metadata }
    requireValue(readImportedStudioModel(imported))
    const model: ImportedModelRecord = { revision: 'general3d-owner-library-v1', id, prompt, fingerprint: await hash(JSON.stringify({ id, result: result.sha256, imported, preview })),
      at: now, completedAt: now, resultSha256: result.sha256, imported, preview, files: stored }
    return await storage.transaction(async tx => {
      const existing = await tx.get<ImportedModelRecord>(key)
      if (existing !== undefined) {
        requireValue(importedModelRecord(existing, now) && existing.fingerprint === model.fingerprint && existing.prompt === prompt)
        return json({ imported: true, repeated: true, id })
      }
      // Do not shadow any existing customer ID, including isolated billing eras.
      for (const prefix of ['job:', 'paid-points-job:v2:', 'admin-job:v1:']) requireValue(await tx.get(prefix + id) === undefined)
      await tx.put(key, model)
      await tx.put(IMPORTED_MODEL_INDEX, true)
      return json({ imported: true, repeated: false, id }, 201)
    })
  } catch { return json({ imported: false, code: 'IMPORTED_ARTIFACT_UNVERIFIED' }, 409) }
}

export async function importedLibraryPage(storage: EntitlementStorage, after: string | null, now: number, limit = 64) {
  requireValue(storage.list && (!after || after.startsWith(IMPORTED_MODEL_PREFIX)))
  const entries = await storage.list<unknown>({ prefix: IMPORTED_MODEL_PREFIX, ...(after ? { startAfter: after } : {}), limit })
  const models: ImportedModelRecord[] = []; let cursor: string | null = null
  for (const [key, value] of entries) {
    requireValue(key.startsWith(IMPORTED_MODEL_PREFIX) && (!after || key > after) && (!cursor || key > cursor))
    cursor = key
    if (importedModelRecord(value, now) && key === IMPORTED_MODEL_PREFIX + value.id) models.push(value)
  }
  return { models, hasMore: entries.size === limit, nextCursor: entries.size === limit ? cursor : null }
}

export const IMPORTED_CHUNK_BYTES = 4 * 1024 * 1024
export const IMPORTED_FALLBACK_CHUNK_BYTES = 1 * 1024 * 1024
export function importedRange(header: string | null): { offset: number; length: number } | null {
  const match = /^bytes=(\d{1,9})-(\d{1,9})$/.exec(header ?? '')
  if (!match) return null
  const offset = Number(match[1]), end = Number(match[2]), length = end - offset + 1
  return offset % IMPORTED_FALLBACK_CHUNK_BYTES === 0 && offset < MAX_BYTES && length > 0 && length <= IMPORTED_CHUNK_BYTES && end < MAX_BYTES
    ? { offset, length } : null
}

/** Optional create-only CPU derivative, tied to the original owned result and
 * geometry. It never replaces the imported record or changes its paid terms. */
export async function importedPreviewDerivative(bucket: ImportedArtifactBucket | undefined, model: ImportedModelRecord): Promise<StoredArtifact | null> {
  if (!bucket || model.imported.revision === 'native-text-owner-library-v1') return null
  const prefix = `jobs/${IMPORTED_OWNER_SHA}/${model.id}/outputs/preview-2k/`
  const object = await bucket.get(prefix + 'manifest.json')
  if (!object) return null
  const raw = await bytes(object, 8192)
  requireValue(object.key === prefix + 'manifest.json' && object.customMetadata?.sha256 === await hash(raw))
  const value: unknown = JSON.parse(new TextDecoder().decode(raw))
  requireValue(record(value) && value.revision === 'general3d-preview-2k-v1' && value.jobId === model.id &&
    value.resultSha256 === model.resultSha256 && value.originalSha256 === model.files.original.sha256 &&
    value.geometrySha256 === model.files.geometry.sha256 && value.width === 2048 && value.height === 2048 &&
    value.geometryChanged === false && value.newInference === false && record(value.file) &&
    artifact(value.file, prefix) && value.file.key === prefix + 'model.glb' && value.file.mime === 'model/gltf-binary' && value.file.bytes < MAX_PREVIEW_BYTES)
  return value.file
}
export async function publicImportedModel(bucket: ImportedArtifactBucket | undefined, model: ImportedModelRecord): Promise<ImportedStudioModel> {
  const file = await importedPreviewDerivative(bucket, model)
  return file ? { ...model.imported, preview: 'downsampled-2k', artifacts: [...model.imported.artifacts,
    { id: 'preview-2k', name: 'model.preview-2K.glb', mime: file.mime, bytes: file.bytes, sha256: file.sha256 }] } : model.imported
}

/** Called only after the existing Supabase identity, library HMAC, owned row
 * fingerprint and access policy checks. Never accepts object keys from a URL. */
export async function importedModelDownload(bucket: ImportedArtifactBucket | undefined, model: ImportedModelRecord, artifactId: string, request?: Request): Promise<Response> {
  try {
    requireValue(bucket && importedModelRecord(model, Date.now()))
    const derivative = artifactId === 'model' || artifactId === 'preview-2k' ? await importedPreviewDerivative(bucket, model) : null
    const file = artifactId === 'model' ? derivative ?? model.preview : artifactId === 'preview-2k' ? derivative : model.files[artifactId]
    requireValue(file)
    if (request?.headers.has('Range')) {
      const range = importedRange(request.headers.get('Range'))
      if (!range || range.offset + range.length > file.bytes) return json({ error: 'Invalid saved-file byte range.' }, 416)
      if (request.headers.get('If-Match') !== `"${file.sha256}"`) return json({ error: 'The saved file identity changed.' }, 412)
      let object: ImportedArtifactObject | null
      try { object = await bucket.get(file.key, { range }) }
      catch { throw new SavedFileReadError('SAVED_FILE_RANGE_READ_FAILED') }
      requireSavedFile(object, 'SAVED_FILE_OBJECT_MISSING')
      try {
        requireSavedFile(object.key === file.key, 'SAVED_FILE_METADATA_KEY_MISMATCH')
        // R2 reports the total object size even when its body is a range.
        requireSavedFile(object.size === file.bytes, 'SAVED_FILE_METADATA_SIZE_MISMATCH')
        requireSavedFile(object.customMetadata?.sha256 === file.sha256, 'SAVED_FILE_METADATA_HASH_MISMATCH')
        requireSavedFile(object.httpMetadata?.contentType === file.mime, 'SAVED_FILE_METADATA_MIME_MISMATCH')
      } catch (error) { await object.body?.cancel().catch(() => {}); throw error }
      // Complete the bounded R2 read BEFORE sending successful HTTP headers.
      // A short upstream read becomes a retryable 502, never a truncated 200.
      let chunk: ArrayBuffer
      try { chunk = await bytes({ key: object.key, body: object.body, size: range.length }, IMPORTED_CHUNK_BYTES, true) }
      catch (error) {
        if (error instanceof SavedFileReadError) throw error
        throw new SavedFileReadError('SAVED_FILE_RANGE_READ_FAILED')
      }
      return new Response(chunk, { status: 206, headers: { 'Content-Type': file.mime,
        'Content-Range': `bytes ${range.offset}-${range.offset + range.length - 1}/${file.bytes}`,
        'Content-Length': String(range.length), 'ETag': `"${file.sha256}"`,
        'Cache-Control': 'private, no-store, no-transform', 'X-Content-Type-Options': 'nosniff' } })
    }
    let body: ArrayBuffer | ReadableStream<Uint8Array>
    if (artifactId === 'model' || artifactId === 'preview-2k' || artifactId === 'geometry' || artifactId === 'manifest') {
      body = await verifiedBytes(bucket, file)
      if (artifactId !== 'manifest') inspectModel(body)
    } else {
      const metadata = model.imported.artifacts.find(item => item.id === artifactId)!
      body = (await verifiedArtifactStream(bucket, file, header => {
        if (artifactId === 'original') requireValue(hasStudioArtifactHeader('model', new Uint8Array(header).subarray(0, 12), file.bytes))
        if (artifactId.startsWith('texture-')) {
          const [width, height] = imageDimensions(header, file.mime)
          requireValue(width === metadata.width && height === metadata.height)
        }
      })).stream
    }
    const name = artifactId === 'model' ? 'model.glb' : artifactId === 'preview-2k' ? 'model.preview-2K.glb' : model.imported.artifacts.find(file => file.id === artifactId)!.name
    return new Response(body, { headers: { 'Content-Type': file.mime, 'Content-Length': String(file.bytes),
      'Content-Disposition': `attachment; filename="WORLDIFACT-${model.id}-${name}"`, 'Cache-Control': 'private, no-store, no-transform',
      'X-Content-Type-Options': 'nosniff', 'X-WORLDIFACT-Provenance': 'GENERAL3D-IMPORTED-UNREVIEWED' } })
  } catch (error) { return json({ error: 'This saved artifact could not be verified. Retry the download; generation was not requested.',
    code: error instanceof SavedFileReadError ? error.code : 'SAVED_FILE_UNVERIFIED' }, 502) }
}

/** Native text results have distinct provenance and storage. Import reads a
 * complete, immutable receipt and GLB; it never creates a provider job or spends
 * customer points. Only the existing owner-bound internal route may call it. */
export async function importOwnerNativeModel(request: Request, storage: EntitlementStorage, env: ImportedLibraryEnv,
  account: string | null, bound: boolean, now: number, expectedOwnerSha = IMPORTED_OWNER_SHA): Promise<Response> {
  if (!bound || !account || !UUID.test(account) || await hash(account) !== expectedOwnerSha ||
      request.headers.get('X-WORLDIFACT-Import-Approval') !== 'IMPORT-VERIFIED-OWNER-MODEL') return json({ imported: false }, 403)
  if (request.method !== 'POST' || new URL(request.url).search) return json({ imported: false }, 405)
  try {
    requireValue(env.OWNER_MODEL_ARTIFACTS)
    const input: unknown = JSON.parse(new TextDecoder().decode(await bytes({ key: '', size: Number(request.headers.get('Content-Length')), body: request.body! }, 8192)))
    requireValue(record(input) && Object.keys(input).length === 3 && typeof input.jobId === 'string' && UUID.test(input.jobId) &&
      typeof input.prompt === 'string' && input.prompt.trim().length >= 3 && input.prompt.length <= 1800 &&
      typeof input.resultSha256 === 'string' && HASH.test(input.resultSha256))
    const id = input.jobId, prompt = input.prompt.trim(), key = IMPORTED_MODEL_PREFIX + id
    const previous = await storage.get<unknown>(key)
    if (previous !== undefined) {
      requireValue(importedModelRecord(previous, now) && previous.imported.revision === 'native-text-owner-library-v1' &&
        previous.prompt === prompt && previous.resultSha256 === input.resultSha256)
      return json({ imported: true, repeated: true, id })
    }
    const bucket = env.OWNER_MODEL_ARTIFACTS, prefix = `jobs/native-text-pilot-v1/${IMPORTED_OWNER_SHA}/${id}/`
    const result = await readJson(bucket, prefix + 'result.json'), value = result.value
    requireValue(result.sha256 === input.resultSha256 && value.revision === 'worldifact-native-text-shap-e-pilot-v1' &&
      value.jobId === id && value.scope === IMPORTED_OWNER_SHA && value.model === 'openai/shap-e:text300M' &&
      value.state === 'GAME_EXPERIMENTAL_REVIEW_REQUIRED' && value.realTextConditioning === true && value.referenceImages === 0 &&
      value.has8kTextures === false && value.makeReady === false && value.printReady === false && value.ownerGalleryRegistered === false &&
      value.promptSha256 === await hash(prompt) && typeof value.fingerprint === 'string' && HASH.test(value.fingerprint) &&
      ['earth', 'dragon', 'chess', 'paris', 'desert-solar'].includes(String(value.subject)) && record(value.geometry))
    const file = value.artifact
    requireValue(artifact(file, prefix + 'outputs/') && file.key === prefix + 'outputs/game.glb' &&
      file.mime === 'model/gltf-binary' && file.bytes <= MAX_PREVIEW_BYTES)
    const inspected = inspectModel(await verifiedBytes(bucket, file))
    requireValue(inspected.triangles >= 100 && inspected.triangles <= 2_000_000 &&
      value.geometry.triangleCount === inspected.triangles && value.geometry.meshCount === inspected.meshCount)
    const imported: ImportedStudioModel = { revision: 'native-text-owner-library-v1', geometryEngine: 'openai/shap-e:text300M',
      planner: 'native-text', conditioning: 'text', preview: 'untextured-geometry', artifacts: [
        { id: 'geometry', name: 'model.geometry.glb', mime: file.mime, bytes: file.bytes, sha256: file.sha256 },
      ] }
    requireValue(readImportedStudioModel(imported))
    const model: ImportedModelRecord = { revision: 'general3d-owner-library-v1', id, prompt,
      fingerprint: await hash(JSON.stringify({ id, result: result.sha256, imported, preview: file })),
      at: now, completedAt: now, resultSha256: result.sha256, imported, preview: file, files: { geometry: file } }
    requireValue(importedModelRecord(model, now))
    return await storage.transaction(async tx => {
      const existing = await tx.get<ImportedModelRecord>(key)
      if (existing !== undefined) {
        requireValue(importedModelRecord(existing, now) && existing.fingerprint === model.fingerprint)
        return json({ imported: true, repeated: true, id })
      }
      for (const reserved of ['job:', 'paid-points-job:v2:', 'admin-job:v1:']) requireValue(await tx.get(reserved + id) === undefined)
      await tx.put(key, model)
      await tx.put(IMPORTED_MODEL_INDEX, true)
      return json({ imported: true, repeated: false, id }, 201)
    })
  } catch { return json({ imported: false, code: 'NATIVE_TEXT_ARTIFACT_UNVERIFIED' }, 409) }
}
