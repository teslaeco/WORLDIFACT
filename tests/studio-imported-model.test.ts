import test from 'node:test'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { readImportedStudioModel, validateImportedStudioArtifact, IMPORTED_STUDIO_ARTIFACT_LIMIT, type ImportedStudioModel } from '../src/lib/studioImportedModel.ts'
import { getStudioLibraryModel, readStudioLibraryArtifact, readStudioLibraryModel, StudioLibraryAccountError } from '../src/lib/studioLibrary.ts'
import { STUDIO_MODEL_LIMIT } from '../src/lib/studioProtocol.ts'

const id = '11111111-1111-4111-8111-111111111111'
const sha = (bytes: Uint8Array) => createHash('sha256').update(bytes).digest('hex')
const geometry = new Uint8Array(24)
const view = new DataView(geometry.buffer)
view.setUint32(0, 0x46546c67, true); view.setUint32(4, 2, true); view.setUint32(8, geometry.length, true)
const manifest = new TextEncoder().encode('{"revision":"general3d-detached-v1"}')
const texture = new Uint8Array(33)
texture.set([137, 80, 78, 71, 13, 10, 26, 10]); const png = new DataView(texture.buffer)
png.setUint32(8, 13); png.setUint32(12, 0x49484452); png.setUint32(16, 8192); png.setUint32(20, 8192)
const textureId = `texture-${sha(texture)}`
const imported = (): ImportedStudioModel => ({ revision: 'general3d-owner-library-v1', geometryEngine: 'microsoft/TRELLIS.2-4B',
  planner: 'no-astra-image-conditioned', conditioning: 'single-image', preview: 'textured', artifacts: [
    { id: 'geometry', name: 'model.geometry.glb', mime: 'model/gltf-binary', bytes: geometry.length, sha256: sha(geometry) },
    { id: 'manifest', name: 'manifest.json', mime: 'application/json', bytes: manifest.length, sha256: sha(manifest) },
    { id: textureId, name: `${sha(texture)}.png`, mime: 'image/png', bytes: texture.length, sha256: sha(texture), width: 8192, height: 8192 },
    { id: 'original', name: 'model.textured.glb', mime: 'model/gltf-binary', bytes: geometry.length, sha256: sha(geometry) },
  ] })
const model = () => ({ id, prompt: 'Private original character', createdAt: '2026-10-21T00:00:00Z', completedAt: '2026-10-21T00:01:00Z',
  review: 'UNREVIEWED' as const, downloadAllowed: true, imported: imported(),
  receipt: { id, ticket: `library.${id}.1792540800000.${'a'.repeat(64)}.${'b'.repeat(64)}`, createdAt: '2026-10-21T00:01:00Z' } })
const signal = () => new AbortController().signal

test('imported metadata preserves exact immutable dimensions and refuses paths, invented provenance and duplicate artifacts', () => {
  assert.deepEqual(readImportedStudioModel(imported()), imported())
  for (const change of [
    (value: any) => { value.planner = 'gpt-6-astra' },
    (value: any) => { value.conditioning = 'multi-view' },
    (value: any) => { delete value.preview },
    (value: any) => { value.preview = 'native-8k' },
    (value: any) => { value.artifacts[0].key = 'private/storage/key' },
    (value: any) => { value.artifacts[0].name = '../../private.glb' },
    (value: any) => { value.artifacts[0].width = 8192 },
    (value: any) => { value.artifacts[2].width = 0 },
    (value: any) => { value.artifacts[2].native = true },
    (value: any) => { value.artifacts.push(value.artifacts[0]) },
    (value: any) => { value.artifacts.shift() },
    (value: any) => { value.artifacts = value.artifacts.filter((artifact: { id: string }) => artifact.id !== 'original') },
  ]) {
    const value = structuredClone(imported()); change(value)
    assert.equal(readImportedStudioModel(value), undefined)
  }
})

