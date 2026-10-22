import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { importOwnerModel, importedModelRecord, importedModelDownload, importedRange, publicImportedModel, IMPORTED_MODEL_PREFIX, IMPORTED_MODEL_INDEX, IMPORTED_OWNER_SHA, type ImportedModelRecord, type ImportedArtifactBucket, type ImportedArtifactObject } from '../server/importedModelLibrary.ts'
import { AccountEntitlements, type EntitlementStorage } from '../server/entitlements.ts'
import { studioApi, type StudioEnv } from '../server/studio.ts'
import { handle } from '../server/worker.ts'
import { detailedGLBFixture } from './detailed-studio-fixture.ts'
import type { StudioLibraryPage, StudioLibraryModel } from '../src/lib/studioProtocol.ts'

const owner = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', other = 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb'
const id = '12345678-1234-4234-8234-123456789abc', origin = 'https://worldifact.test', now = Date.now()
const sha = (v: string | Uint8Array) => createHash('sha256').update(v).digest('hex')
const jsonBytes = (v: unknown) => new TextEncoder().encode(JSON.stringify(v))
// Deterministic adapter for Cloudflare's native streaming WebCrypto extension.
// Production uses workerd DigestStream; no file-sized test buffer is allocated.
class FixtureDigestStream extends WritableStream<Uint8Array> {
  digest: Promise<ArrayBuffer>
  constructor(algorithm: string) {
    assert.equal(algorithm, 'SHA-256')
    const checksum = createHash('sha256')
    let resolve!: (value: ArrayBuffer) => void, reject!: (error: Error) => void
    const digest = new Promise<ArrayBuffer>((yes, no) => { resolve = yes; reject = no })
    super({ write(chunk) { checksum.update(chunk) }, close() { resolve(Uint8Array.from(checksum.digest()).buffer) }, abort() { reject(new Error('Cancelled digest')) } })
    this.digest = digest
  }
}
Object.defineProperty(crypto, 'DigestStream', { value: FixtureDigestStream, configurable: true })
function memory(initial = new Map<string, unknown>()) {
  const writes: string[] = [], values = new Map(initial)
  const storage: EntitlementStorage = {
    async get<T>(key: string) { return structuredClone(values.get(key)) as T | undefined },
    async put(key, value) { writes.push(key); values.set(key, structuredClone(value)) },
    async list<T>({ prefix, startAfter, limit }: { prefix: string; startAfter?: string; limit: number }) {
      return new Map([...values].filter(([k]) => k.startsWith(prefix) && (!startAfter || k > startAfter)).sort(([a], [b]) => a.localeCompare(b)).slice(0, limit)) as Map<string, T>
    },
    async transaction(callback) { return callback(storage) },
  }
  return { storage, values, writes }
}
function fixture({ large = false } = {}) {
  const prefix = `jobs/${IMPORTED_OWNER_SHA}/${id}/`, objects = new Map<string, { raw: Uint8Array; total: number; mime: string; hash: string }>(), reads: string[] = []
  const zeros = new Uint8Array(1024 * 1024)
  const fullHash = (raw: Uint8Array, total: number) => {
    const digest = createHash('sha256').update(raw)
    for (let remaining = total - raw.length; remaining > 0; remaining -= zeros.length) digest.update(zeros.subarray(0, Math.min(remaining, zeros.length)))
    return digest.digest('hex')
  }
  const result = { revision: 'worldifact-general-3d-pbr-v1', jobId: id, state: 'REVIEW_REQUIRED', fingerprint: 'f'.repeat(64),
    geometryEngine: 'microsoft/TRELLIS.2-4B', checkpointProtocol: 'immutable-artifact-receipts-v1', engineConditioning: 'SINGLE_REFERENCE_IMAGE_NOT_MULTIVIEW',
    planner: { model: 'no-astra-image-conditioned', responseId: 'not-requested' }, visualAccepted: false, printReady: false, supplierAccepted: false,
    artifacts: [] as { key: string; bytes: number; sha256: string; mime: string }[] }
  const put = (path: string, raw: Uint8Array, mime: string, total = raw.length) => {
    const key = prefix + path, digest = fullHash(raw, total)
    objects.set(key, { raw, total, mime, hash: digest }); return { key, bytes: total, sha256: digest, mime }
  }
  const artifact = (path: string, raw: Uint8Array, mime: string, total = raw.length) => {
    const file = put(path, raw, mime, total); result.artifacts.push(file)
    put('checkpoints/' + path + '.json', jsonBytes({ revision: result.revision, jobId: id, fingerprint: result.fingerprint, state: 'ARTIFACT_DURABLE', artifact: file }), 'application/json')
    return file
  }
  const glb = detailedGLBFixture()
  const original = glb.slice(), originalBytes = large ? 159_786_744 : glb.length
  new DataView(original.buffer).setUint32(8, originalBytes, true)
  const preview = artifact('outputs/game.glb', original, 'model/gltf-binary', originalBytes)
  const geometry = artifact('outputs/separate/model.geometry.glb', glb, 'model/gltf-binary')
  const png = new Uint8Array(33), view = new DataView(png.buffer)
  png.set([137, 80, 78, 71, 13, 10, 26, 10]); view.setUint32(8, 13); view.setUint32(12, 0x49484452); view.setUint32(16, 2048); view.setUint32(20, 4096)
  const textureBytes = large ? 87_552_216 : png.length
  const texturePath = `textures/${fullHash(png, textureBytes)}.png`, texture = artifact('outputs/separate/' + texturePath, png, 'image/png', textureBytes)
  artifact('outputs/separate/manifest.json', jsonBytes({ revision: 'general3d-detached-v1', state: 'DERIVED_FROM_EXISTING_MODEL_REVIEW_REQUIRED', newNeuralInference: false,
    input: { sha256: preview.sha256, bytes: preview.bytes }, geometry: { file: 'model.geometry.glb', sha256: geometry.sha256, bytes: geometry.bytes, triangles: 1 },
    images: [{ sha256: texture.sha256, bytes: texture.bytes, path: texturePath, width: 2048, height: 4096 }] }), 'application/json')
  const resultFile = put('result.json', jsonBytes(result), 'application/json')
  let corrupt = '', interrupted = '', calls = 0
  const bucket: ImportedArtifactBucket = { async get(key, options) {
    calls++; reads.push(key)
    const object = objects.get(key); if (!object) return null
    const bytes = object.raw.slice()
    if (corrupt === key) bytes[bytes.length - 1] ^= 1
    let offset = options?.range.offset ?? 0
    const payloadSize = (options ? offset + options.range.length : object.total) - (interrupted === key ? 1 : 0)
    return { key, size: object.total, customMetadata: { sha256: object.hash }, httpMetadata: { contentType: object.mime }, body: new ReadableStream({ pull(controller) {
      if (offset === payloadSize) { controller.close(); return }
      const chunk = offset < bytes.length ? bytes.subarray(offset, Math.min(bytes.length, payloadSize)) : zeros.subarray(0, Math.min(zeros.length, payloadSize - offset))
      offset += chunk.length; controller.enqueue(chunk)
    } }) }
  } }
  const store = memory(new Map([['balance', 1234], ['customer-reserved-credits:v1', 250]]))
  const request = (prompt = 'Original rounded sandstone character', resultSha256 = resultFile.sha256) => {
    const body = JSON.stringify({ jobId: id, prompt, resultSha256 })
    return new Request(origin + '/imported-model-library', { method: 'POST', headers: { 'Content-Length': String(new TextEncoder().encode(body).length), 'X-WORLDIFACT-Import-Approval': 'IMPORT-VERIFIED-OWNER-MODEL' }, body })
  }
  const run = (bound = true, account = owner, prompt?: string, resultSha256?: string) => importOwnerModel(request(prompt, resultSha256), store.storage, { OWNER_MODEL_ARTIFACTS: bucket }, account, bound, now, sha(owner))
  return { ...store, objects, bucket, prefix, reads, request, run, calls: () => calls, corrupt: (key: string) => { corrupt = key }, interrupt: (key: string) => { interrupted = key } }
}

