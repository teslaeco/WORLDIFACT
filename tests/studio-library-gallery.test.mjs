import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { createRequire } from 'node:module'
import { runInNewContext } from 'node:vm'
import { setImmediate as tick } from 'node:timers/promises'
import ts from 'typescript'
import React from 'react'
import * as archive from '../src/lib/studioArchive.ts'
import * as library from '../src/lib/studioLibrary.ts'
import * as glb from '../src/lib/glb.ts'
import * as view from '../src/lib/studioView.ts'
import * as protocol from '../src/lib/studioProtocol.ts'
import { archiveStorage, generation } from './studio-archive-helper.mjs'

const id = '5a7c9284-1234-4234-8234-123456789abc'
const otherId = '11111111-1111-4111-8111-111111111111'
const thirdId = '22222222-2222-4222-8222-222222222222'
const pageCursor = `cGFnZQ.${'a'.repeat(64)}`
const model = (jobId = id, prompt = 'Completed MCC on this account') => ({ id: jobId, prompt,
  createdAt: '2026-10-05T10:00:00.000Z', completedAt: '2026-10-05T10:30:00.000Z', review: 'UNREVIEWED', downloadAllowed: true,
  receipt: { id: jobId, createdAt: '2026-10-05T10:00:00.000Z', ticket: `library.${jobId}.1791196200000.${'a'.repeat(64)}.${'b'.repeat(64)}` } })
const page = (models = [], nextCursor = null, accountId = 'owner-a') => Response.json({ accountId, models, nextCursor, hasMore: nextCursor !== null })
const deferred = () => { let resolve, reject; const promise = new Promise((yes, no) => { resolve = yes; reject = no }); return { promise, resolve, reject } }
const text = node => node == null || typeof node === 'boolean' ? '' : Array.isArray(node) ? node.map(text).join('') : React.isValidElement(node) ? text(node.props.children) : String(node)
const nodes = tree => { const result = []; const walk = node => { if (Array.isArray(node)) node.forEach(walk); else if (React.isValidElement(node)) { result.push(node); walk(node.props.children) } }; walk(tree); return result }
function fixtureGLB(label = 'trusted cloud bytes') {
  const json = JSON.stringify({ asset: { version: '2.0', generator: label }, accessors: [{ count: 3 }], meshes: [{ primitives: [{ attributes: { POSITION: 0 } }] }], nodes: [{ mesh: 0 }] })
  const data = new TextEncoder().encode(json.padEnd(Math.ceil(json.length / 4) * 4, ' ')), buffer = new ArrayBuffer(20 + data.length), view = new DataView(buffer)
  ;[0x46546c67, 2, buffer.byteLength, data.length, 0x4e4f534a].forEach((value, i) => view.setUint32(i * 4, value, true))
  new Uint8Array(buffer, 20).set(data)
  return new Blob([buffer], { type: 'model/gltf-binary' })
}
function local(jobId = otherId, prompt = 'Older MCC saved locally', source) {
  return { id: jobId, prompt, savedAt: '2026-10-02T10:00:00.000Z', byteLength: 200, sha256: 'original-hash', review: 'UNREVIEWED', ...(source === 'blueprint' ? { source, generation: generation() } : {}) }
}

