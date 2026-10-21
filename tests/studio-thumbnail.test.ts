import test from 'node:test'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { createThumbnailQueue, THUMBNAIL_MAX_BYTES } from '../src/lib/studioThumbnail.ts'
import { readStudioLibraryModel } from '../src/lib/studioLibrary.ts'
import type { ImportedStudioModel } from '../src/lib/studioImportedModel.ts'
import type { StudioLibraryModel } from '../src/lib/studioProtocol.ts'

test('thumbnail work is serial; cancelled queued work cannot read files and a failed task does not block the next card', async () => {
  const queue = createThumbnailQueue(), signal = new AbortController().signal, cancelled = new AbortController()
  let release!: () => void; const pending = new Promise<void>(resolve => { release = resolve })
  const seen: string[] = []
  const a = queue(signal, async () => { seen.push('first'); await pending; throw Error('Unsupported model') })
  const rejected = assert.rejects(a, /Unsupported/)
  const b = queue(cancelled.signal, async () => { seen.push('cancelled'); return 2 })
  const aborted = assert.rejects(b, /abort/i)
  const c = queue(signal, async () => { seen.push('last'); return 3 })
  await Promise.resolve(); assert.deepEqual(seen, ['first'])
  cancelled.abort(); release(); await Promise.all([rejected, aborted]); assert.equal(await c, 3)
  assert.deepEqual(seen, ['first', 'last'])
})

test('thumbnail reads retain account receipts, GET-only access and smaller byte caps', async () => {
  const id = '11111111-1111-4111-8111-111111111111'
  const model: StudioLibraryModel = { id, prompt: 'Fixture', createdAt: '2026-10-11T00:00:00Z', completedAt: '2026-10-11T00:00:01Z', review: 'UNREVIEWED', downloadAllowed: true,
    receipt: { id, createdAt: '2026-10-11T00:00:00Z', ticket: `library.${id}.1791676800000.${'a'.repeat(64)}.${'b'.repeat(64)}` } }
  let calls = 0
  const fetcher: typeof fetch = async (url, init) => {
    calls++; assert.equal(url, `/api/studio/jobs/${id}/model`); assert.equal(init?.method, 'GET')
    assert.equal(init?.credentials, 'same-origin'); assert.equal(init?.redirect, 'error')
    assert.equal(new Headers(init?.headers).get('X-WORLDIFACT-Job'), model.receipt.ticket)
    return new Response('x', { headers: { 'content-length': String(THUMBNAIL_MAX_BYTES + 1) } })
  }
  await assert.rejects(readStudioLibraryModel('owner-a', model, new AbortController().signal, fetcher, THUMBNAIL_MAX_BYTES), /size limit/)
  assert.equal(calls, 1)
  await assert.rejects(readStudioLibraryModel('', model, new AbortController().signal, fetcher, THUMBNAIL_MAX_BYTES), /Sign in/)
  assert.equal(calls, 1)
})

function importedThumbnail(preview: ImportedStudioModel['preview'], size = 24) {
  const id = '11111111-1111-4111-8111-111111111111'
  const selectedId = preview === 'untextured-geometry' ? 'geometry' : preview === 'textured' ? 'original' : 'preview-2k'
  const files = new Map<string, Uint8Array<ArrayBuffer>>()
  const artifacts = [
    { id: 'geometry', name: 'model.geometry.glb' },
    { id: 'original', name: 'model.textured.glb' },
    ...(preview === 'downsampled-2k' ? [{ id: 'preview-2k', name: 'model.preview-2K.glb' }] : []),
  ].map((file, index) => {
    const data = new Uint8Array(file.id === selectedId ? size : 24), view = new DataView(data.buffer)
    view.setUint32(0, 0x46546c67, true); view.setUint32(4, 2, true); view.setUint32(8, data.length, true)
    data[20] = index
    files.set(file.id, data)
    return { ...file, mime: 'model/gltf-binary', bytes: data.length, sha256: createHash('sha256').update(data).digest('hex') }
  })
  artifacts.push({ id: 'manifest', name: 'manifest.json', mime: 'application/json', bytes: 2, sha256: createHash('sha256').update('{}').digest('hex') })
  const model: StudioLibraryModel = { id, prompt: 'Imported thumbnail fixture', createdAt: '2026-10-21T00:00:00Z', completedAt: '2026-10-21T00:01:00Z',
    review: 'UNREVIEWED', downloadAllowed: true,
    receipt: { id, createdAt: '2026-10-21T00:01:00Z', ticket: `library.${id}.1792540800000.${'a'.repeat(64)}.${'b'.repeat(64)}` },
    imported: { revision: 'general3d-owner-library-v1', geometryEngine: 'microsoft/TRELLIS.2-4B', planner: 'no-astra-image-conditioned',
      conditioning: 'single-image', preview, artifacts } }
  return { model, selectedId, file: artifacts.find(file => file.id === selectedId)!, data: files.get(selectedId)! }
}