test('verified immutable exports register once without touching customer jobs or points; acknowledgement loss is same-ID no-op', async () => {
  const f = fixture(), before = new Map(f.values)
  assert.equal((await f.run()).status, 201)
  const saved = f.values.get(IMPORTED_MODEL_PREFIX + id)
  assert.equal(importedModelRecord(saved, now), true)
  assert.deepEqual(f.writes, [IMPORTED_MODEL_PREFIX + id, IMPORTED_MODEL_INDEX])
  for (const [key, value] of before) assert.deepEqual(f.values.get(key), value)
  const reads = f.calls(), writes = f.writes.length
  const replay = await f.run(); assert.equal(replay.status, 200); assert.equal((await replay.json() as { repeated: boolean }).repeated, true)
  assert.equal(f.calls(), reads); assert.equal(f.writes.length, writes)
  assert.equal((await f.run(true, owner, 'Changed paid request is refused')).status, 409)
  assert.equal((await f.run(true, owner, undefined, '0'.repeat(64))).status, 409)
  assert.equal(f.calls(), reads); assert.equal(f.writes.length, writes)
  const model = saved as ImportedModelRecord
  const map = model.imported.artifacts.find(file => file.id.startsWith('texture-'))!
  assert.deepEqual([map.width, map.height], [2048, 4096])
})