// Actual component hooks/events with the real library transport/parser and real
// archive reads. HTTP, React scheduling and object URLs are deterministic adapters;
// this does not claim browser, WebGL or physical mobile verification.
async function harness({ locals = [], owner = 'owner-a', loading = false, requestedModelId = '', compact = false, fullPage = false, io, localBlob, refreshSession } = {}) {
  const storage = archiveStorage(), slots = [], effects = [], calls = [], localReads = [], urls = new Map(), revoked = [], downloads = [], downloadWaiters = [], timers = [], focusEvents = []
  const archived = locals.map(entry => ({ ...entry }))
  for (const entry of archived) { storage.stores.get('metadata').set(entry.id, entry); storage.stores.get('models').set(entry.id, fixtureGLB(entry.prompt)) }
  const originalFiles = new Map(storage.stores.get('models'))
  const failedReceipt = JSON.stringify({ receipt: { id: '44c03fa4-1234-4234-8234-123456789abc' }, rejection: 'Old failed receipt', prompt: 'Older failed model' })
  const localState = new Map([['worldifact-studio-current-v1', failedReceipt]])
  globalThis.window.localStorage = { getItem() { throw new Error('Gallery must not consult the old current receipt') }, setItem() { throw new Error('Gallery must not mutate local receipts') }, removeItem() { throw new Error('Gallery must not clear local receipts') } }
  let cursor = 0, dirty = true, tree, closed = false, serial = 0, mountEpoch = 0, galleryMounted = false
  let sessionRefreshes = 0
  // Failed-auth fixtures remain revoked unless they explicitly verify renewal.
  const refresh = async () => { sessionRefreshes++; return refreshSession ? refreshSession() : null }
  const react = { ...React,
    useState(initial) { const index = cursor++, epoch = mountEpoch; if (!slots[index]) slots[index] = { value: typeof initial === 'function' ? initial() : initial }; return [slots[index].value, action => { if (closed || epoch !== mountEpoch) return; const next = typeof action === 'function' ? action(slots[index].value) : action; if (!Object.is(next, slots[index].value)) { slots[index].value = next; dirty = true } }] },
    useRef(initial) { const index = cursor++; if (!slots[index]) slots[index] = { ref: { current: initial } }; return slots[index].ref },
    useMemo(create, deps) { const index = cursor++, prior = slots[index]; if (!prior || deps.some((value, i) => !Object.is(value, prior.deps?.[i]))) slots[index] = { value: create(), deps }; return slots[index].value },
    useCallback(fn, deps) { return react.useMemo(() => fn, deps) },
    useEffect(fn, deps) { const index = cursor++, prior = slots[index]; if (!prior || !deps || deps.some((value, i) => !Object.is(value, prior.deps?.[i]))) { const next = { deps, cleanup: prior?.cleanup }; slots[index] = next; effects.push(() => { next.cleanup?.(); next.cleanup = fn() }) } },
  }
  const fetcher = async (path, init = {}) => {
    calls.push({ path, method: init.method || 'GET', headers: new Headers(init.headers), signal: init.signal, owner, init })
    assert.equal(init.method, 'GET', 'Gallery cannot invoke generation, recovery, settlement or financial POSTs')
    assert.equal(init.credentials, 'same-origin'); assert.equal(init.cache, 'no-store'); assert.equal(init.redirect, 'error')
    assert.match(path, /^\/api\/studio\/(?:library(?:\?cursor=[A-Za-z0-9_.%-]+|\/[a-f0-9-]{36})?|jobs\/[a-f0-9-]{36}\/(?:model|exports\/(?:fbx|blend|pbr)|artifacts\/(?:geometry|manifest|source|original|preview-2k|texture-[a-f0-9]{64})))$/)
    if (io) return io(path, init, owner)
    if (path === '/api/studio/library') return page([model()])
    if (path === `/api/studio/library/${id}`) return Response.json({ accountId: 'owner-a', model: model() })
    return new Response(fixtureGLB())
  }
  const preview = props => React.createElement('preview', props)
  const modules = {
    react, 'react-router-dom': { Link: 'a' }, './OracleModelPreview': preview, './StudioModelThumbnail': 'thumbnail', './StudioTextureDraft': 'texture-draft',
    '../lib/account': { useAccount: () => ({ user: owner ? { id: owner } : null, loading, refresh }) },
    '../lib/studioArchive': { ...archive, readStudioModel: async key => { localReads.push(key); return localBlob ? localBlob(key) : archive.readStudioModel(key) } },
    '../lib/studioLibrary': { ...library,
      listStudioLibrary: (accountId, next, signal) => library.listStudioLibrary(accountId, next, signal, fetcher),
      getStudioLibraryModel: (accountId, key, signal) => library.getStudioLibraryModel(accountId, key, signal, fetcher),
      readStudioLibraryModel: (accountId, entry, signal, _browser, _maximum, onProgress) => library.readStudioLibraryModel(accountId, entry, signal, fetcher, protocol.STUDIO_MODEL_LIMIT, onProgress),
      readStudioLibraryExport: (accountId, entry, format, signal) => library.readStudioLibraryExport(accountId, entry, format, signal, fetcher),
      readStudioLibraryArtifact: (accountId, entry, artifactId, signal, _browser, onProgress) => library.readStudioLibraryArtifact(accountId, entry, artifactId, signal, fetcher, onProgress),
    }, '../lib/glb': glb, '../lib/studioView': view, '../lib/studioProtocol': protocol,
  }
  const globals = { Blob, Error, AbortController, AbortSignal, console,
    window: Object.assign(globalThis.window, { setTimeout: (fn, delay) => { timers.push({ fn, delay }); return timers.length } }),
    URL: { createObjectURL(blob) { const key = `blob:fixture-${++serial}`; urls.set(key, blob); return key }, revokeObjectURL(key) { revoked.push(key); urls.delete(key) } },
    document: { createElement: () => { const anchor = { click: () => {
      downloads.push({ url: anchor.href, name: anchor.download })
      for (const waiter of downloadWaiters) if (downloads.length >= waiter.count) waiter.resolve(downloads[waiter.count - 1])
    } }; return anchor } },
  }
  const sourceUrl = new URL('../src/components/StudioGallery.tsx', import.meta.url), module = { exports: {} }, require = createRequire(sourceUrl)
  const source = await readFile(sourceUrl, 'utf8'), code = ts.transpileModule(source, { fileName: sourceUrl.pathname, compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, target: ts.ScriptTarget.ES2022 } }).outputText
  runInNewContext(code, { ...globals, module, exports: module.exports, require(key) { return modules[key] || (key.endsWith('.css') ? {} : require(key)) } })
  const Component = module.exports.default
  let Page = null
  if (fullPage) {
    const pageUrl = new URL('../src/pages/ModelsPage.tsx', import.meta.url), pageModule = { exports: {} }
    const pageCode = ts.transpileModule(await readFile(pageUrl, 'utf8'), { fileName: pageUrl.pathname, compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, target: ts.ScriptTarget.ES2022 } }).outputText
    runInNewContext(pageCode, { ...globals, module: pageModule, exports: pageModule.exports, require(key) {
      if (key === '../components/StudioGallery') return Component
      if (key === 'react-router-dom') return { Link: 'a', useSearchParams: () => [new URLSearchParams(requestedModelId ? { model: requestedModelId } : {})] }
      return modules[key] || require(key)
    } })
    Page = pageModule.exports.default
  }
  const render = () => {
    dirty = false; cursor = 0
    const pageTree = Page?.(), child = Page ? nodes(pageTree).find(node => node.type === Component) : null
    if (Page && !child) {
      if (galleryMounted) {
        galleryMounted = false; mountEpoch++
        for (const slot of slots) slot?.cleanup?.()
        slots.length = 0; effects.length = 0
      }
      tree = pageTree
      return
    }
    galleryMounted = true
    const galleryTree = Component(child ? child.props : { requestedModelId, compact })
    const replaceGallery = node => node === child ? galleryTree : Array.isArray(node) ? node.map(replaceGallery)
      : React.isValidElement(node) ? React.cloneElement(node, undefined, replaceGallery(node.props.children)) : node
    tree = Page ? replaceGallery(pageTree) : galleryTree
    for (const node of nodes(tree)) if (node.props.ref) node.props.ref.current = {
      focus(options) { focusEvents.push({ target: 'preview', action: 'focus', options }) },
      scrollIntoView(options) { focusEvents.push({ target: 'preview', action: 'scroll', options }) },
    }
  }
  const settle = async () => { for (let i = 0; i < 16; i++) { if (dirty) render(); while (effects.length) effects.shift()(); await tick() } }
  // WebCrypto completion runs outside the React/microtask adapter. A fixed
  // number of event-loop turns cannot prove a file was saved under CI load.
  const waitForDownload = async count => {
    if (downloads.length >= count) return downloads[count - 1]
    const done = deferred(), waiter = { count, resolve: done.resolve }
    downloadWaiters.push(waiter)
    const timeout = setTimeout(() => done.reject(new Error(`Download ${count} did not complete`)), 10000)
    try { return await done.promise }
    finally { clearTimeout(timeout); downloadWaiters.splice(downloadWaiters.indexOf(waiter), 1) }
  }
  const waitForPreview = async () => {
    const deadline = Date.now() + 10000
    while (Date.now() < deadline) {
      await settle()
      const selected = nodes(tree).find(node => node.type === preview)
      if (selected) return selected
      await new Promise(resolve => setTimeout(resolve, 10))
    }
    throw new Error('Verified preview did not become ready: ' + text(tree))
  }
  const articles = () => nodes(tree).filter(node => node.type === 'article')
  const button = (label, article) => { const found = nodes(article || tree).find(node => node.type === 'button' && text(node) === label); assert.ok(found, `Missing ${label}`); return found }
  await settle()
  return { calls, localReads, urls, revoked, downloads, focusEvents, localState, failedReceipt, storage, originalFiles, settle, waitForDownload, waitForPreview, text: () => text(tree), articles,
    sessionRefreshes: () => sessionRefreshes,
    preview: () => nodes(tree).find(node => node.type === preview),
    viewportClass: () => nodes(tree).find(node => node.type === 'div' && String(node.props.className ?? '').startsWith('studio-gallery-preview'))?.props.className,
    textureDraftNodes: () => nodes(tree).filter(node => node.type === 'texture-draft'),
    button, click(label, article) { button(label, article).props.onClick({ currentTarget: { focus() { focusEvents.push({ target: label, action: 'focus' }) } } }); return settle() },
    async account(nextOwner, nextLoading = false) { owner = nextOwner; loading = nextLoading; dirty = true; render(); const beforeEffects = text(tree), hadPreview = !!nodes(tree).find(node => node.type === preview); await settle(); return { beforeEffects, hadPreview } },
    async target(value) { requestedModelId = value; dirty = true; await settle() },
    async event() { globals.window.dispatchEvent(new CustomEvent(archive.STUDIO_ARCHIVE_EVENT, { detail: { id: 'fixture' } })); await settle() },
    close() { closed = true; for (const slot of slots) slot?.cleanup?.(); storage.close() },
  }
}


test('the colored GLB viewer starts compact, expands in-place and never re-downloads to resize', async () => {
  const h = await harness({ locals: [local()] })
  try {
    await h.click('Preview 3D', h.articles()[0])
    const initial = await h.waitForPreview()
    const calls = h.calls.length, url = initial.props.url
    assert.match(h.viewportClass(), /studio-gallery-preview-mini/)
    assert.equal(h.textureDraftNodes().length, 1, 'only an owned account model gets a texture draft')
    assert.equal(h.textureDraftNodes()[0].props.modelId, id)
    assert.equal(h.textureDraftNodes()[0].props.ownerId, 'owner-a')
    await h.click('Expand 3D preview')
    assert.doesNotMatch(h.viewportClass(), /studio-gallery-preview-mini/)
    assert.equal(h.preview()?.props.url, url)
    assert.equal(h.calls.length, calls, 'resizing cannot trigger any network call')
    assert.equal(h.revoked.includes(url), false)
    await h.click('Small 3D preview')
    assert.match(h.viewportClass(), /studio-gallery-preview-mini/)
    assert.equal(h.preview()?.props.url, url)
    assert.equal(h.calls.length, calls)
    await h.click('Preview 3D', h.articles()[1])
    await h.waitForPreview()
    assert.equal(h.textureDraftNodes().length, 0, 'device-only copies cannot use an account edit panel')
  } finally { h.close() }
})

const artifacts = h => h.calls.filter(call => call.path.endsWith('/model'))

test('fresh browser lists completed account models independently of an old failed receipt and fetches only the selected GLB', async () => {
  const h = await harness()
  try {
    assert.equal(h.articles().length, 1); assert.match(h.text(), /Completed MCC on this account/)
    assert.match(h.text(), /Account model · Studio · UNREVIEWED/)
    assert.equal(artifacts(h).length, 0); assert.equal(h.localReads.length, 0)
    assert.equal(h.localState.get('worldifact-studio-current-v1'), h.failedReceipt)
    await h.click('Preview 3D', h.articles()[0])
    assert.equal(artifacts(h).length, 1); assert.equal(h.localReads.length, 0); assert.ok(h.preview())
    assert.equal(artifacts(h)[0].headers.get('X-WORLDIFACT-Job'), model().receipt.ticket)
    assert.equal(h.storage.stores.get('models').size, 0, 'Preview must not silently save an unscoped device file')
    assert.equal(h.localState.get('worldifact-studio-current-v1'), h.failedReceipt)
    await h.click('Download GLB', h.articles()[0])
    assert.equal(h.downloads.length, 1); assert.match(h.downloads[0].name, /\.glb$/)
    assert.deepEqual(await h.urls.get(h.downloads[0].url).arrayBuffer(), await fixtureGLB().arrayBuffer())
  } finally { h.close() }
})

