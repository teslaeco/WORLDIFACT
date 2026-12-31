import test from 'node:test'
import assert from 'node:assert/strict'
import { syncProjectAttachments } from '../src/lib/projectFileRemote.ts'
import { PROJECT_ATTACHMENT_MAX_BYTES } from '../src/lib/projectAttachmentPolicy.ts'

const key = 'worldifact-project-file-session-v2:shop'
const session = { projectId: crypto.randomUUID(), scope: 'shop', token: 'current', expiresAt: new Date(Date.now() + 600_000).toISOString() }
const attachment = { file: new File(['a'], 'note.txt'), name: 'note.txt', size: 1, category: 'document', type: 'text/plain' }

function fixture(t) {
  const saved = new Map([[key, JSON.stringify(session)]])
  const prior = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
    getItem: k => saved.get(k) ?? null, setItem: (k, v) => saved.set(k, v), removeItem: k => saved.delete(k),
  } })
  t.after(() => {
    if (prior) Object.defineProperty(globalThis, 'localStorage', prior)
    else delete globalThis.localStorage
  })
  const calls = []
  const sync = (files, respond) => syncProjectAttachments('shop', files, async (path, init) => {
    assert.equal(init.credentials, 'same-origin')
    assert.equal(init.redirect, 'error')
    if (path.endsWith('/status')) return Response.json({ ready: true, revision: 1, maxFiles: 2, maxBytesPerFile: PROJECT_ATTACHMENT_MAX_BYTES })
    calls.push(init.method)
    if (init.method === 'POST') return Response.json(session, { status: 201 })
    assert.equal(init.headers['X-WORLDIFACT-Project'], session.token)
    return respond(init.method, Number(path.at(-1)))
  })
  return { saved, calls, sync }
}

test('a v1 session is discarded before syncing local files with a fresh session', async t => {
  const { saved, calls, sync } = fixture(t)
  saved.clear()
  saved.set('worldifact-project-file-session-v1:shop', JSON.stringify({ ...session, token: 'old' }))
  const result = await sync([attachment], (method, slot) => Response.json(
    method === 'PUT' ? { stored: true, file: { slot } } : { deleted: true, slot },
  ))
  assert.equal(result.mode, 'oracle')
  assert.deepEqual(calls, ['POST', 'PUT', 'DELETE'])
  assert.deepEqual([...saved.keys()], [key])
})

test('a rejected upload clears its cached session without replaying any file', async t => {
  const { saved, calls, sync } = fixture(t)
  await assert.rejects(sync([attachment], () => Response.json({ error: 'Sign in' }, { status: 401 })), /Sign in/)
  assert.deepEqual(calls, ['PUT'])
  assert.equal(saved.has(key), false)
})

test('clearing without a valid session never creates and clears an unrelated project', async t => {
  const { saved, calls, sync } = fixture(t)
  saved.clear()
  assert.equal((await sync([])).mode, 'local')
  assert.deepEqual(calls, [])
})

test('a denied deletion stops cleanup and preserves a newer session from another tab', async t => {
  const { saved, calls, sync } = fixture(t)
  await assert.rejects(sync([], () => {
    saved.set(key, JSON.stringify({ ...session, token: 'other' }))
    return Response.json({ error: 'Account changed' }, { status: 403 })
  }), /Account changed/)
  assert.deepEqual(calls, ['DELETE'])
  assert.equal(JSON.parse(saved.get(key)).token, 'other')
})

test('quota errors and unconfirmed deletions never report a cleared vault', async t => {
  const { saved, sync } = fixture(t)
  await assert.rejects(sync([], () => Response.json({ error: 'Limit reached' }, { status: 429 })), /Limit reached/)
  await assert.rejects(sync([], () => Response.json({ deleted: false })), /not confirmed/)
  assert.equal(saved.has(key), true)
})