test('the exact reviewed result hash is mandatory and checked before artifact reads or owner-library writes', async () => {
  for (const expected of ['0'.repeat(64), '', 'invalid']) {
    const f = fixture()
    assert.equal((await f.run(true, owner, undefined, expected)).status, 409)
    assert.equal(f.values.has(IMPORTED_MODEL_PREFIX + id), false)
    assert.equal(f.writes.length, 0)
    assert.equal(f.calls(), expected.length === 64 ? 1 : 0)
    if (f.calls()) assert.deepEqual(f.reads, [f.prefix + 'result.json'])
  }
  const f = fixture(), body = JSON.stringify({ jobId: id, prompt: 'Missing reviewed result hash' })
  const response = await importOwnerModel(new Request(origin + '/imported-model-library', { method: 'POST',
    headers: { 'Content-Length': String(Buffer.byteLength(body)), 'X-WORLDIFACT-Import-Approval': 'IMPORT-VERIFIED-OWNER-MODEL' }, body }),
  f.storage, { OWNER_MODEL_ARTIFACTS: f.bucket }, owner, true, now, sha(owner))
  assert.equal(response.status, 409); assert.equal(f.calls(), 0); assert.equal(f.writes.length, 0)
})

test('wrong owner, missing namespace proof, interrupted upload, corrupt bytes and missing checkpoint cannot publish a row', async () => {
  for (const kind of ['owner', 'namespace', 'interrupted', 'corrupt', 'checkpoint', 'existing-customer']) {
    const f = fixture(), key = f.prefix + 'outputs/game.glb'
    if (kind === 'interrupted') f.interrupt(key)
    if (kind === 'corrupt') f.corrupt(key)
    if (kind === 'checkpoint') f.objects.delete(f.prefix + 'checkpoints/outputs/game.glb.json')
    if (kind === 'existing-customer') f.values.set('paid-points-job:v2:' + id, { protected: true })
    const response = await f.run(kind !== 'namespace', kind === 'owner' ? other : owner)
    assert.equal(response.status, ['owner', 'namespace'].includes(kind) ? 403 : 409, kind)
    assert.equal(f.values.has(IMPORTED_MODEL_PREFIX + id), false, kind)
    assert.equal(f.writes.length, 0, kind)
    if (['owner', 'namespace'].includes(kind)) assert.equal(f.calls(), 0)
  }
})

test('download rehashes immutable bytes and refuses interrupted or corrupted stored artifacts', async () => {
  const f = fixture(); await f.run()
  const model = f.values.get(IMPORTED_MODEL_PREFIX + id) as ImportedModelRecord
  const response = await importedModelDownload(f.bucket, model, 'geometry')
  assert.equal(response.status, 200)
  assert.equal(response.headers.get('Cache-Control'), 'private, no-store, no-transform')
  assert.equal(sha(new Uint8Array(await response.arrayBuffer())), model.files.geometry.sha256)
  f.corrupt(model.files.geometry.key)
  assert.equal((await importedModelDownload(f.bucket, model, 'geometry')).status, 502)
  f.corrupt(''); f.interrupt(model.files.geometry.key)
  assert.equal((await importedModelDownload(f.bucket, model, 'geometry')).status, 502)
  assert.equal((await importedModelDownload(f.bucket, model, '../result.json')).status, 502)
})