test('account gallery names the actual stored Studio provider and mode without guessing legacy provenance', async () => {
  const execution = { revision: 'studio-execution-v1', model: 'sol', mode: 'standard' }
  const h = await harness({ io: path => {
    if (path === '/api/studio/library') return page([{ ...model(id, 'Sol test model'), studioExecution: execution }, model(otherId, 'Legacy model')])
    if (path === `/api/studio/library/${id}`) return Response.json({ accountId: 'owner-a', model: { ...model(id, 'Sol test model'), studioExecution: execution } })
    return new Response(fixtureGLB())
  } })
  try {
    const visible = h.text()
    assert.match(visible, /Selected: GPT-6\.1 Sol · Slow \/ Quality · Oracle receipt not verified/)
    assert.match(visible, /Legacy model · original AI provider not recorded/)
    assert.equal(artifacts(h).length, 0)
  } finally { h.close() }
})

test('gallery separates Oracle-confirmed provider from selected model and rejects mismatched evidence', async () => {
  const execution = { revision: 'studio-execution-v1', model: 'sol', mode: 'standard' }
  const providerEvidence = { revision: 'studio-provider-evidence-v1', model: 'gpt-6.1-sol',
    mode: 'standard', source: 'oracle-terminal-budget' }
  const verified = { ...model(id, 'Provider attested model'), studioExecution: execution, providerEvidence }
  const h = await harness({ io: path => path === '/api/studio/library' ? page([verified]) :
    path === `/api/studio/library/${id}` ? Response.json({ accountId: 'owner-a', model: verified }) :
    new Response(fixtureGLB()) })
  try {
    assert.match(h.text(), /Oracle-confirmed: GPT-6\.1 Sol · Slow \/ Quality/)
    assert.doesNotMatch(h.text(), /Selected: GPT-6\.1 Sol/)
  } finally { h.close() }
  const bad = { ...verified, providerEvidence: { ...providerEvidence, model: 'gpt-6-luna' } }
  const wrong = await harness({ io: path => path === '/api/studio/library' ? page([bad]) :
    new Response(fixtureGLB()) })
  try {
    assert.match(wrong.text(), /Oracle provider evidence does not match this model/)
    assert.equal(wrong.articles().length, 0)
  } finally { wrong.close() }
})

test('first library page surfaces a newly completed account model beyond the initial UUID page', async () => {
  const recent = { ...model(thirdId, 'Newest Luna model saved on account'),
    studioExecution: { revision: 'studio-execution-v1', model: 'luna', mode: 'standard' } }
  const h = await harness({ io: path => {
    if (path === '/api/studio/library') return Response.json({
      accountId: 'owner-a', models: [], recentModels: [recent], nextCursor: pageCursor, hasMore: true,
    })
    if (path === `/api/studio/library/${thirdId}`) return Response.json({ accountId: 'owner-a', model: recent })
    return new Response(fixtureGLB())
  } })
  try {
    assert.equal(h.articles().length, 1)
    assert.match(h.text(), /Newest Luna model saved on account/)
    assert.match(h.text(), /Selected: GPT-6 Luna · Slow \/ Quality · Oracle receipt not verified/)
    assert.equal(artifacts(h).length, 0, 'Listing metadata must not download GLB or start generation')
  } finally { h.close() }
})

test('all older local MCC and SOL records survive account listing, same-ID conflicts and cloud failure', async () => {
  let fail = false
  const originals = [local(id, 'Untrusted device copy with cloud ID'), local(otherId), local('blueprint:local-sol', 'Older SOL', 'blueprint')]
  const h = await harness({ locals: originals, io: path => path === '/api/studio/library' ? fail ? Response.json({ error: 'Cloud list is temporarily unavailable' }, { status: 503 }) : page([model()]) : path === `/api/studio/library/${id}` ? Response.json({ accountId: 'owner-a', model: model() }) : new Response(fixtureGLB()) })
  try {
    assert.equal(h.articles().length, 4); assert.match(h.text(), /Older SOL/); assert.match(h.text(), /ownership is unverified/)
    await h.click('Preview 3D', h.articles()[0])
    assert.equal(h.localReads.length, 0, 'Matching local ID must not supply the authenticated account model')
    assert.equal(artifacts(h).length, 1)
    await h.click('Preview 3D', h.articles().find(article => text(article).includes('Untrusted device copy')))
    assert.deepEqual(h.localReads, [id]); assert.equal(artifacts(h).length, 1)
    fail = true; await h.click('Refresh')
    assert.match(h.text(), /Cloud list is temporarily unavailable/); assert.equal(h.articles().length, 4)
    assert.deepEqual([...h.storage.stores.get('metadata').values()], originals)
    for (const [key, blob] of h.originalFiles) assert.deepEqual(await h.storage.stores.get('models').get(key).arrayBuffer(), await blob.arrayBuffer())
    assert.equal(h.storage.events.length, 0)
  } finally { h.close() }
})

test('metadata pagination is explicit, continues empty pages and deduplicates only account job IDs', async () => {
  let pageCalls = 0
  const secondCursor = `c2Vjb25k.${'b'.repeat(64)}`
  const h = await harness({ locals: [local(otherId, 'Same title')], io: path => {
    assert.ok(!path.endsWith('/model'))
    pageCalls++
    if (path === '/api/studio/library') return page([model(id, 'Same title')], pageCursor)
    if (path.includes(encodeURIComponent(pageCursor))) return page([], secondCursor)
    return page([model(id, 'Same title'), model(otherId, 'Same title')])
  } })
  try {
    assert.equal(pageCalls, 1); assert.equal(h.articles().length, 2)
    await h.click('Load more account models'); assert.equal(pageCalls, 2); assert.equal(h.articles().length, 2)
    await h.click('Load more account models'); assert.equal(pageCalls, 3); assert.equal(h.articles().length, 3)
    assert.equal(h.articles().filter(article => text(article).includes('Account model')).length, 2)
    assert.equal(artifacts(h).length, 0)
  } finally { h.close() }
})

test('authenticated deep link finds its completed model outside the first page, without trusting URL ownership or autofetching bytes', async () => {
  const h = await harness({ requestedModelId: id, io: path => path === `/api/studio/library/${id}` ? Response.json({ accountId: 'owner-a', model: model() }) : page([model(otherId, 'Another completed model')], pageCursor) })
  try {
    assert.equal(h.articles().length, 2); assert.equal(h.articles()[0].props['aria-label'], 'Requested account model')
    assert.match(text(h.articles()[0]), /Completed MCC/); assert.equal(artifacts(h).length, 0)
    assert.equal(h.calls.filter(call => call.path === `/api/studio/library/${id}`).length, 1)
  } finally { h.close() }
  const invalid = await harness({ requestedModelId: '../../private?target=https://evil.test' })
  try { assert.match(invalid.text(), /model link is invalid/); assert.equal(invalid.calls.length, 1); assert.equal(artifacts(invalid).length, 0) }
  finally { invalid.close() }
})

test('expired library receipt refreshes once via owned metadata GET and never invokes recovery or paid endpoints', async () => {
  let opens = 0, refreshed = 0
  const fresh = model(); fresh.receipt.ticket = fresh.receipt.ticket.replace(/b{64}$/, 'c'.repeat(64))
  const h = await harness({ io: (path, init) => {
    if (path === '/api/studio/library') return page([model()])
    if (path === `/api/studio/library/${id}`) { refreshed++; return Response.json({ accountId: 'owner-a', model: fresh }) }
    if (opens++ === 0) return Response.json({ error: 'This library download receipt expired. Refresh this saved model.', code: 'STUDIO_LIBRARY_RECEIPT_EXPIRED' }, { status: 401 })
    assert.equal(new Headers(init.headers).get('X-WORLDIFACT-Job'), fresh.receipt.ticket)
    return new Response(fixtureGLB())
  } })
  try { await h.click('Preview 3D', h.articles()[0]); assert.ok(h.preview()); assert.equal(opens, 2); assert.equal(refreshed, 2); assert.ok(h.calls.every(call => call.method === 'GET')) }
  finally { h.close() }
})

test('missing artifact, lost membership and unrelated authentication failures stay truthful without local substitution or retries', async () => {
  for (const [status, message] of [[404, 'This completed model file is unavailable'], [403, 'This saved model requires eligible account access to download.'], [401, 'Sign in to access your account models.']]) {
    const h = await harness({ locals: [local(id)], io: path => path === '/api/studio/library' ? page([model()]) : path === `/api/studio/library/${id}` ? Response.json({ accountId: 'owner-a', model: model() }) : Response.json({ error: message }, { status }) })
    try {
      await h.click('Preview 3D', h.articles()[0]); assert.ok(h.text().includes(message)); assert.equal(artifacts(h).length, 1)
      assert.equal(h.calls.length, 3); assert.equal(h.localReads.length, 0); assert.equal(h.preview(), undefined); assert.equal(h.downloads.length, 0)
      assert.equal(h.storage.stores.get('models').size, 1)
    } finally { h.close() }
  }
})