test('imported downloads verify immutable bytes, actual image dimensions and GLB container without generation calls', async () => {
  const files = new Map([['geometry', geometry], ['manifest', manifest], [textureId, texture], ['original', geometry]])
  for (const artifact of imported().artifacts) {
    const calls: string[] = []
    const blob = await readStudioLibraryArtifact('owner-a', model(), artifact.id, signal(), async (path, init) => {
      calls.push(String(path)); assert.equal(init?.method, 'GET'); assert.equal(init?.credentials, 'same-origin')
      assert.equal(new Headers(init?.headers).get('X-WORLDIFACT-Job'), model().receipt.ticket)
      return new Response(files.get(artifact.id)!, { headers: { 'Content-Length': String(artifact.bytes) } })
    })
    assert.deepEqual(new Uint8Array(await blob.arrayBuffer()), files.get(artifact.id))
    assert.deepEqual(calls, [`/api/studio/jobs/${id}/artifacts/${artifact.id}`])
  }
  await assert.rejects(readStudioLibraryArtifact('owner-a', model(), '../secret', signal(), async () => { throw new Error('Must not fetch') }), /Unsupported/)
  await assert.rejects(readStudioLibraryArtifact('owner-a', model(), 'source', signal(), async () => { throw new Error('Must not fetch') }), /not recorded/)
  await assert.rejects(readStudioLibraryArtifact('owner-a', model(), 'geometry', signal(), async () => new Response(geometry.slice(0, 20))), /incomplete/)
  const corrupt = geometry.slice(); corrupt[15] = 1
  await assert.rejects(readStudioLibraryArtifact('owner-a', model(), 'geometry', signal(), async () => new Response(corrupt)), /hash/)
  await assert.rejects(validateImportedStudioArtifact(new Blob([texture]), { ...imported().artifacts[2], width: 4096 }), /pixel dimensions/)
})

test('expired imported receipt renews only the same owner and immutable artifact; a changed account or artifact stops download', async () => {
  const paths: string[] = []
  await readStudioLibraryArtifact('owner-a', model(), 'geometry', signal(), async (path) => {
    paths.push(String(path))
    return String(path).includes('/library/') ? Response.json({ accountId: 'owner-a', model: model() })
      : paths.length === 1 ? Response.json({ code: 'STUDIO_LIBRARY_RECEIPT_EXPIRED' }, { status: 401 }) : new Response(geometry)
  })
  assert.deepEqual(paths, [`/api/studio/jobs/${id}/artifacts/geometry`, `/api/studio/library/${id}`, `/api/studio/jobs/${id}/artifacts/geometry`])
  for (const wrongAccount of [true, false]) {
    let requests = 0
    await assert.rejects(readStudioLibraryArtifact('owner-a', model(), 'geometry', signal(), async () => {
      requests++
      if (requests === 1) return Response.json({ code: 'STUDIO_LIBRARY_RECEIPT_EXPIRED' }, { status: 401 })
      const changed = model(); if (!wrongAccount) changed.imported.artifacts[0].sha256 = 'c'.repeat(64)
      return Response.json({ accountId: wrongAccount ? 'owner-b' : 'owner-a', model: changed })
    }), wrongAccount ? StudioLibraryAccountError : /identity changed/)
    assert.equal(requests, 2)
  }
})

test('mixed Oracle/imported provenance is rejected before any artifact request', async () => {
  const mixed = { ...model(), generationTiming: { source: 'oracle-worker', durationSeconds: 1 } }
  await assert.rejects(getStudioLibraryModel('owner-a', id, signal(), async () => Response.json({ accountId: 'owner-a', model: mixed })), /provenance/)
})

test('large original and texture metadata retain separate download limits without expanding the preview limit', async () => {
  const large = imported()
  large.preview = 'untextured-geometry'
  large.artifacts.find(artifact => artifact.id === 'original')!.bytes = 160 * 1024 * 1024
  large.artifacts.find(artifact => artifact.id === textureId)!.bytes = 87 * 1024 * 1024
  assert.deepEqual(readImportedStudioModel(large), large)
  assert.equal(IMPORTED_STUDIO_ARTIFACT_LIMIT, 256 * 1024 * 1024)
  assert.equal(STUDIO_MODEL_LIMIT, 48 * 1024 * 1024)
  const overOriginal = structuredClone(large)
  overOriginal.artifacts.find(artifact => artifact.id === 'original')!.bytes = IMPORTED_STUDIO_ARTIFACT_LIMIT + 1
  assert.equal(readImportedStudioModel(overOriginal), undefined)
  const overGeometry = structuredClone(large)
  overGeometry.artifacts[0].bytes = 50_000_001
  assert.equal(readImportedStudioModel(overGeometry), undefined)
  await assert.rejects(readStudioLibraryModel('owner-a', { ...model(), imported: large }, signal(), async () =>
    new Response(geometry, { headers: { 'Content-Length': String(160 * 1024 * 1024) } })), /download size limit/)
  // The immutable original uses GLB container validation. It does not enter
  // the bounded preview scene parser (this inert fixture has no scene JSON).
  const original = imported().artifacts.find(artifact => artifact.id === 'original')!
  await validateImportedStudioArtifact(new Blob([geometry]), original)
})