test('large immutable original and texture stream fully while a bounded geometry preview is explicitly untextured', async () => {
  const f = fixture({ large: true })
  assert.equal((await f.run()).status, 201)
  const model = f.values.get(IMPORTED_MODEL_PREFIX + id) as ImportedModelRecord
  assert.equal(model.imported.preview, 'untextured-geometry')
  assert.equal(model.preview.key, model.files.geometry.key)
  assert.equal(model.files.original.bytes, 159_786_744)
  const texture = model.imported.artifacts.find(file => file.id.startsWith('texture-'))!
  assert.equal(texture.bytes, 87_552_216)
  const preview = await importedModelDownload(f.bucket, model, 'model')
  assert.equal(preview.status, 200); assert.ok(Number(preview.headers.get('Content-Length')) < 50_000_000)
  assert.equal(sha(new Uint8Array(await preview.arrayBuffer())), model.files.geometry.sha256)
  for (const artifactId of ['original', texture.id]) {
    const response = await importedModelDownload(f.bucket, model, artifactId)
    assert.equal(response.status, 200)
    assert.equal(response.headers.get('Cache-Control'), 'private, no-store, no-transform')
    const checksum = createHash('sha256'); let received = 0
    await response.body!.pipeTo(new WritableStream({ write(chunk) { assert.ok(chunk.length <= 1024 * 1024); received += chunk.length; checksum.update(chunk) } }))
    assert.equal(received, model.files[artifactId].bytes); assert.equal(checksum.digest('hex'), model.files[artifactId].sha256)
  }
  f.corrupt(model.files.original.key)
  const corrupt = await importedModelDownload(f.bucket, model, 'original')
  await assert.rejects(corrupt.body!.pipeTo(new WritableStream({ write() {} })), /verification failed/)
  f.corrupt(''); f.interrupt(model.files[texture.id].key)
  const interrupted = await importedModelDownload(f.bucket, model, texture.id)
  await assert.rejects(interrupted.body!.pipeTo(new WritableStream({ write() {} })), /verification failed/)
  assert.deepEqual(f.writes, [IMPORTED_MODEL_PREFIX + id, IMPORTED_MODEL_INDEX])
})