test('account switch immediately hides private metadata and previews before effects; compact mounts handle logout too', async () => {
  const h = await harness({ compact: true, io: (path, init, owner) => path === '/api/studio/library' ? page([model(owner === 'owner-a' ? id : otherId, `${owner} private model`)], null, owner) : path.startsWith('/api/studio/library/') ? Response.json({ accountId: owner, model: model(owner === 'owner-a' ? id : otherId, `${owner} private model`) }) : new Response(fixtureGLB()) })
  try {
    await h.click('Preview 3D', h.articles()[0]); assert.ok(h.preview())
    const switched = await h.account('owner-b')
    assert.doesNotMatch(switched.beforeEffects, /owner-a private/); assert.equal(switched.hadPreview, false)
    assert.match(h.text(), /owner-b private/); assert.equal(h.urls.size, 0); assert.equal(h.revoked.length, 1)
    await h.click('Preview 3D', h.articles()[0]); assert.ok(h.preview())
    const out = await h.account(null)
    assert.doesNotMatch(out.beforeEffects, /owner-b private/); assert.equal(out.hadPreview, false)
    assert.equal(h.urls.size, 0); assert.equal(h.articles().length, 0)
    const before = h.calls.length; await h.event(); assert.equal(h.calls.length, before)
  } finally { h.close() }
})

test('late list and target metadata from an old account cannot populate the next account', async () => {
  const oldList = deferred(), oldTarget = deferred()
  const h = await harness({ requestedModelId: id, io: (path, init, owner) => {
    if (owner === 'owner-a') return path === '/api/studio/library' ? oldList.promise : oldTarget.promise
    return path === '/api/studio/library' ? page([model(otherId, 'Account B model')], null, owner) : Response.json({ error: 'This saved model was not found on your account.' }, { status: 404 })
  } })
  try {
    await h.account('owner-b'); assert.ok(h.calls.filter(call => call.owner === 'owner-a').every(call => call.signal.aborted))
    oldList.resolve(page([model(id, 'Account A private record')])); oldTarget.resolve(Response.json({ accountId: 'owner-a', model: model(id, 'Account A private record') })); await h.settle()
    assert.doesNotMatch(h.text(), /Account A private/); assert.match(h.text(), /Account B model/); assert.equal(artifacts(h).length, 0)
  } finally { h.close() }
})

test('logout and account changes during download, body reads or receipt refresh abort old work without previews or saves', async () => {
  for (const phase of ['detail', 'artifact', 'body', 'receipt']) {
    const pending = deferred()
    let detailReads = 0
    const h = await harness({ io: (path, init, owner) => {
      if (path === '/api/studio/library') return page(owner === 'owner-a' ? [model()] : [model(otherId, 'B model')], null, owner)
      if (path === `/api/studio/library/${id}`) return phase === 'detail' || (phase === 'receipt' && detailReads++ > 0) ? pending.promise : Response.json({ accountId: owner, model: model() })
      if (phase === 'receipt') return Response.json({ error: 'Expired', code: 'STUDIO_LIBRARY_RECEIPT_EXPIRED' }, { status: 401 })
      if (phase === 'body') return new Response(new ReadableStream({ async start(controller) { await pending.promise; controller.enqueue(new Uint8Array(await fixtureGLB().arrayBuffer())); controller.close() } }))
      return pending.promise
    } })
    try {
      await h.click('Download GLB', h.articles()[0]); await h.account(null)
      assert.ok(h.calls.filter(call => call.path !== '/api/studio/library').every(call => call.signal.aborted))
      if (phase === 'artifact') pending.resolve(new Response(fixtureGLB()))
      else if (phase === 'receipt' || phase === 'detail') pending.resolve(Response.json({ accountId: 'owner-a', model: model() }))
      else pending.resolve()
      await h.settle()
      assert.equal(h.downloads.length, 0); assert.equal(h.urls.size, 0); assert.equal(h.storage.stores.get('models').size, 0)
      assert.equal(artifacts(h).length, phase === 'detail' ? 0 : 1)
    } finally { h.close() }
  }
})

test('an old local arrayBuffer completion cannot open after logout or clear a newer account operation', async () => {
  const localBytes = deferred(), nextFile = deferred()
  const h = await harness({ locals: [local()], localBlob: async () => ({ size: 200, arrayBuffer: () => localBytes.promise }), io: (path, init, owner) => {
    if (path === '/api/studio/library') return page([model(owner === 'owner-a' ? id : thirdId, `${owner} model`)], null, owner)
    if (path.startsWith('/api/studio/library/')) return Response.json({ accountId: owner, model: model(owner === 'owner-a' ? id : thirdId, `${owner} model`) })
    return nextFile.promise
  } })
  try {
    await h.click('Preview 3D', h.articles().find(article => text(article).includes('Device copy')))
    await h.account('owner-b')
    await h.click('Preview 3D', h.articles()[0])
    localBytes.resolve(await fixtureGLB().arrayBuffer()); await h.settle()
    assert.equal(h.preview(), undefined); assert.ok(h.button('Opening…').props.disabled, 'Old finally must not unlock the new request')
    nextFile.resolve(new Response(fixtureGLB())); await h.settle()
    assert.ok(h.preview()); assert.match(h.preview().props.label, /owner-b/)
  } finally { h.close() }
})

test('malformed metadata, receipts, cursors and IDs cannot trigger arbitrary artifact URLs', async () => {
  const signal = new AbortController().signal, calls = []
  const fetcher = async (path, init) => { calls.push({ path, init }); return page() }
  await assert.rejects(library.getStudioLibraryModel('owner-a', '../secrets', signal, fetcher), /invalid/)
  await assert.rejects(library.listStudioLibrary('owner-a', 'https://evil.test/path', signal, fetcher), /invalid/)
  await assert.rejects(library.readStudioLibraryModel('owner-a', { ...model(), id: '../secrets' }, signal, fetcher), /verified/)
  const wrong = model(); wrong.receipt.id = otherId
  await assert.rejects(library.readStudioLibraryModel('owner-a', wrong, signal, fetcher), /verified/)
  const legacy = model(); legacy.receipt.ticket = legacy.receipt.ticket.replace('library.', '')
  await assert.rejects(library.readStudioLibraryModel('owner-a', legacy, signal, fetcher), /verified/)
  assert.equal(calls.length, 0)
  await assert.rejects(library.listStudioLibrary('owner-a', null, signal, async () => page(Array.from({ length: 65 }, () => model()))), /verified/)
  await assert.rejects(library.listStudioLibrary('owner-a', pageCursor, signal, async () => page([], pageCursor)), /verified/)
  await assert.rejects(library.getStudioLibraryModel('owner-a', id, signal, async () => Response.json({ accountId: 'owner-a', model: model(otherId) })), /different model/)
  let attempts = 0, refreshes = 0
  await assert.rejects(library.readStudioLibraryModel('owner-a', model(), signal, async path => {
    if (path === `/api/studio/library/${id}`) { refreshes++; return Response.json({ accountId: 'owner-a', model: model() }) }
    attempts++
    return Response.json({ error: 'Receipt remains expired', code: 'STUDIO_LIBRARY_RECEIPT_EXPIRED' }, { status: 401 })
  }), /Receipt remains expired/)
  assert.equal(attempts, 2); assert.equal(refreshes, 1)
})

test('verified response ownership must match current context despite cross-tab cookie changes', async () => {
  for (const phase of ['list', 'target', 'detail', 'receipt']) {
    let detailReads = 0
    const h = await harness({ requestedModelId: phase === 'target' ? id : '', io: path => {
      if (path === '/api/studio/library') return phase === 'list' ? page([model(id, 'Account B private model')], null, 'owner-b') : page(['receipt', 'detail'].includes(phase) ? [model()] : [])
      if (path === `/api/studio/library/${id}`) return phase === 'receipt' && detailReads++ === 0 ? Response.json({ accountId: 'owner-a', model: model() }) : Response.json({ accountId: 'owner-b', model: model(id, 'Account B private model') })
      return Response.json({ error: 'Expired', code: 'STUDIO_LIBRARY_RECEIPT_EXPIRED' }, { status: 401 })
    } })
    try {
      if (['receipt', 'detail'].includes(phase)) await h.click('Preview 3D', h.articles()[0])
      assert.doesNotMatch(h.text(), /Account B private/); assert.match(h.text(), /signed-in account changed/)
      assert.equal(h.preview(), undefined); assert.equal(h.downloads.length, 0)
      assert.equal(artifacts(h).length, phase === 'receipt' ? 1 : 0)
    } finally { h.close() }
  }
})