test('imported list thumbnails reject recorded files above 16 MiB before any request, including the ambiguous model route', async () => {
  assert.equal(THUMBNAIL_MAX_BYTES, 16 * 1024 * 1024)
  for (const preview of ['untextured-geometry', 'textured', 'downsampled-2k'] as const) {
    const { model, file } = importedThumbnail(preview)
    file.bytes = THUMBNAIL_MAX_BYTES + 1
    let calls = 0
    // Before the fix, untextured list metadata requested /model and could make
    // the server read its entire colored derivative before this client rejected it.
    await assert.rejects(readStudioLibraryModel('owner-a', model, new AbortController().signal, async () => {
      calls++
      return new Response('x', { headers: { 'Content-Length': '45461296' } })
    }, THUMBNAIL_MAX_BYTES), /preview file limit/)
    assert.equal(calls, 0, `${preview} must be refused using metadata alone`)
  }
})

test('admitted imported thumbnails request the exact recorded artifact and verify its immutable hash', async () => {
  for (const preview of ['untextured-geometry', 'textured', 'downsampled-2k'] as const) {
    const { model, selectedId, file, data } = importedThumbnail(preview)
    const paths: string[] = []
    const blob = await readStudioLibraryModel('owner-a', model, new AbortController().signal, async (path, init) => {
      paths.push(String(path)); assert.equal(init?.method, 'GET'); assert.equal(init?.credentials, 'same-origin')
      assert.equal(init?.redirect, 'error'); assert.equal(init?.cache, 'no-store')
      const headers = new Headers(init?.headers)
      assert.equal(headers.get('X-WORLDIFACT-Job'), model.receipt.ticket); assert.equal(headers.get('Range'), null)
      return new Response(data, { headers: { 'Content-Length': String(file.bytes) } })
    }, THUMBNAIL_MAX_BYTES)
    assert.deepEqual(paths, [`/api/studio/jobs/${model.id}/artifacts/${selectedId}`])
    assert.deepEqual(new Uint8Array(await blob.arrayBuffer()), data)
    const changed = data.slice(); changed[20] ^= 1
    await assert.rejects(readStudioLibraryModel('owner-a', model, new AbortController().signal, async () => new Response(changed), THUMBNAIL_MAX_BYTES), /hash/)
  }
})

test('imported thumbnail admission verifies metadata, account and cancellation before fetching', async () => {
  let calls = 0
  const fetcher: typeof fetch = async () => { calls++; return new Response('must not be requested') }
  for (const preview of ['textured', 'downsampled-2k'] as const) {
    const badHash = importedThumbnail(preview); badHash.file.sha256 = 'invalid'
    const badName = importedThumbnail(preview); badName.file.name = '../private.glb'
    const missingOriginal = importedThumbnail(preview)
    missingOriginal.model.imported!.artifacts = missingOriginal.model.imported!.artifacts.filter(file => file.id !== 'original')
    for (const { model } of [badHash, badName, missingOriginal])
      await assert.rejects(readStudioLibraryModel('owner-a', model, new AbortController().signal, fetcher, THUMBNAIL_MAX_BYTES), /provenance/)
  }
  const { model } = importedThumbnail('untextured-geometry')
  await assert.rejects(readStudioLibraryModel('', model, new AbortController().signal, fetcher, THUMBNAIL_MAX_BYTES), /Sign in/)
  const controller = new AbortController(), reason = new DOMException('Owner cancelled thumbnail', 'AbortError')
  controller.abort(reason)
  await assert.rejects(readStudioLibraryModel('owner-a', model, controller.signal, fetcher, THUMBNAIL_MAX_BYTES), error => error === reason)
  assert.equal(calls, 0)
})

test('selected colored previews retain bounded immutable range reads and whole-file hash verification', async () => {
  const { model, file, data } = importedThumbnail('downsampled-2k', 4 * 1024 * 1024 + 24)
  const ranges: string[] = []
  const blob = await readStudioLibraryModel('owner-a', model, new AbortController().signal, async (path, init) => {
    assert.equal(path, `/api/studio/jobs/${model.id}/artifacts/preview-2k`)
    const headers = new Headers(init?.headers), range = headers.get('Range')!
    ranges.push(range); assert.equal(headers.get('If-Match'), `"${file.sha256}"`)
    const match = /^bytes=(\d+)-(\d+)$/.exec(range)!
    const start = Number(match[1]), end = Number(match[2])
    return new Response(data.slice(start, end + 1), { status: 206,
      headers: { 'Content-Range': `bytes ${start}-${end}/${data.length}`, ETag: `"${file.sha256}"` } })
  })
  assert.deepEqual(ranges, ['bytes=0-4194303', 'bytes=4194304-4194327'])
  assert.equal(createHash('sha256').update(new Uint8Array(await blob.arrayBuffer())).digest('hex'), file.sha256)
})