test('existing authenticated library paginates imported rows and refuses another account ticket without R2 access', async () => {
  const f = fixture(); await f.run()
  const original = f.values.get(IMPORTED_MODEL_PREFIX + id) as ImportedModelRecord
  for (let index = 1; index <= 66; index++) {
    const next = index.toString(16).padStart(8, '0') + '-1234-4234-8234-123456789abc'
    f.values.set(IMPORTED_MODEL_PREFIX + next, { ...original, id: next,
      preview: { ...original.preview, key: original.preview.key.replace(id, next) },
      files: Object.fromEntries(Object.entries(original.files).map(([key, file]) => [key, { ...file, key: file.key.replace(id, next) }])) })
  }
  const foreign = memory(), objects = new Map([[owner, new AccountEntitlements({ storage: f.storage }, {}, () => Date.now())], [other, new AccountEntitlements({ storage: foreign.storage }, {}, () => Date.now())]])
  const env: StudioEnv = { OWNER_ACCESS_TOKEN: 'private-library-secret-'.repeat(3), ENFORCE_ACCOUNT_ENTITLEMENTS: 'true', OWNER_MODEL_ARTIFACTS: f.bucket,
    ACCOUNT_LIMITER: { async limit() { return { success: true } } }, GENERATION_LIMITER: { async limit() { return { success: true } } },
    ACCOUNT_ENTITLEMENTS: { idFromName: name => name, get(name) { return { fetch: request => objects.get(String(name).replace('account:v1:', ''))!.fetch(request) } } } }
  const fetcher: typeof fetch = async (input, init) => {
    assert.equal(new URL(String(input)).pathname, '/auth/v1/user', 'Imported artifacts must not contact Oracle or any paid provider')
    const account = new Headers(init?.headers).get('Authorization') === 'Bearer owner-token' ? owner : other
    return Response.json({ id: account, email: 'adult@example.test' })
  }
  const call = (path: string, ticket?: string, token = 'owner-token', extra: Record<string, string> = {}) => studioApi(new Request(origin + path, { headers: {
    ...extra, Cookie: `__Host-worldifact-access=${token}`, ...(ticket ? { 'X-WORLDIFACT-Job': ticket } : {}) } }), env, fetcher)
  const beforeListingReads = f.calls()
  const first = await (await call('/api/studio/library')).json() as StudioLibraryPage; assert.equal(first.hasMore, true)
  const seen = new Set<string>(); let cursor = first.nextCursor
  while (cursor) {
    const page = await (await call('/api/studio/library?cursor=' + encodeURIComponent(cursor))).json() as StudioLibraryPage
    for (const model of page.models) { assert.equal(seen.has(model.id), false); seen.add(model.id) }
    cursor = page.nextCursor
  }
  assert.equal(seen.size, 67)
  assert.equal(f.calls(), beforeListingReads, 'Pagination never fans out into per-model R2 reads')
  const detailResponse = await call('/api/studio/library/' + id), detail = await detailResponse.json() as { model: StudioLibraryModel }
  assert.equal(detailResponse.status, 200); assert.equal(detail.model.imported!.geometryEngine, 'microsoft/TRELLIS.2-4B')
  assert.equal(JSON.stringify(detail).includes('jobs/'), false, 'Private R2 keys must not reach the browser')
  const receipt = detail.model.receipt.ticket, reads = f.calls()
  assert.equal((await call('/api/studio/jobs/' + id + '/artifacts/geometry', receipt, 'other-token')).status, 401)
  assert.equal((await call('/api/studio/library/' + id, undefined, 'other-token')).status, 404)
  assert.equal((await call('/api/studio/jobs/' + id + '/artifacts/original', receipt, 'other-token', { Range: 'bytes=0-23', 'If-Match': `"${original.files.original.sha256}"` })).status, 401)
  assert.equal(f.calls(), reads)
  assert.equal((await call('/api/studio/jobs/' + id + '/model', receipt)).status, 200)
  assert.equal((await call('/api/studio/jobs/' + id + '/artifacts/geometry', receipt)).status, 200)
  const refreshed = await (await call('/api/studio/library/' + id)).json() as { model: StudioLibraryModel }
  assert.equal(refreshed.model.id, id); assert.equal(refreshed.model.imported!.artifacts[0].sha256, detail.model.imported!.artifacts[0].sha256)
})

test('bounded authenticated ranges return exact immutable bytes and reject incomplete R2 before response headers', async () => {
  const f = fixture({ large: true }); await f.run()
  const model = f.values.get(IMPORTED_MODEL_PREFIX + id) as ImportedModelRecord
  const file = model.files.original, size = 4 * 1024 * 1024
  const request = (range: string, etag = file.sha256) => new Request(origin, { headers: { Range: range, 'If-Match': `"${etag}"` } })
  const small = 1024 * 1024
  const smaller = await importedModelDownload(f.bucket, model, 'original', request(`bytes=${small}-${2 * small - 1}`))
  assert.equal(smaller.status, 206)
  assert.equal(smaller.headers.get('Content-Range'), `bytes ${small}-${2 * small - 1}/${file.bytes}`)
  assert.equal(smaller.headers.get('ETag'), `"${file.sha256}"`)
  assert.equal((await smaller.arrayBuffer()).byteLength, small)
  const response = await importedModelDownload(f.bucket, model, 'original', request(`bytes=${size}-${2 * size - 1}`))
  assert.equal(response.status, 206)
  assert.equal(response.headers.get('Content-Range'), `bytes ${size}-${2 * size - 1}/${file.bytes}`)
  assert.equal(response.headers.get('ETag'), `"${file.sha256}"`)
  assert.deepEqual(new Uint8Array(await response.arrayBuffer()), new Uint8Array(size))
  f.interrupt(file.key)
  assert.equal((await importedModelDownload(f.bucket, model, 'original', request(`bytes=0-${size - 1}`))).status, 502)
  for (const range of ['bytes=1-10', 'bytes=0-', 'bytes=-10', `bytes=0-${size}`, 'bytes=0-4,8-9', 'bytes=999999999-999999999']) {
    assert.equal(importedRange(range), null)
    assert.equal((await importedModelDownload(f.bucket, model, 'original', request(range))).status, 416)
  }
  assert.equal((await importedModelDownload(f.bucket, model, 'original', request('bytes=0-9', '0'.repeat(64)))).status, 412)
})