test('same-account refresh retains the preview and one deduplicated target/page row', async () => {
  const h = await harness({ requestedModelId: id })
  try {
    assert.equal(h.articles().length, 1); assert.equal(h.calls.length, 2)
    await h.click('Preview 3D', h.articles()[0]); assert.ok(h.preview())
    const previewUrl = h.preview().props.url, requests = h.calls.length
    const loading = await h.account('owner-a', true)
    assert.match(loading.beforeEffects, /Completed MCC on this account/); assert.equal(loading.hadPreview, true)
    assert.equal(h.articles().length, 1); assert.equal(h.preview().props.url, previewUrl)
    await h.account('owner-a', false)
    assert.equal(h.articles().length, 1); assert.equal(h.preview().props.url, previewUrl)
    assert.equal(h.revoked.length, 0); assert.equal(h.calls.length, requests)
  } finally { h.close() }
})

test('full models page keeps initial session checking and signed-out access gated', async () => {
  const h = await harness({ fullPage: true, owner: null, loading: true })
  try {
    assert.match(h.text(), /Checking your account/); assert.equal(h.calls.length, 0)
    assert.equal(h.articles().length, 0)
    await h.account(null, false)
    assert.match(h.text(), /Sign in to open the model gallery/); assert.equal(h.calls.length, 0)
    await h.account('owner-a')
    assert.equal(h.articles().length, 1)
    await h.account(null, true)
    assert.match(h.text(), /Checking your account/); assert.equal(h.articles().length, 0)
    assert.doesNotMatch(h.text(), /Completed MCC on this account/)
  } finally { h.close() }
})

test('same-owner renewal restores older deep-link metadata once without restoring a revoked preview or download', async () => {
  const renewal = deferred()
  let rejectFile = false, lists = 0, files = 0
  const h = await harness({ requestedModelId: id, refreshSession: () => renewal.promise, io: path => {
    if (path === '/api/studio/library') { lists++; return page([]) }
    if (path === `/api/studio/library/${id}`) return Response.json({ accountId: 'owner-a', model: model() })
    files++
    return rejectFile ? Response.json({ error: 'Sign in again.' }, { status: 401 }) : new Response(fixtureGLB())
  } })
  try {
    await h.click('Preview 3D', h.articles()[0]); const previewUrl = h.preview().props.url
    rejectFile = true
    await h.click('Download GLB', h.articles()[0])
    assert.equal(h.sessionRefreshes(), 1); assert.equal(lists, 1)
    assert.equal(h.articles().length, 0); assert.equal(h.preview(), undefined)
    assert.ok(h.revoked.includes(previewUrl)); assert.equal(h.downloads.length, 0)
    renewal.resolve({ id: 'owner-a' }); await h.settle()
    assert.equal(lists, 2); assert.equal(h.articles().length, 1)
    assert.equal(h.sessionRefreshes(), 1); assert.equal(files, 2)
    assert.equal(h.preview(), undefined); assert.equal(h.downloads.length, 0)
    assert.doesNotMatch(h.text(), /Sign in again/)
  } finally { h.close() }
})

test('a persistent listing or target 401 stops after one session refresh and one metadata recovery', async () => {
  for (const failureSource of ['listing', 'target']) {
    let lists = 0, refreshes = 0, renewed = false
    const unauthorized = () => Response.json({ error: 'Sign in again.' }, { status: 401 })
    const h = await harness({ requestedModelId: failureSource === 'target' ? id : '', refreshSession: () => {
      assert.equal(++refreshes, 1, 'Persistent authentication failures must not loop')
      renewed = true
      return { id: 'owner-a' }
    }, io: path => {
      if (path === '/api/studio/library') {
        lists++
        return failureSource === 'target' ? page([]) : renewed ? unauthorized() : page([model()])
      }
      if (path === `/api/studio/library/${id}`) return renewed && failureSource === 'target' ? unauthorized() : Response.json({ accountId: 'owner-a', model: model() })
      return unauthorized()
    } })
    try {
      await h.click('Download GLB', h.articles()[0]); await h.settle()
      assert.equal(refreshes, 1); assert.equal(h.sessionRefreshes(), 1); assert.equal(lists, 2)
      assert.equal(h.articles().length, 0); assert.equal(h.preview(), undefined)
      assert.equal(h.downloads.length, 0); assert.match(h.text(), /Sign in again/)
    } finally { h.close() }
  }
})

test('a late renewal cannot reload the revoked owner after logout or an account switch', async () => {
  for (const nextOwner of [null, 'owner-b']) {
    const renewal = deferred()
    const h = await harness({ fullPage: true, refreshSession: () => renewal.promise, io: (path, init, owner) =>
      path === '/api/studio/library' ? page(owner === 'owner-a' ? [model()] : [], null, owner)
        : path === `/api/studio/library/${id}` ? Response.json({ accountId: owner, model: model() })
          : Response.json({ error: 'Sign in again.' }, { status: 401 }) })
    try {
      await h.click('Download GLB', h.articles()[0]); assert.equal(h.sessionRefreshes(), 1)
      await h.account(nextOwner)
      const requests = h.calls.length
      renewal.resolve({ id: 'owner-a' }); await h.settle()
      assert.equal(h.calls.length, requests); assert.equal(h.articles().length, 0)
      assert.equal(h.preview(), undefined); assert.equal(h.downloads.length, 0)
      assert.doesNotMatch(h.text(), /Completed MCC on this account/)
    } finally { h.close() }
  }
})

test('proven cookie ownership change clears prior account rows and preview while preserving every local original', async () => {
  let cookieOwner = 'owner-a'
  const h = await harness({ locals: [local()], io: path => path === '/api/studio/library' ? page([model(id, `${cookieOwner} private model`)], null, cookieOwner) : path === `/api/studio/library/${id}` ? Response.json({ accountId: cookieOwner, model: model(id, `${cookieOwner} private model`) }) : new Response(fixtureGLB()) })
  try {
    await h.click('Preview 3D', h.articles()[0]); assert.ok(h.preview())
    cookieOwner = 'owner-b'; await h.click('Refresh')
    assert.match(h.text(), /signed-in account changed/); assert.equal(h.preview(), undefined)
    assert.doesNotMatch(h.text(), /owner-a private model|owner-b private model/)
    assert.equal(h.articles().length, 1); assert.match(h.text(), /Older MCC saved locally/)
    assert.equal(h.urls.size, 0); assert.equal(h.sessionRefreshes(), 1)
    assert.equal(h.storage.stores.get('models').size, 1)
  } finally { h.close() }
})

test('identity mismatch from a deep link cancels an outstanding old-account list before it can repopulate', async () => {
  const oldList = deferred()
  const h = await harness({ requestedModelId: id, io: path => path === '/api/studio/library' ? oldList.promise : Response.json({ accountId: 'owner-b', model: model(id, 'B private target') }) })
  try {
    assert.match(h.text(), /signed-in account changed/); assert.equal(h.sessionRefreshes(), 1)
    assert.ok(h.calls.find(call => call.path === '/api/studio/library').signal.aborted)
    oldList.resolve(page([model(id, 'Late A private record')])); await h.settle()
    assert.equal(h.articles().length, 0); assert.doesNotMatch(h.text(), /Late A private|B private/)
  } finally { h.close() }
})

test('receipt refresh detecting another account clears a prior preview and aborts the selected download', async () => {
  let expire = false, detailReads = 0
  const h = await harness({ locals: [local()], io: path => {
    if (path === '/api/studio/library') return page([model()])
    if (path === `/api/studio/library/${id}`) return detailReads++ < 2 ? Response.json({ accountId: 'owner-a', model: model() }) : Response.json({ accountId: 'owner-b', model: model(id, 'B private record') })
    return expire ? Response.json({ error: 'Expired', code: 'STUDIO_LIBRARY_RECEIPT_EXPIRED' }, { status: 401 }) : new Response(fixtureGLB())
  } })
  try {
    await h.click('Preview 3D', h.articles()[0]); assert.ok(h.preview()); expire = true
    await h.click('Download GLB', h.articles()[0])
    assert.equal(h.preview(), undefined); assert.equal(h.articles().length, 1); assert.equal(h.downloads.length, 0)
    assert.equal(h.sessionRefreshes(), 1); assert.equal(h.urls.size, 0)
    assert.doesNotMatch(h.text(), /Completed MCC on this account|B private record/)
    assert.ok(h.calls.at(-1).signal.aborted)
  } finally { h.close() }
})


