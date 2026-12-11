import assert from 'node:assert/strict'
import {mkdtempSync, rmSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import test from 'node:test'
import {openStore} from '../private-store.mjs'

test('SQLite enforces claims, limits and expiry across store connections and restarts', async t => {
  const dir = mkdtempSync(join(tmpdir(), 'studio-store-'))
  t.after(() => rmSync(dir, {recursive: true, force: true}))
  const filename = join(dir, 'store.sqlite')
  const limits = {global: 2, peer: 2, account: 2, broker: 2, download: 2, login: 2}
  let clock = 600_000
  const stores = [openStore(filename, limits, () => clock), openStore(filename, limits, () => clock)]
  t.after(() => stores.forEach(s => s.close()))
  const post = (store, path, body) => store.fetch(new Request('http://store/' + path,
    {method: 'POST', body: JSON.stringify(body)}))
  const kv = async (op, ...args) => {
    const reply = await post(stores[0], 'kv', {op, args})
    assert.equal(reply.status, 200)
    return reply.json()
  }
  const claims = await Promise.all(stores.map(s => post(s, 'claim', '0'.repeat(64))))
  assert.deepEqual(claims.map(r => r.status).sort(), [204, 409])
  const bucket = {group: 'account', subject: 'test-participant'}
  assert.equal((await post(stores[0], 'limit', bucket)).status, 204)
  assert.equal((await post(stores[1], 'limit', bucket)).status, 204)
  assert.equal((await post(stores[0], 'limit', bucket)).status, 429)
  await kv('put', 'test:a', '{"sample":1}', {expirationTtl: 3600, metadata: {kind: 'test'}})
  await kv('put', 'test:b', 'retained')
  stores[0].close()
  stores[0] = openStore(filename, limits, () => clock)
  assert.deepEqual(await kv('get', 'test:a', 'json'), {sample: 1})
  const page = await kv('list', {prefix: 'test:', limit: 1})
  assert.equal(page.list_complete, false)
  assert.deepEqual(page.keys[0].metadata, {kind: 'test'})
  assert.deepEqual(await kv('list', {prefix: 'test:', cursor: page.cursor}), {keys: [{name:'test:b'}], list_complete:true})
  clock += 3600_000
  assert.equal(await kv('get', 'test:a'), null)
  assert.equal((await post(stores[0], 'limit', bucket)).status, 204)
  await kv('delete', 'test:b')
  assert.deepEqual(await kv('list', {prefix:'test:'}), {keys:[], list_complete:true})
})