test('saved-file range failures expose fixed categories without object keys, metadata values or upstream exceptions', async t => {
  const f = fixture(); await f.run()
  const model = f.values.get(IMPORTED_MODEL_PREFIX + id) as ImportedModelRecord, file = model.files.original
  const before = new Map(f.values), writes = f.writes.length, sensitive = 'private-key-or-token-must-not-be-returned'
  const request = () => new Request(origin, { headers: { Range: 'bytes=0-23', 'If-Match': `"${file.sha256}"` } })
  let cancelled = 0
  const object = (length = 24): ImportedArtifactObject => ({ key: file.key, size: file.bytes,
    customMetadata: { sha256: file.sha256 }, httpMetadata: { contentType: file.mime },
    body: new ReadableStream({ start(controller) { controller.enqueue(new Uint8Array(length)); controller.close() }, cancel() { cancelled++ } }) })
  const cases: { name: string; code: string; get: ImportedArtifactBucket['get'] }[] = [
    { name: 'missing object', code: 'SAVED_FILE_OBJECT_MISSING', get: async () => null },
    { name: 'private object key mismatch', code: 'SAVED_FILE_METADATA_KEY_MISMATCH', get: async () => ({ ...object(), key: sensitive }) },
    { name: 'total size is not range size', code: 'SAVED_FILE_METADATA_SIZE_MISMATCH', get: async () => ({ ...object(), size: 24 }) },
    { name: 'hash metadata mismatch', code: 'SAVED_FILE_METADATA_HASH_MISMATCH', get: async () => ({ ...object(), customMetadata: { sha256: sensitive } }) },
    { name: 'MIME mismatch', code: 'SAVED_FILE_METADATA_MIME_MISMATCH', get: async () => ({ ...object(), httpMetadata: { contentType: sensitive } }) },
    { name: 'R2 get throws sensitive text', code: 'SAVED_FILE_RANGE_READ_FAILED', get: async () => { throw new Error(sensitive) } },
    { name: 'range body read throws sensitive text', code: 'SAVED_FILE_RANGE_READ_FAILED', get: async () => ({ ...object(), body: new ReadableStream({ pull() { throw new Error(sensitive) } }) }) },
    { name: 'range ends early', code: 'SAVED_FILE_RANGE_INCOMPLETE', get: async () => object(23) },
    { name: 'range returns extra bytes', code: 'SAVED_FILE_RANGE_OVERFLOW', get: async () => object(25) },
  ]
  for (const entry of cases) await t.test(entry.name, async () => {
    const response = await importedModelDownload({ get: entry.get }, model, 'original', request())
    assert.equal(response.status, 502)
    const raw = await response.text(), payload = JSON.parse(raw)
    assert.deepEqual(Object.keys(payload).sort(), ['code', 'error'])
    assert.equal(payload.code, entry.code)
    assert.equal(response.headers.get('Content-Range'), null, 'Failed reads never emit successful range headers')
    assert.equal(raw.includes(sensitive), false)
    assert.equal(raw.includes(file.key), false)
    assert.equal(raw.includes(file.sha256), false)
  })
  assert.ok(cancelled >= 4, 'Rejected metadata cancels the unread R2 response')
  const invalid = await importedModelDownload(f.bucket, model, '../private-key', request())
  assert.equal(invalid.status, 502)
  assert.equal((await invalid.json() as { code: string }).code, 'SAVED_FILE_UNVERIFIED')
  assert.deepEqual(f.values, before); assert.equal(f.writes.length, writes)
})

test('saved-artifact configuration failures have a fixed code only on the exact GET route', async () => {
  const error = 'The job receipt service is not configured.'
  const call = (path: string, method = 'GET') => handle(new Request(origin + path, { method, headers: { Origin: origin } }), {},
    async () => { throw new Error('Configuration failures must not contact an upstream service') })
  for (const artifact of ['original', `texture-${'a'.repeat(64)}`]) {
    const response = await call(`/api/studio/jobs/${id}/artifacts/${artifact}`)
    assert.equal(response.status, 503)
    assert.deepEqual(await response.json(), { error, code: 'SAVED_FILE_REQUEST_UNAVAILABLE' })
  }
  for (const [path, method] of [
    [`/api/studio/jobs/${id}/model`, 'GET'], [`/api/studio/jobs/${id}/exports/pbr`, 'GET'],
    [`/api/studio/library/${id}`, 'GET'], [`/api/studio/jobs/${id}/artifacts/original/extra`, 'GET'],
    [`/api/studio/jobs/${id}/artifacts/unknown`, 'GET'], ['/api/studio/jobs/not-a-uuid/artifacts/original', 'GET'],
    [`/api/studio/jobs/${id}/artifacts/original`, 'HEAD'], [`/api/studio/jobs/${id}/artifacts/original`, 'POST'],
  ]) {
    const response = await call(path, method)
    assert.equal(response.status, 503)
    assert.deepEqual(await response.json(), { error }, `${method} ${path} keeps its existing response`)
  }
})