test('only the explicitly opened account model reads worker duration and keeps it separate from legacy and local dates', async () => {
  const completed = { ...model(), generationTiming: { source: 'oracle-worker', durationSeconds: 95.4 } }
  const h = await harness({ locals: [local('blueprint:device', 'Local draft', 'blueprint')], io: path => {
    if (path === '/api/studio/library') return page([model(), model(otherId, 'Legacy account model')])
    if (path === `/api/studio/library/${id}`) return Response.json({ accountId: 'owner-a', model: completed })
    if (path === `/api/studio/library/${otherId}`) return Response.json({ accountId: 'owner-a', model: model(otherId, 'Legacy account model') })
    return new Response(fixtureGLB())
  } })
  try {
    assert.equal(h.calls.length, 1, 'Listing models cannot fan out into timing reads')
    assert.ok(h.articles().every(article => /Recorded worker generation time: Duration unavailable/.test(text(article))))
    await h.click('Preview 3D', h.articles().find(article => text(article).includes('Completed MCC')))
    assert.deepEqual(h.calls.map(call => call.path), ['/api/studio/library', `/api/studio/library/${id}`, `/api/studio/jobs/${id}/model`])
    assert.match(text(h.articles().find(article => text(article).includes('Completed MCC'))), /Recorded worker generation time: 1m 35s/)
    assert.match(text(h.articles().find(article => text(article).includes('Legacy account model'))), /Recorded worker generation time: Duration unavailable/)
    assert.match(text(h.articles().find(article => text(article).includes('Local draft'))), /Recorded worker generation time: Duration unavailable/)
    assert.match(h.text(), /1m 35s · Excludes upload and queue time/)
    assert.doesNotMatch(h.text(), /Recorded worker generation time: 30m/)
    await h.click('Refresh')
    assert.match(text(h.articles().find(article => text(article).includes('Completed MCC'))), /Recorded worker generation time: 1m 35s/)
    assert.equal(h.calls.filter(call => call.path.startsWith('/api/studio/library/')).length, 1)
    await h.click('Preview 3D', h.articles().find(article => text(article).includes('Legacy account model')))
    assert.match(h.text(), /Recorded worker generation time: Duration unavailable · Excludes upload and queue time/)
    assert.equal(h.localReads.length, 0)
    assert.equal(h.storage.events.length, 0)
    assert.equal(h.localState.get('worldifact-studio-current-v1'), h.failedReceipt)
    assert.equal(h.storage.stores.get('models').size, 1)
    assert.ok(h.calls.every(call => call.method === 'GET'))
  } finally { h.close() }
})

test('late selected-model duration is discarded on account change before any artifact read', async () => {
  const detail = deferred()
  const h = await harness({ io: (path, init, owner) => {
    if (path === '/api/studio/library') return page([model(owner === 'owner-a' ? id : otherId, `${owner} model`)], null, owner)
    return detail.promise
  } })
  try {
    await h.click('Preview 3D', h.articles()[0])
    await h.account('owner-b')
    detail.resolve(Response.json({ accountId: 'owner-a', model: { ...model(id, 'owner-a model'), generationTiming: { source: 'oracle-worker', durationSeconds: 999 } } })); await h.settle()
    assert.doesNotMatch(h.text(), /owner-a model|16m 39s/)
    assert.match(h.text(), /owner-b model/)
    assert.equal(artifacts(h).length, 0)
    assert.equal(h.preview(), undefined)
    assert.equal(h.downloads.length, 0)
  } finally { h.close() }
})

test('temporary optional timing failures preserve the valid original receipt and leave duration unavailable', async () => {
  for (const failure of ['network', 'timeout', 429, 500, 503, 504]) {
    const h = await harness({ io: (path, init) => {
      if (path === '/api/studio/library') return page([model()])
      if (path === `/api/studio/library/${id}`) {
        if (failure === 'network') throw new TypeError('Synthetic network failure')
        if (failure === 'timeout') throw new DOMException('Synthetic timeout', 'TimeoutError')
        return Response.json({ error: 'Temporary metadata failure' }, { status: failure })
      }
      assert.equal(new Headers(init.headers).get('X-WORLDIFACT-Job'), model().receipt.ticket)
      return new Response(fixtureGLB())
    } })
    try {
      await h.click('Download GLB', h.articles()[0])
      assert.equal(h.downloads.length, 1, String(failure))
      assert.equal(artifacts(h).length, 1)
      assert.match(h.text(), /Recorded worker generation time: Duration unavailable/)
      assert.equal(h.sessionRefreshes(), 0)
      assert.ok(h.calls.every(call => call.method === 'GET'))
    } finally { h.close() }
  }
})

test('unauthenticated, forbidden, missing or unverified selected metadata never falls back to artifact access', async () => {
  for (const failure of [401, 403, 404, 'malformed', 'wrong-id', 'wrong-owner']) {
    const h = await harness({ locals: [local()], io: path => {
      if (path === '/api/studio/library') return page([model()])
      if (failure === 'malformed') return Response.json({ accountId: 'owner-a', model: { ...model(), receipt: { id } } })
      if (failure === 'wrong-id') return Response.json({ accountId: 'owner-a', model: model(otherId) })
      if (failure === 'wrong-owner') return Response.json({ accountId: 'owner-b', model: model(id, 'Other account private title') })
      return Response.json({ error: 'Access cannot be verified' }, { status: failure })
    } })
    try {
      await h.click('Download GLB', h.articles()[0])
      assert.equal(artifacts(h).length, 0, String(failure))
      assert.equal(h.downloads.length, 0)
      assert.equal(h.preview(), undefined)
      assert.doesNotMatch(h.text(), /Other account private/)
      if (failure === 401 || failure === 'wrong-owner') {
        assert.equal(h.sessionRefreshes(), 1)
        assert.equal(h.articles().length, 1, 'Only local originals remain after ownership is lost')
      }
      assert.equal(h.storage.stores.get('models').size, 1)
    } finally { h.close() }
  }
})

test('an expired original artifact receipt still requires a successful owned detail refresh', async () => {
  const h = await harness({ io: path => {
    if (path === '/api/studio/library') return page([model()])
    if (path === `/api/studio/library/${id}`) return Response.json({ error: 'Temporary metadata failure' }, { status: 503 })
    return Response.json({ error: 'Expired receipt', code: 'STUDIO_LIBRARY_RECEIPT_EXPIRED' }, { status: 401 })
  } })
  try {
    await h.click('Download GLB', h.articles()[0])
    assert.equal(artifacts(h).length, 1)
    assert.equal(h.calls.filter(call => call.path === `/api/studio/library/${id}`).length, 2)
    assert.equal(h.downloads.length, 0)
    assert.equal(h.preview(), undefined)
    assert.ok(h.calls.every(call => call.method === 'GET'))
  } finally { h.close() }
})


test('opened preview receives focus, keeps original download access and closes without modifying source files', async () => {
  const h = await harness()
  try {
    await h.click('Preview 3D', h.articles()[0])
    const firstUrl = h.preview().props.url
    assert.deepEqual(h.focusEvents.map(event => event.action), ['focus', 'scroll'])
    assert.equal(h.focusEvents[0].options.preventScroll, true)
    assert.equal(h.focusEvents[1].options.behavior, 'instant')
    await h.click('Download original GLB')
    assert.equal(h.downloads.length, 1)
    assert.equal(h.preview().props.url, firstUrl)
    assert.deepEqual(await h.urls.get(h.downloads[0].url).arrayBuffer(), await fixtureGLB().arrayBuffer())
    await h.click('Close preview')
    assert.equal(h.preview(), undefined)
    assert.ok(h.revoked.includes(firstUrl))
    assert.equal(h.focusEvents.at(-1).target, 'Preview 3D')
    assert.equal(h.articles().length, 1)
    await h.click('Preview 3D', h.articles()[0])
    assert.notEqual(h.preview().props.url, firstUrl)
    assert.equal(h.focusEvents.at(-1).action, 'scroll')
    assert.ok(h.calls.every(call => call.method === 'GET'))
  } finally { h.close() }
})

test('a fresh account library downloads the original FBX, BLEND and texture ZIP without any generation call', async () => {
  const exports = {
    fbx: await readFile(new URL('../public/world-assets/giant-building/terrace-tower-e7e96cc3.fbx', import.meta.url)),
    blend: new TextEncoder().encode('BLENDER-v405INERT_PROJECT'),
    pbr: await readFile(new URL('../public/world-assets/giant-building/terrace-tower-e7e96cc3.textures.zip', import.meta.url)),
  }
  const h = await harness({ io: path => {
    if (path === '/api/studio/library') return page([model()])
    if (path === `/api/studio/library/${id}`) return Response.json({ accountId: 'owner-a', model: model() })
    if (path.endsWith('/model')) return new Response(fixtureGLB())
    const format = path.split('/').at(-1)
    assert.ok(exports[format], path)
    return new Response(exports[format])
  } })
  try {
    await h.click('Preview 3D', h.articles()[0])
    const preview = h.preview().props.url
    for (const [format, label, suffix] of [['fbx', 'Download FBX', 'model.fbx'], ['blend', 'Download BLEND', 'model.blend'], ['pbr', 'Download texture ZIP', 'textures.zip']]) {
      await h.click(label)
      const saved = h.downloads.at(-1)
      assert.equal(saved.name, `WORLDIFACT-${id}-${suffix}`)
      assert.deepEqual(new Uint8Array(await h.urls.get(saved.url).arrayBuffer()), new Uint8Array(exports[format]))
      assert.equal(h.preview().props.url, preview)
      const request = h.calls.find(call => call.path === `/api/studio/jobs/${id}/exports/${format}`)
      assert.ok(request)
    }
    assert.equal(h.downloads.length, 3)
    assert.ok(h.calls.every(call => call.method === 'GET'))
    assert.equal(h.localState.get('worldifact-studio-current-v1'), h.failedReceipt)
    assert.equal(h.storage.stores.get('models').size, 0)
  } finally { h.close() }
})

