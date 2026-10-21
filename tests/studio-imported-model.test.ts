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

function largeTextureModel() {
  const data = new Uint8Array(8 * 1024 * 1024 + 33); data.set(texture)
  const saved = model(), file = saved.imported.artifacts[2]
  file.bytes = data.length; file.sha256 = sha(data); file.id = `texture-${file.sha256}`; file.name = `${file.sha256}.png`
  return { saved, data, file }
}
function rangeResponse(data: Uint8Array, file: { sha256: string }, init?: RequestInit, short = false) {
  const header = new Headers(init?.headers), range = /^bytes=(\d+)-(\d+)$/.exec(header.get('Range')!)!
  assert.equal(header.get('If-Match'), `"${file.sha256}"`)
  const start = Number(range[1]), end = Number(range[2])
  return new Response(data.slice(start, short ? start + 7 : end + 1), { status: 206,
    headers: { 'Content-Range': `bytes ${start}-${end}/${data.length}`, ETag: `"${file.sha256}"` } })
}
test('large private texture resumes a short range and keeps completed ranges without resubmitting generation', async () => {
  const { saved, data, file } = largeTextureModel(), ranges: string[] = []
  const blob = await readStudioLibraryArtifact('owner-a', saved, file.id, signal(), async (path, init) => {
    assert.equal(init?.method, 'GET'); assert.equal(path, `/api/studio/jobs/${id}/artifacts/${file.id}`)
    ranges.push(new Headers(init?.headers).get('Range')!)
    return rangeResponse(data, file, init, ranges.length === 2)
  })
  assert.deepEqual(ranges, ['bytes=0-4194303', 'bytes=4194304-8388607', 'bytes=4194304-8388607', 'bytes=8388608-8388640'])
  assert.equal(sha(new Uint8Array(await blob.arrayBuffer())), file.sha256)
})
test('range errors, changed identity, and full-file corruption cannot yield a download', async () => {
  const { saved, data, file } = largeTextureModel()
  let calls = 0
  await assert.rejects(readStudioLibraryArtifact('owner-a', saved, file.id, signal(), async () => {
    calls++; return new Response('upstream unavailable', { status: 502 })
  }), /temporarily unavailable/)
  assert.equal(calls, 3)
  await assert.rejects(readStudioLibraryArtifact('owner-a', saved, file.id, signal(), async () => new Response('wrong full response')), /range could not be verified/)
  const corrupted = data.slice(); corrupted[100] ^= 1
  await assert.rejects(readStudioLibraryArtifact('owner-a', saved, file.id, signal(), async (_, init) => rangeResponse(corrupted, file, init)), /hash/)
  let count = 0
  await assert.rejects(readStudioLibraryArtifact('owner-a', saved, file.id, signal(), async (path) => {
    count++
    return String(path).includes('/library/') ? Response.json({ accountId: 'other-owner', model: saved })
      : Response.json({ code: 'STUDIO_LIBRARY_RECEIPT_EXPIRED' }, { status: 401 })
  }), StudioLibraryAccountError)
  assert.equal(count, 2)
})
test('colored preview reads the owned derivative instead of the white geometry', async () => {
  const saved = model(); saved.imported.preview = 'downsampled-2k'
  saved.imported.artifacts.push({ ...saved.imported.artifacts[0], id: 'preview-2k', name: 'model.preview-2K.glb' })
  const paths: string[] = []
  await readStudioLibraryModel('owner-a', saved, signal(), async path => { paths.push(String(path)); return new Response(geometry) })
  assert.deepEqual(paths, [`/api/studio/jobs/${id}/artifacts/preview-2k`])
})

test('failed saved-file ranges identify the HTTP status and safe stage without repeating completed parts', async () => {
  for (const [status, code] of [[502, 'SAVED_FILE_RANGE_INCOMPLETE'], [503, 'SAVED_FILE_AUTH_UNAVAILABLE']] as const) {
    const { saved, data, file } = largeTextureModel(), ranges: string[] = []
    await assert.rejects(readStudioLibraryArtifact('owner-a', saved, file.id, signal(), async (_, init) => {
      assert.equal(init?.method, 'GET')
      const range = new Headers(init?.headers).get('Range')!
      ranges.push(range)
      return ranges.length === 1 ? rangeResponse(data, file, init)
        : Response.json({ code, error: 'Do not expose private storage/key or secret-token' }, { status })
    }), error => {
      assert.ok(error instanceof Error)
      assert.match(error.message, new RegExp(`HTTP ${status}; ${code}; bytes 4194304-8388607/8388641`))
      assert.doesNotMatch(error.message, /storage\/key|secret-token|Do not expose/)
      return true
    })
    assert.deepEqual(ranges, ['bytes=0-4194303', ...Array(3).fill('bytes=4194304-8388607')])
  }
})

test('download diagnostics discard unknown, oversized, malformed and non-JSON upstream errors', async () => {
  const responses = [
    () => Response.json({ code: 'PRIVATE_SECRET_TOKEN', error: 'private-message' }, { status: 503 }),
    () => Response.json({ code: 'SAVED_FILE_RANGE_READ_FAILED', error: 'x'.repeat(2049) }, { status: 502 }),
    () => new Response('{"code":"SAVED_FILE_RANGE_READ_FAILED",', { status: 502, headers: { 'Content-Type': 'application/json' } }),
    () => new Response('<html>PRIVATE_SECRET_TOKEN</html>', { status: 502, headers: { 'Content-Type': 'text/html' } }),
  ]
  for (const response of responses) {
    const { saved, file } = largeTextureModel()
    await assert.rejects(readStudioLibraryArtifact('owner-a', saved, file.id, signal(), async () => response()), error => {
      assert.ok(error instanceof Error)
      assert.match(error.message, /HTTP 50[23]; bytes 0-4194303\/8388641/)
      assert.doesNotMatch(error.message, /PRIVATE_SECRET_TOKEN|private-message|SAVED_FILE_RANGE_READ_FAILED|<html>/)
      return true
    })
  }
})

test('cancellation while discarding the final error body retains the caller abort', async () => {
  const { saved, file } = largeTextureModel(), controller = new AbortController()
  const cancelled = new DOMException('Cancelled by owner', 'AbortError')
  let calls = 0
  await assert.rejects(readStudioLibraryArtifact('owner-a', saved, file.id, controller.signal, async () => {
    calls++
    return new Response(new ReadableStream({ cancel() { if (calls === 3) controller.abort(cancelled) } }),
      { status: 503, headers: { 'Content-Type': 'text/html' } })
  }), error => error === cancelled)
  assert.equal(calls, 3)
})
