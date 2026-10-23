import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { importOwnerNativeModel, importedModelRecord, importedModelDownload, publicImportedModel, IMPORTED_MODEL_PREFIX, IMPORTED_MODEL_INDEX, IMPORTED_OWNER_SHA, type ImportedModelRecord, type ImportedArtifactBucket } from '../server/importedModelLibrary.ts'
import type { EntitlementStorage } from '../server/entitlements.ts'
import { readImportedStudioModel } from '../src/lib/studioImportedModel.ts'
import { detailedAssemblyGLBFixture } from './detailed-studio-fixture.ts'
const owner = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', id = 'b7751195-6968-4fe1-b378-4f6a201dcd96', now = Date.now()
const sha = (value: string | Uint8Array) => createHash('sha256').update(value).digest('hex')
const prompt = 'One complete fantasy dragon, full body.'
function fixture(change: Record<string, unknown> = {}) {
  const prefix = `jobs/native-text-pilot-v1/${IMPORTED_OWNER_SHA}/${id}/`, glb = detailedAssemblyGLBFixture(1, 100, 1)
  const file = { key: prefix + 'outputs/game.glb', bytes: glb.length, sha256: sha(glb), mime: 'model/gltf-binary' }
  const result = { revision: 'worldifact-native-text-shap-e-pilot-v1', jobId: id, scope: IMPORTED_OWNER_SHA,
    model: 'openai/shap-e:text300M', state: 'GAME_EXPERIMENTAL_REVIEW_REQUIRED', realTextConditioning: true,
    referenceImages: 0, has8kTextures: false, makeReady: false, printReady: false, ownerGalleryRegistered: false,
    promptSha256: sha(prompt), fingerprint: 'e'.repeat(64), subject: 'dragon', geometry: { triangleCount: 100, meshCount: 1 }, artifact: file, ...change }
  const raw = new TextEncoder().encode(JSON.stringify(result)), reads: string[] = []
  let corrupt = false
  const bucket: ImportedArtifactBucket = { async get(key) {
    reads.push(key)
    if (![prefix + 'result.json', file.key].includes(key)) return null
    const data = key === file.key ? glb.slice() : raw.slice()
    if (corrupt && key === file.key) data[data.length - 1] ^= 1
    return { key, size: data.length, customMetadata: key === file.key ? { sha256: file.sha256 } : undefined,
      httpMetadata: { contentType: key === file.key ? file.mime : 'application/json' }, body: new Blob([data]).stream() }
  } }
  const values = new Map<string, unknown>([['balance', 1234]]), writes: string[] = []
  const storage: EntitlementStorage = { async get<T>(key: string) { return structuredClone(values.get(key)) as T | undefined },
    async put(key, value) { writes.push(key); values.set(key, structuredClone(value)) }, async transaction(fn) { return fn(storage) } }
  const run = (bound = true, account = owner, overrides: Record<string, unknown> = {}) => {
    const body = JSON.stringify({ jobId: id, prompt, resultSha256: sha(raw), ...overrides })
    const request = new Request('https://entitlements.internal/native-text-model-library', { method: 'POST', body,
      headers: { 'Content-Length': String(new TextEncoder().encode(body).length), 'X-WORLDIFACT-Import-Approval': 'IMPORT-VERIFIED-OWNER-MODEL' } })
    return importOwnerNativeModel(request, storage, { OWNER_MODEL_ARTIFACTS: bucket }, account, bound, now, sha(owner))
  }
  return { run, values, writes, reads, bucket, glb, corrupt() { corrupt = true } }
}
test('native private import preserves truthful provenance, original bytes, billing and idempotency', async () => {
  const f = fixture()
  assert.equal((await f.run()).status, 201)
  const model = f.values.get(IMPORTED_MODEL_PREFIX + id) as ImportedModelRecord
  assert.ok(importedModelRecord(model, now))
  assert.equal(model.imported.geometryEngine, 'openai/shap-e:text300M')
  assert.equal(model.imported.conditioning, 'text')
  assert.deepEqual(f.writes, [IMPORTED_MODEL_PREFIX + id, IMPORTED_MODEL_INDEX])
  assert.equal(f.values.get('balance'), 1234)
  const reads = f.reads.length
  assert.deepEqual(await publicImportedModel(f.bucket, model), model.imported)
  assert.equal(f.reads.length, reads)
  assert.equal((await f.run()).status, 200)
  assert.equal(f.reads.length, reads)
  const response = await importedModelDownload(f.bucket, model, 'geometry')
  assert.equal(response.status, 200)
  assert.deepEqual(new Uint8Array(await response.arrayBuffer()), f.glb)
})
test('owner binding and exact receipt hash are required before any gallery write', async () => {
  for (const params of [[false, owner], [true, 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb']] as const) {
    const f = fixture(); assert.equal((await f.run(params[0], params[1])).status, 403); assert.equal(f.reads.length, 0); assert.equal(f.writes.length, 0)
  }
  const f = fixture(); assert.equal((await f.run(true, owner, { resultSha256: '0'.repeat(64) })).status, 409)
  assert.equal(f.reads.length, 1); assert.equal(f.writes.length, 0)
})
test('cross-owner, quality mislabels, incomplete data and prompt mismatches cannot import', async () => {
  for (const change of [{ scope: '0'.repeat(64) }, { has8kTextures: true }, { printReady: true }, { referenceImages: 1 },
    { promptSha256: '0'.repeat(64) }, { geometry: { triangleCount: 101, meshCount: 1 } }]) {
    const f = fixture(change); assert.equal((await f.run()).status, 409); assert.equal(f.writes.length, 0)
  }
  const f = fixture(); f.corrupt(); assert.equal((await f.run()).status, 409); assert.equal(f.writes.length, 0)
})
test('native model cannot masquerade as TRELLIS or escape its immutable prefix', async () => {
  const f = fixture(); assert.equal((await f.run()).status, 201)
  const model = f.values.get(IMPORTED_MODEL_PREFIX + id) as ImportedModelRecord
  assert.equal(readImportedStudioModel({ ...model.imported, geometryEngine: 'microsoft/TRELLIS.2-4B' }), undefined)
  assert.equal(readImportedStudioModel({ ...model.imported, preview: 'textured' }), undefined)
  assert.equal(importedModelRecord({ ...model, files: { geometry: { ...model.files.geometry, key: 'jobs/other/game.glb' } } }, now), false)
  assert.equal((await f.run(true, owner, { prompt: 'A substituted new prompt' })).status, 409)
})