test('library export receipt refresh is same-account and same-format, while missing or corrupt exports never download', async () => {
  const signal = new AbortController().signal
  for (const format of ['fbx', 'blend', 'pbr']) {
    const paths = []
    let reads = 0
    const original = format === 'blend' ? new TextEncoder().encode('BLENDER-v405INERT_PROJECT')
      : await readFile(new URL('../public/world-assets/giant-building/terrace-tower-e7e96cc3.' + (format === 'fbx' ? 'fbx' : 'textures.zip'), import.meta.url))
    const blob = await library.readStudioLibraryExport('owner-a', model(), format, signal, async (path, init) => {
      assert.equal(init.method, 'GET')
      paths.push(path)
      if (path.includes('/library/')) return Response.json({ accountId: 'owner-a', model: model() })
      reads++
      return reads === 1 ? Response.json({ code: 'STUDIO_LIBRARY_RECEIPT_EXPIRED' }, { status: 401 }) : new Response(original)
    })
    assert.deepEqual(new Uint8Array(await blob.arrayBuffer()), new Uint8Array(original))
    assert.deepEqual(paths, [`/api/studio/jobs/${id}/exports/${format}`, `/api/studio/library/${id}`, `/api/studio/jobs/${id}/exports/${format}`])
    await assert.rejects(library.readStudioLibraryExport('owner-a', model(), format, signal, async () => new Response('<html>upstream error</html>')), /format/)
    await assert.rejects(library.readStudioLibraryExport('owner-a', model(), format, signal, async () => Response.json({ error: 'Original export unavailable' }, { status: 404 })), /unavailable/)
  }
  await assert.rejects(library.readStudioLibraryExport('owner-a', model(), '../secret', signal, async () => { throw new Error('Must not fetch') }), /Unsupported/)
})

test('account change during an original export download prevents saving into the next session', async () => {
  const pending = deferred()
  const h = await harness({ io: path => {
    if (path === '/api/studio/library') return page([model()])
    if (path === `/api/studio/library/${id}`) return Response.json({ accountId: 'owner-a', model: model() })
    if (path.endsWith('/exports/blend')) return pending.promise
    return new Response(fixtureGLB())
  } })
  try {
    await h.click('Preview 3D', h.articles()[0])
    await h.click('Download BLEND')
    const request = h.calls.find(call => call.path.endsWith('/exports/blend'))
    assert.ok(request)
    await h.account(null)
    assert.equal(request.signal.aborted, true)
    pending.resolve(new Response('BLENDER-v405INERT_PROJECT'))
    await h.settle()
    assert.equal(h.downloads.length, 0)
    assert.equal(h.preview(), undefined)
  } finally { h.close() }
})

test('closing a selected preview cancels delayed downloads and prevents a late save', async () => {
  const pending = deferred(); let downloading = false
  const h = await harness({ io: path => {
    if (path === '/api/studio/library') return page([model()])
    if (path === `/api/studio/library/${id}`) return Response.json({ accountId: 'owner-a', model: model() })
    return downloading ? pending.promise : new Response(fixtureGLB())
  } })
  try {
    await h.click('Preview 3D', h.articles()[0]); downloading = true
    await h.click('Download original GLB')
    const request = artifacts(h).at(-1)
    await h.click('Close preview')
    assert.equal(request.signal.aborted, true)
    pending.resolve(new Response(fixtureGLB())); await h.settle()
    assert.equal(h.preview(), undefined); assert.equal(h.downloads.length, 0)
    assert.equal(h.urls.size, 0); assert.equal(h.button('Preview 3D', h.articles()[0]).props.disabled, false)
  } finally { h.close() }
})


test('compact library expands all loaded models in place and exposes cursor pagination without fetching artifacts', async () => {
  const models = Array.from({ length: 9 }, (_, i) => model(`00000000-0000-4000-8000-${String(i).padStart(12, '0')}`, `Saved model ${i}`))
  const h = await harness({ compact: true, io: path => page(path.includes('cursor=') ? [model(otherId, 'Next page model')] : models, path.includes('cursor=') ? null : pageCursor) })
  try {
    assert.equal(h.articles().length, 6)
    await h.click('Expand library'); assert.equal(h.articles().length, 9)
    assert.equal(h.button('Collapse library').props['aria-expanded'], true)
    await h.click('Load more account models'); assert.equal(h.articles().length, 10)
    assert.equal(artifacts(h).length, 0)
    await h.click('Collapse library'); assert.equal(h.articles().length, 6)
    await h.click('Expand library'); assert.equal(h.articles().length, 10)
    assert.equal(h.calls.length, 2)
  } finally { h.close() }
})

async function importedFixture() {
  const geometry = await fixtureGLB('inert imported model test').arrayBuffer()
  const manifest = new TextEncoder().encode('{"revision":"general3d-detached-v1"}')
  const texture = new Uint8Array(33), view = new DataView(texture.buffer)
  texture.set([137, 80, 78, 71, 13, 10, 26, 10]); view.setUint32(8, 13); view.setUint32(12, 0x49484452)
  view.setUint32(16, 8192); view.setUint32(20, 4096)
  const hash = async bytes => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)), n => n.toString(16).padStart(2, '0')).join('')
  const geometryHash = await hash(geometry), manifestHash = await hash(manifest), textureHash = await hash(texture)
  const saved = { ...model(), imported: { revision: 'general3d-owner-library-v1', geometryEngine: 'microsoft/TRELLIS.2-4B', planner: 'no-astra-image-conditioned', conditioning: 'single-image', preview: 'untextured-geometry', artifacts: [
    { id: 'geometry', name: 'model.geometry.glb', mime: 'model/gltf-binary', bytes: geometry.byteLength, sha256: geometryHash },
    { id: 'manifest', name: 'manifest.json', mime: 'application/json', bytes: manifest.length, sha256: manifestHash },
    { id: `texture-${textureHash}`, name: `${textureHash}.png`, mime: 'image/png', bytes: texture.length, sha256: textureHash, width: 8192, height: 4096 },
    { id: 'original', name: 'model.textured.glb', mime: 'model/gltf-binary', bytes: geometry.byteLength, sha256: geometryHash },
  ] } }
  return { saved, geometry, files: new Map([['geometry', geometry], ['manifest', manifest], [`texture-${textureHash}`, texture], ['original', geometry]]) }
}

test('imported account model exposes separate verified geometry and real map dimensions without invented export formats', async () => {
  const { saved, geometry, files } = await importedFixture()
  const gates = new Map(saved.imported.artifacts.map(artifact => [artifact.id, deferred()]))
  let geometryReads = 0
  const h = await harness({ io: path => path === '/api/studio/library' ? page([saved])
    : path === `/api/studio/library/${id}` ? Response.json({ accountId: 'owner-a', model: saved })
      : path.endsWith('/artifacts/geometry') && ++geometryReads === 1 ? new Response(geometry)
        : gates.get(path.split('/').at(-1)).promise.then(() => new Response(files.get(path.split('/').at(-1)))) })
  try {
    assert.match(h.text(), /General3D · TRELLIS\.2-4B geometry · No AI planning call · Single reference image/)
    assert.match(h.text(), /8192×4096/)
    assert.match(h.text(), /Untextured geometry preview/)
    assert.match(h.text(), /Download original textured GLB/)
    assert.doesNotMatch(h.text(), /Download texture ZIP|Download FBX|Oracle-confirmed/)
    await h.click('Preview 3D', h.articles()[0])
    await h.waitForPreview()
    assert.equal(geometryReads, 1)
    const previewUrl = h.preview().props.url
    for (const artifact of saved.imported.artifacts) {
      const label = artifact.id === 'geometry' ? 'Download geometry GLB' : artifact.id === 'original' ? 'Download original textured GLB' : artifact.id === 'manifest' ? 'Download texture manifest'
        : `Download texture ${artifact.sha256.slice(0, 8)} · 8192×4096`
      const expectedDownloads = h.downloads.length + 1
      assert.equal(h.button(label, h.articles()[0]).props.disabled, false)
      await h.click(label, h.articles()[0])
      assert.equal(h.downloads.length, expectedDownloads - 1, 'An unfinished artifact cannot reuse the previous download')
      assert.equal(h.button(label, h.articles()[0]).props.disabled, true)
      gates.get(artifact.id).resolve()
      const downloaded = await h.waitForDownload(expectedDownloads)
      await h.settle()
      assert.equal(downloaded.name, `WORLDIFACT-${id}-${artifact.name}`)
      assert.deepEqual(new Uint8Array(await h.urls.get(downloaded.url).arrayBuffer()), new Uint8Array(files.get(artifact.id)))
      assert.equal(h.preview().props.url, previewUrl)
    }
    assert.equal(h.downloads.length, 4)
    assert.equal(geometryReads, 2, 'The manual geometry download must retain its separate completion gate')
    assert.ok(h.calls.every(call => call.method === 'GET'))
    assert.ok(h.calls.filter(call => call.path.includes('/artifacts/')).every(call => call.headers.has('X-WORLDIFACT-Job')))
  } finally { h.close() }
})