test('the Worker preserves original range headers and distinguishes read-service failures without bypassing account checks', async t => {
  const f = fixture(); await f.run()
  const model = f.values.get(IMPORTED_MODEL_PREFIX + id) as ImportedModelRecord, file = model.files.original
  const before = new Map(f.values), writes = f.writes.length, sensitive = 'upstream-private-key-and-session-token'
  const accountObject = new AccountEntitlements({ storage: f.storage }, {}, () => Date.now())
  const ranges: { offset: number; length: number }[] = []
  let failure = ''
  const env: StudioEnv = { OWNER_ACCESS_TOKEN: 'diagnostic-test-secret-'.repeat(3), ENFORCE_ACCOUNT_ENTITLEMENTS: 'true',
    OWNER_MODEL_ARTIFACTS: { get(key, options) { if (options) ranges.push(options.range); return f.bucket.get(key, options) } },
    ACCOUNT_LIMITER: { async limit() { return { success: true } } },
    GENERATION_LIMITER: { async limit() {
      if (failure === 'limiter') throw new Error(sensitive)
      return { success: failure !== 'rate-limit' }
    } },
    GENERATION_BUDGET: { idFromName() { throw new Error('Saved-file reads cannot access the generation budget') }, get() { throw new Error('Saved-file reads cannot access the generation budget') } },
    ACCOUNT_ENTITLEMENTS: { idFromName: name => name, get() { return { async fetch(request) {
      assert.equal(request.method, 'GET', 'Only existing account metadata may be read')
      if (failure === 'library') throw new Error(sensitive)
      if (failure === 'library-response') return new Response(sensitive, { status: 503 })
      if (failure === 'library-shape') return Response.json(null)
      if (failure === 'revoked') return Response.json({ model: null })
      return accountObject.fetch(request)
    } } } } }
  const fetcher: typeof fetch = async input => {
    assert.equal(new URL(String(input)).pathname, '/auth/v1/user', 'No provider request is allowed')
    if (failure === 'auth') throw new Error(sensitive)
    if (failure === 'auth-response') return new Response(sensitive, { status: 503 })
    if (failure === 'signed-out') return Response.json({}, { status: 401 })
    return Response.json({ id: owner, email: 'owner@example.test' })
  }
  const call = (path: string, headers: Record<string, string> = {}) => handle(new Request(origin + path, { headers: {
    Cookie: '__Host-worldifact-access=owner-token', ...headers,
  } }), env, fetcher)
  const detail = await (await call('/api/studio/library/' + id)).json() as { model: StudioLibraryModel }
  const headers = { 'X-WORLDIFACT-Job': detail.model.receipt.ticket, Range: 'bytes=0-23', 'If-Match': `"${file.sha256}"` }
  const path = '/api/studio/jobs/' + id + '/artifacts/original'
  const valid = await call(path, headers)
  assert.equal(valid.status, 206)
  assert.equal(valid.headers.get('Content-Range'), `bytes 0-23/${file.bytes}`)
  assert.equal(valid.headers.get('ETag'), `"${file.sha256}"`)
  assert.equal((await valid.arrayBuffer()).byteLength, 24)
  assert.deepEqual(ranges, [{ offset: 0, length: 24 }])
  const reads = f.calls()
  for (const [mode, code] of [['auth', 'SAVED_FILE_AUTH_UNAVAILABLE'], ['auth-response', 'SAVED_FILE_AUTH_UNAVAILABLE'],
    ['library', 'SAVED_FILE_LIBRARY_UNAVAILABLE'], ['library-response', 'SAVED_FILE_LIBRARY_UNAVAILABLE'],
    ['limiter', 'SAVED_FILE_LIMITER_UNAVAILABLE'], ['library-shape', 'SAVED_FILE_REQUEST_UNAVAILABLE']]) {
    failure = mode
    const response = await call(path, headers), raw = await response.text()
    assert.equal(response.status, 503, mode)
    assert.equal(JSON.parse(raw).code, code, mode)
    assert.equal(raw.includes(sensitive), false, mode)
    assert.equal(raw.includes(file.key), false, mode)
    assert.equal(raw.includes(detail.model.receipt.ticket), false, mode)
    assert.equal(f.calls(), reads, 'A failed authority check cannot read R2')
  }
  for (const [mode, status] of [['signed-out', 401], ['revoked', 403], ['rate-limit', 429]] as const) {
    failure = mode
    const response = await call(path, headers)
    assert.equal(response.status, status)
    assert.equal((await response.text()).includes('SAVED_FILE_'), false, 'Authority denials retain their existing meaning')
    assert.equal(f.calls(), reads)
  }
  failure = ''
  const genericError = 'The request could not be confirmed. Preserve your inputs and receipt; never automatically resubmit a paid job.'
  const receiptFailure = t.mock.method(crypto.subtle, 'verify', async () => { throw new Error(sensitive) })
  try {
    const response = await call(path, headers)
    assert.equal(response.status, 503)
    assert.deepEqual(await response.json(), { error: genericError, code: 'SAVED_FILE_REQUEST_UNAVAILABLE' })
    assert.equal(f.calls(), reads, 'Unexpected receipt failures cannot read R2')
    const otherRoute = await call('/api/studio/jobs/' + id + '/model', headers)
    assert.equal(otherRoute.status, 503)
    assert.deepEqual(await otherRoute.json(), { error: genericError }, 'Other routes keep the existing generic response')
  } finally { receiptFailure.mock.restore() }
  const invalidReceipt = await call(path, { ...headers, 'X-WORLDIFACT-Job': 'invalid-receipt' })
  assert.equal(invalidReceipt.status, 401)
  assert.equal((await invalidReceipt.text()).includes('SAVED_FILE_'), false)
  assert.equal(f.calls(), reads)
  const wrongHash = await call(path, { ...headers, 'If-Match': `"${'0'.repeat(64)}"` })
  assert.equal(wrongHash.status, 412); assert.equal(f.calls(), reads)
  assert.deepEqual(f.values, before); assert.equal(f.writes.length, writes)
})

