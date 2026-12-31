import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { build } from 'esbuild'
import { convertV4MiniflareOptions, Miniflare, Response as WorkerResponse } from 'miniflare'

// No network access. Check the actual Worker entry point, stream type and authentication.
test('the Worker streams a verified upload and confirms both slot deletions without a subscription', async t => {
  const config = JSON.parse(readFileSync('wrangler.jsonc', 'utf8'))
  const { outputFiles } = await build({ entryPoints: [config.main], bundle: true, format: 'esm', write: false })
  const origin = 'https://worldifact.test'
  const oracle = 'https://files.trycloudflare.com'
  const calls = []
  const worker = new Miniflare(convertV4MiniflareOptions({
    modules: true, script: outputFiles[0].text, compatibilityDate: config.compatibility_date,
    bindings: {
      ...config.vars, PUBLIC_PILOT: 'true', ENABLE_ORACLE_JOBS: 'true',
      GENERATION_EXPIRES_AT: new Date(Date.now() + 600_000).toISOString(),
      OWNER_ACCESS_TOKEN: 'k'.repeat(52), ORACLE_ENDPOINT: oracle, ORACLE_API_TOKEN: 'fixture-oracle',
      SUPABASE_URL: 'https://fixture.supabase.co',
    },
    durableObjects: Object.fromEntries(config.durable_objects.bindings.map(b => [b.name, {
      className: b.class_name, useSQLite: config.migrations.some(m => m.new_sqlite_classes?.includes(b.class_name)),
    }])),
    ratelimits: Object.fromEntries(config.ratelimits.map(({ name, ...options }) => [name, options])),
    outboundService: async r => {
      if (r.url === 'https://fixture.supabase.co/auth/v1/user') return WorkerResponse.json({
        id: 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', email: 'pilot@example.test',
        email_confirmed_at: '2023-01-01T00:00:00Z', is_anonymous: false,
      })
      const url = new URL(r.url)
      assert.equal(url.origin, oracle)
      assert.equal(r.headers.get('Authorization'), 'Bearer fixture-oracle')
      calls.push(r.method)
      if (url.pathname === '/v1/health') return WorkerResponse.json({
        ready: true, provider: 'openai', model: 'gpt-6-astra', connectorVersion: 33, projectFilesRevision: 1,
        projectFileMaxBytes: 104857600, projectFileMaxCount: 2, projectFileRetentionDays: 7,
      })
      const [,,, scope, projectId, index] = url.pathname.split('/')
      const slot = Number(index)
      if (r.method === 'PUT') {
        assert.equal(r.headers.get('Content-Length'), '4')
        assert.equal(await r.text(), 'abcd')
        return WorkerResponse.json({ stored: true, projectId, scope, file: { slot, bytes: 4 } }, { status: 201 })
      }
      if (r.method === 'DELETE') return WorkerResponse.json({ deleted: true, slot })
      return WorkerResponse.json({ files: [] })
    },
  }))
  t.after(() => worker.dispose())
  const post = headers => worker.dispatchFetch(origin + '/api/project-files/session', {
    method: 'POST', headers: { Origin: origin, 'X-WORLDIFACT-Project-Scope': 'shop', ...headers },
  })
  const anonymous = await post({})
  assert.equal(anonymous.status, 401)
  assert.equal(calls.length, 0)
  const account = { Cookie: '__Host-worldifact-access=fixture-access' }
  const result = await post(account)
  assert.equal(result.status, 201)
  const session = await result.json()
  const headers = {
    ...account, Origin: origin, 'X-WORLDIFACT-Project': session.token, 'X-WORLDIFACT-Category': 'document',
    'X-WORLDIFACT-File-Name': 'report.txt', 'X-WORLDIFACT-File-Size': '4', 'Content-Type': 'text/plain',
  }
  const file = origin + '/api/project-files/shop/' + session.projectId
  for (const [method, suffix, status] of [['PUT', '/0', 201], ['GET', '', 200], ['DELETE', '/0', 200], ['DELETE', '/1', 200]]) {
    const response = await worker.dispatchFetch(file + suffix, { method, headers, body: method === 'PUT' ? 'abcd' : undefined })
    assert.equal(response.status, status, await response.text())
  }
  assert.deepEqual(calls, ['GET', 'PUT', 'GET', 'DELETE', 'DELETE'])
})