test('same-account refresh preserves active texture downloads and previews in compact galleries and the full models page', async () => {
  for (const fullPage of [false, true]) {
    const { saved, geometry, files } = await importedFixture(), pending = deferred()
    const texture = saved.imported.artifacts.find(item => item.id.startsWith('texture-'))
    const h = await harness({ fullPage, compact: !fullPage, io: path => path === '/api/studio/library' ? page([saved])
      : path === `/api/studio/library/${id}` ? Response.json({ accountId: 'owner-a', model: saved })
        : path.endsWith('/artifacts/geometry') ? new Response(geometry) : pending.promise })
    try {
      await h.click('Preview 3D', h.articles()[0]); await h.waitForPreview()
      const previewUrl = h.preview().props.url, previewKey = h.preview().key
      const label = `Download texture ${texture.sha256.slice(0, 8)} · 8192×4096`
      await h.click(label, h.articles()[0])
      const download = h.calls.find(call => call.path.endsWith(`/artifacts/${texture.id}`)), requests = h.calls.length
      assert.ok(download); assert.equal(h.downloads.length, 0)
      for (const loading of [true, false]) {
        await h.account('owner-a', loading)
        assert.equal(download.signal.aborted, false, 'A session refresh must not revoke unchanged ownership')
        assert.equal(h.preview().props.url, previewUrl); assert.equal(h.preview().key, previewKey)
        assert.equal(h.button(label, h.articles()[0]).props.disabled, true)
        assert.equal(h.calls.length, requests, 'Refresh must retain the mounted gallery and its metadata')
      }
      pending.resolve(new Response(files.get(texture.id)))
      const downloaded = await h.waitForDownload(1); await h.settle()
      assert.equal(downloaded.name, `WORLDIFACT-${id}-${texture.name}`)
      assert.deepEqual(new Uint8Array(await h.urls.get(downloaded.url).arrayBuffer()), new Uint8Array(files.get(texture.id)))
      assert.equal(h.downloads.length, 1); assert.equal(h.preview().props.url, previewUrl)
      assert.equal(h.button(label, h.articles()[0]).props.disabled, false)
      assert.equal(h.revoked.length, 0)
    } finally { h.close() }
  }
})

test('logout or a changed account during refresh aborts imported downloads and revokes the existing preview', async () => {
  for (const fullPage of [false, true]) for (const nextOwner of [null, 'owner-b']) {
    const { saved, geometry, files } = await importedFixture(), pending = deferred()
    const texture = saved.imported.artifacts.find(item => item.id.startsWith('texture-'))
    const h = await harness({ fullPage, compact: !fullPage, io: (path, init, owner) => path === '/api/studio/library' ? page(owner === 'owner-a' ? [saved] : [], null, owner)
      : path === `/api/studio/library/${id}` ? Response.json({ accountId: owner, model: saved })
        : path.endsWith('/artifacts/geometry') ? new Response(geometry) : pending.promise })
    try {
      await h.click('Preview 3D', h.articles()[0]); await h.waitForPreview()
      const previewUrl = h.preview().props.url
      await h.click(`Download texture ${texture.sha256.slice(0, 8)} · 8192×4096`, h.articles()[0])
      const download = h.calls.find(call => call.path.endsWith(`/artifacts/${texture.id}`))
      assert.ok(download)
      await h.account('owner-a', true)
      assert.equal(download.signal.aborted, false)
      await h.account(nextOwner, true)
      assert.equal(download.signal.aborted, true)
      assert.equal(h.preview(), undefined); assert.ok(h.revoked.includes(previewUrl))
      pending.resolve(new Response(files.get(texture.id))); await h.settle()
      assert.equal(h.downloads.length, 0); assert.equal(h.urls.size, 0)
      assert.doesNotMatch(h.text(), /General3D/)
    } finally { h.close() }
  }
})

test('truncated texture preserves the preview and allows same-file retry and renderer restart without another model request', async () => {
  const { saved, geometry, files } = await importedFixture()
  const texture = saved.imported.artifacts.find(item => item.id.startsWith('texture-'))
  let attempts = 0
  const h = await harness({ io: path => path === '/api/studio/library' ? page([saved])
    : path === `/api/studio/library/${id}` ? Response.json({ accountId: 'owner-a', model: saved })
      : path.endsWith('/artifacts/geometry') ? new Response(geometry)
        : new Response(++attempts === 1 ? new Uint8Array(5) : files.get(texture.id)) })
  try {
    await h.click('Preview 3D', h.articles()[0])
    await h.waitForPreview()
    const url = h.preview().props.url, key = h.preview().key
    const label = `Download texture ${texture.sha256.slice(0, 8)} · 8192×4096`
    await h.click(label, h.articles()[0]); await h.settle()
    assert.match(h.text(), /incomplete \(5 of 33 bytes\)/)
    assert.equal(h.preview().props.url, url)
    assert.equal(h.downloads.length, 0)
    const requests = h.calls.length
    await h.click('Restart preview')
    assert.equal(h.preview().props.url, url)
    assert.notEqual(h.preview().key, key)
    assert.equal(h.calls.length, requests, 'Restart reuses verified local bytes')
    await h.click(label, h.articles()[0]); await h.waitForDownload(1); await h.settle()
    assert.equal(attempts, 2)
    assert.equal(h.preview().props.url, url)
    assert.doesNotMatch(h.text(), /incomplete/)
  } finally { h.close() }
})

test('cancel file loading aborts an interrupted texture without closing the existing preview or saving a late response', async () => {
  const { saved, geometry, files } = await importedFixture(), pending = deferred()
  const texture = saved.imported.artifacts.find(item => item.id.startsWith('texture-'))
  const h = await harness({ io: path => path === '/api/studio/library' ? page([saved])
    : path === `/api/studio/library/${id}` ? Response.json({ accountId: 'owner-a', model: saved })
      : path.endsWith('/artifacts/geometry') ? new Response(geometry) : pending.promise })
  try {
    await h.click('Preview 3D', h.articles()[0]); await h.waitForPreview()
    const url = h.preview().props.url
    await h.click(`Download texture ${texture.sha256.slice(0, 8)} · 8192×4096`, h.articles()[0])
    await h.click('Cancel file loading')
    assert.equal(h.calls.at(-1).signal.aborted, true)
    assert.equal(h.preview().props.url, url)
    pending.resolve(new Response(files.get(texture.id))); await h.settle()
    assert.equal(h.downloads.length, 0)
    assert.equal(h.button('Preview 3D', h.articles()[0]).props.disabled, false)
  } finally { h.close() }
})

test('opening an imported model selects its colored derivative automatically while retaining the original downloads', async () => {
  const { saved, geometry } = await importedFixture()
  saved.imported.preview = 'downsampled-2k'
  saved.imported.artifacts.push({ ...saved.imported.artifacts[0], id: 'preview-2k', name: 'model.preview-2K.glb' })
  const h = await harness({ io: path => path === '/api/studio/library' ? page([saved])
    : path === `/api/studio/library/${id}` ? Response.json({ accountId: 'owner-a', model: saved })
      : path.endsWith('/artifacts/preview-2k') ? new Response(geometry) : Promise.reject(new Error('Must select the colored preview')) })
  try {
    await h.click('Preview 3D', h.articles()[0])
    await h.waitForPreview()
    assert.ok(h.preview())
    assert.match(h.text(), /Colored preview · 2048×2048 textures downsampled from the original 8K materials/)
    assert.match(h.text(), /Download original textured GLB/)
    assert.doesNotMatch(h.text(), /Untextured geometry preview/)
    assert.deepEqual(h.calls.filter(call => call.path.includes('/jobs/')).map(call => call.path), [`/api/studio/jobs/${id}/artifacts/preview-2k`])
  } finally { h.close() }
})