test('colored derivative is bound to the owned original and geometry without changing the durable model', async () => {
  const f = fixture(); await f.run()
  const model = f.values.get(IMPORTED_MODEL_PREFIX + id) as ImportedModelRecord, before = structuredClone(model)
  const key = f.prefix + 'outputs/preview-2k/', raw = detailedGLBFixture()
  const file = { key: key + 'model.glb', bytes: raw.length, sha256: sha(raw), mime: 'model/gltf-binary' }
  const manifest = { revision: 'general3d-preview-2k-v1', jobId: id, resultSha256: model.resultSha256,
    originalSha256: model.files.original.sha256, geometrySha256: model.files.geometry.sha256,
    width: 2048, height: 2048, geometryChanged: false, newInference: false, file }
  const saveManifest = () => { const raw = jsonBytes(manifest); f.objects.set(key + 'manifest.json', { raw, total: raw.length, mime: 'application/json', hash: sha(raw) }) }
  f.objects.set(file.key, { raw, total: raw.length, mime: file.mime, hash: file.sha256 }); saveManifest()
  const projected = await publicImportedModel(f.bucket, model)
  assert.equal(projected.preview, 'downsampled-2k')
  assert.equal(projected.artifacts.at(-1)?.sha256, file.sha256)
  assert.deepEqual(new Uint8Array(await (await importedModelDownload(f.bucket, model, 'preview-2k')).arrayBuffer()), raw)
  assert.deepEqual(model, before)
  manifest.originalSha256 = '0'.repeat(64); saveManifest()
  await assert.rejects(publicImportedModel(f.bucket, model), /UNVERIFIED/)
  assert.equal((await importedModelDownload(f.bucket, model, 'model')).status, 502)
})
