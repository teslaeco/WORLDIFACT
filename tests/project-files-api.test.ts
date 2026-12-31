import test from 'node:test'
import assert from 'node:assert/strict'
import { projectFileApi } from '../server/project-files.ts'
import { PROJECT_ATTACHMENT_MAX_BYTES } from '../src/lib/projectAttachmentPolicy.ts'

const origin = 'https://worldifact.test'
const cookie = '__Host-worldifact-access=fixture-access'
const verified = {
  id: 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
  email: 'owner@example.test',
  email_confirmed_at: '2020-01-01T00:00:00Z',
  is_anonymous: false,
}
const env = {
  OWNER_ACCESS_TOKEN: 'o'.repeat(48),
  ORACLE_ENDPOINT: 'https://project-files.trycloudflare.com',
  ORACLE_API_TOKEN: 'oracle-secret',
  SUPABASE_URL: 'https://fixture.supabase.co',
  ENABLE_ORACLE_JOBS: 'true',
  PUBLIC_PILOT: 'true',
  GENERATION_EXPIRES_AT: new Date(Date.now() + 15 * 60_000).toISOString(),
  GENERATION_LIMITER: { async limit() { return { success: true } } },
}

function health() {
  return Response.json({
    ready: true,
    provider: 'openai',
    model: 'gpt-6-astra',
    connectorVersion: 33,
    projectFilesRevision: 1,
    projectFileMaxBytes: PROJECT_ATTACHMENT_MAX_BYTES,
    projectFileMaxCount: 2,
  })
}

type Session = { projectId: string; token: string; scope: string; expiresAt: string }

function services(user: Record<string, unknown> | null = verified) {
  const oracle: Request[] = []
  const fetcher: typeof fetch = async (input, init) => {
    const headers = new Headers(init?.headers)
    if (String(input) === env.SUPABASE_URL + '/auth/v1/user') {
      if (!user || init?.method !== 'GET' || headers.get('Authorization') !== 'Bearer fixture-access')
        return Response.json({}, { status: 401 })
      return Response.json(user)
    }
    const request = new Request(input, { method: init?.method, headers })
    oracle.push(request)
    const [, scope, projectId, slot] = new URL(request.url).pathname.split('/').slice(2)
    if (request.url === env.ORACLE_ENDPOINT + '/v1/health') return health()
    if (request.method === 'GET') return Response.json({ projectId, scope, files: [] })
    if (request.method === 'DELETE') return Response.json({ deleted: true, slot: Number(slot) })
    assert.deepEqual(new Uint8Array(await new Response(init?.body).arrayBuffer()), new Uint8Array([1, 2, 3, 4]))
    return Response.json({ stored: true, projectId, scope, file: { slot: Number(slot), name: 'concept.docx', bytes: 4 } }, { status: 201 })
  }
  return { fetcher, oracle }
}

function sessionRequest(scope = 'shop', auth = cookie, extra: Record<string, string> = {}) {
  return new Request(origin + '/api/project-files/session', {
    method: 'POST',
    headers: { Origin: origin, Cookie: auth, 'X-WORLDIFACT-Project-Scope': scope, ...extra },
  })
}

async function session(scope = 'shop', user = verified) {
  const response = await projectFileApi(sessionRequest(scope), env, services(user).fetcher)
  assert.equal(response?.status, 201)
  return await response!.json() as Session
}

function fileRequest(s: Session, method: string, extra: Record<string, string> = {}) {
  const url = `${origin}/api/project-files/${s.scope}/${s.projectId}${method === 'GET' ? '' : '/0'}`
  return new Request(url, {
    method,
    headers: {
      Origin: origin, Cookie: cookie, 'X-WORLDIFACT-Project': s.token,
      'X-WORLDIFACT-File-Name': 'concept.docx', 'X-WORLDIFACT-Category': 'document',
      'Content-Type': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
      'X-WORLDIFACT-File-Size': '4', 'Content-Length': '4', ...extra,
    },
    body: method === 'PUT' ? new Uint8Array([1, 2, 3, 4]) : undefined,
  })
}

test('project-file status requires the exact Oracle capability revision', async () => {
  const good = await projectFileApi(new Request(origin + '/api/project-files/status'), env, async input => {
    assert.equal(String(input), 'https://project-files.trycloudflare.com/v1/health')
    return health()
  })
  assert.equal(good?.status, 200)
  assert.deepEqual(await good!.json(), {
    ready: true,
    oracle: 'PROJECT_FILES_READY',
    revision: 1,
    maxFiles: 2,
    maxBytesPerFile: PROJECT_ATTACHMENT_MAX_BYTES,
  })

  const bad = await projectFileApi(new Request(origin + '/api/project-files/status'), env, async () => Response.json({
    ready: true, provider: 'openai', model: 'gpt-6-astra', connectorVersion: 33,
  }))
  assert.equal(bad?.status, 503)
})

test('a verified pilot session expires with the pilot and contains no credentials', async () => {
  const body = await session()
  assert.match(body.projectId, /^[a-f0-9-]{36}$/)
  assert.equal(body.scope, 'shop')
  assert.equal(body.expiresAt, env.GENERATION_EXPIRES_AT)
  assert.ok(body.token.startsWith(body.projectId + '.'))
  assert.doesNotMatch(JSON.stringify(body), /oracle-secret|trycloudflare|fixture-access|owner@example/)
})

test('same-origin access alone, revoked cookies, anonymous accounts and unconfirmed email cannot open a session', async () => {
  for (const user of [null, { ...verified, is_anonymous: true }, { ...verified, email_confirmed_at: null, user_metadata: { email_verified: true } }]) {
    const { fetcher, oracle } = services(user)
    assert.equal((await projectFileApi(sessionRequest(), env, fetcher))?.status, 401)
    assert.equal(oracle.length, 0)
  }
  const { fetcher, oracle } = services()
  assert.equal((await projectFileApi(sessionRequest('shop', ''), env, fetcher))?.status, 401)
  assert.equal((await projectFileApi(sessionRequest('shop', cookie, { Origin: 'https://other.invalid' }), env, fetcher))?.status, 403)
  assert.equal((await projectFileApi(new Request(origin + '/api/project-files/session'), env, fetcher))?.status, 405)
  assert.equal(oracle.length, 0)
})

test('private creation requires owner and verified account even if the public flag remains set', async () => {
  const pilot = await session()
  const owner = { 'X-WORLDIFACT-Owner': env.OWNER_ACCESS_TOKEN }
  for (const publicFlag of ['false', 'true']) {
    const privateEnv = { ...env, PUBLIC_PILOT: publicFlag, ENABLE_ORACLE_JOBS: 'false', GENERATION_EXPIRES_AT: '' }
    const { fetcher, oracle } = services()
    assert.equal((await projectFileApi(sessionRequest(), privateEnv, fetcher))?.status, 401)
    assert.equal((await projectFileApi(sessionRequest('shop', '', owner), privateEnv, fetcher))?.status, 401)
    for (const method of ['GET', 'PUT', 'DELETE'])
      assert.equal((await projectFileApi(fileRequest(pilot, method, owner), privateEnv, fetcher))?.status, 401)
    assert.equal(oracle.length, 0)
    const issued = await projectFileApi(sessionRequest('shop', cookie, owner), privateEnv, fetcher)
    assert.equal(issued?.status, 201)
    const privateSession = await issued!.json() as Session
    assert.equal((await projectFileApi(fileRequest(privateSession, 'PUT'), privateEnv, fetcher))?.status, 201)
    assert.equal((await projectFileApi(fileRequest(privateSession, 'PUT'), env, fetcher))?.status, 401)
    assert.equal(oracle.length, 2)
  }
})

test('every operation rechecks the account, pilot mode and signed deadline before contacting Oracle', async t => {
  const s = await session()
  const { fetcher, oracle } = services()
  for (const method of ['GET', 'PUT', 'DELETE']) {
    for (const user of [null, { ...verified, id: 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb' }, { ...verified, email_confirmed_at: null }]) {
      const switched = services(user)
      assert.equal((await projectFileApi(fileRequest(s, method), env, switched.fetcher))?.status, 401)
      assert.equal(switched.oracle.length, 0)
    }
    assert.equal((await projectFileApi(fileRequest(s, method, { Cookie: '' }), env, fetcher))?.status, 401)
    assert.equal((await projectFileApi(fileRequest(s, method), { ...env, PUBLIC_PILOT: 'false' }, fetcher))?.status, 401)
    const later = new Date(Date.parse(s.expiresAt) + 60_000).toISOString()
    assert.equal((await projectFileApi(fileRequest(s, method), { ...env, GENERATION_EXPIRES_AT: later }, fetcher))?.status, 401)
  }
  for (const overrides of [{ GENERATION_EXPIRES_AT: '' }, { GENERATION_EXPIRES_AT: 'invalid' }]) {
    const disabled = { ...env, ...overrides }
    assert.equal((await projectFileApi(sessionRequest(), disabled, fetcher))?.status, 403)
    assert.equal((await projectFileApi(fileRequest(s, 'PUT'), disabled, fetcher))?.status, 403)
  }
  t.mock.timers.enable({ apis: ['Date'], now: Date.parse(s.expiresAt) })
  for (const method of ['GET', 'PUT', 'DELETE'])
    assert.equal((await projectFileApi(fileRequest(s, method), env, fetcher))?.status, 403)
  assert.equal((await projectFileApi(sessionRequest(), env, fetcher))?.status, 403)
  assert.equal(oracle.length, 0)
})

test('signed uploads preserve metadata and keep browser credentials out of Oracle requests', async () => {
  const s = await session('game-lab')
  const { fetcher, oracle } = services()
  assert.equal((await projectFileApi(fileRequest(s, 'PUT'), env, fetcher))?.status, 201)
  assert.equal(oracle.length, 1)
  const [{ url, method, headers }] = oracle
  assert.equal(url, `https://project-files.trycloudflare.com/v1/project-files/game-lab/${s.projectId}/0`)
  assert.equal(method, 'PUT')
  assert.equal(headers.get('Authorization'), 'Bearer oracle-secret')
  assert.equal(headers.get('X-WORLDIFACT-Category'), 'document')
  assert.equal(decodeURIComponent(headers.get('X-WORLDIFACT-File-Name')!), 'concept.docx')
  assert.equal(headers.get('X-WORLDIFACT-File-Size'), '4')
  assert.equal(headers.has('Cookie'), false)
  assert.equal(headers.has('X-WORLDIFACT-Project'), false)
  assert.equal((await projectFileApi(fileRequest(s, 'GET'), env, fetcher))?.status, 200)
  assert.equal((await projectFileApi(fileRequest(s, 'DELETE'), env, fetcher))?.status, 200)
})

test('new projects cannot reset upload limits for either the account or IP', async () => {
  const used = new Set<string>()
  const limiter = {
    async limit({ key }: { key: string }) {
      if (used.has(key)) return { success: false }
      used.add(key)
      return { success: true }
    },
  }
  const other = { ...verified, id: 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb' }
  const upload = async (user: typeof verified, ip: string, expected: number) => {
    const s = await session('shop', user)
    const { fetcher, oracle } = services(user)
    const request = fileRequest(s, 'PUT', { 'CF-Connecting-IP': ip })
    assert.equal((await projectFileApi(request, { ...env, GENERATION_LIMITER: limiter }, fetcher))?.status, expected)
    assert.equal(oracle.length, expected === 201 ? 1 : 0)
  }
  await upload(verified, '192.0.2.1', 201)
  await upload(verified, '192.0.2.2', 429)
  await upload(other, '192.0.2.1', 429)
  await upload(other, '192.0.2.3', 201)
})

test('project-file proxy rejects wrong origin, unsupported files, oversize and mismatched tokens before Oracle upload', async () => {
  const s = await session()
  const { fetcher, oracle } = services()
  const upload = (headers: Record<string, string>) => projectFileApi(fileRequest(s, 'PUT', headers), env, fetcher)
  assert.equal((await upload({ Origin: 'https://other.invalid' }))?.status, 403)
  assert.equal((await upload({ 'X-WORLDIFACT-File-Name': 'run.exe', 'Content-Type': 'application/x-msdownload' }))?.status, 400)
  assert.equal((await upload({ 'X-WORLDIFACT-File-Size': String(PROJECT_ATTACHMENT_MAX_BYTES + 1) }))?.status, 413)
  assert.equal((await upload({ 'Content-Length': '3' }))?.status, 400)
  const unknownSize = fileRequest(s, 'PUT')
  unknownSize.headers.delete('Content-Length')
  assert.equal((await projectFileApi(unknownSize, env, fetcher))?.status, 400)
  assert.equal((await projectFileApi(fileRequest(s, 'PATCH'), env, fetcher))?.status, 405)
  assert.equal((await projectFileApi(fileRequest({ ...s, scope: 'game-lab' }, 'PUT'), env, fetcher))?.status, 401)
  assert.equal((await projectFileApi(fileRequest({ ...s, projectId: crypto.randomUUID() }, 'PUT'), env, fetcher))?.status, 401)
  assert.equal(oracle.length, 0)
})

test('missing protection and a failed identity provider stop before Oracle', async () => {
  const s = await session()
  const { fetcher, oracle } = services()
  for (const unavailable of [{ GENERATION_LIMITER: undefined }, { OWNER_ACCESS_TOKEN: '' }]) {
    assert.equal((await projectFileApi(sessionRequest(), { ...env, ...unavailable }, fetcher))?.status, 503)
    assert.equal((await projectFileApi(fileRequest(s, 'PUT'), { ...env, ...unavailable }, fetcher))?.status, 503)
  }
  const offline: typeof fetch = (input, init) => String(input).startsWith(env.SUPABASE_URL)
    ? Promise.resolve(new Response(null, { status: 503 })) : fetcher(input, init)
  assert.equal((await projectFileApi(fileRequest(s, 'PUT'), env, offline))?.status, 503)
  assert.equal(oracle.length, 0)
})

test('a missing or mismatched acknowledgement never reports success or triggers an automatic retry', async () => {
  const s = await session()
  for (const method of ['PUT', 'DELETE']) {
    const { fetcher, oracle } = services()
    const uncertain: typeof fetch = async (input, init) => {
      if (String(input).startsWith(env.SUPABASE_URL)) return fetcher(input, init)
      await fetcher(input, init)
      if (method === 'PUT') throw new Error('Lost acknowledgement')
      return Response.json({ deleted: true, slot: 1 })
    }
    const result = await projectFileApi(fileRequest(s, method), env, uncertain)
    assert.equal(result?.status, method === 'PUT' ? 503 : 502)
    assert.equal(oracle.length, 1)
  }
})

test('a pilot that expires during account verification cannot dispatch an upload', async t => {
  const s = await session()
  t.mock.timers.enable({ apis: ['Date'], now: Date.now() })
  const { fetcher, oracle } = services()
  const delayed: typeof fetch = async (input, init) => {
    const response = await fetcher(input, init)
    t.mock.timers.setTime(Date.parse(s.expiresAt))
    return response
  }
  assert.equal((await projectFileApi(fileRequest(s, 'PUT'), env, delayed))?.status, 403)
  assert.equal(oracle.length, 0)
})

test('legacy project tokens cannot be reused after the account-bound rollout', async () => {
  const s = await session()
  const payload = s.token.slice(0, s.token.lastIndexOf('.'))
  const encoder = new TextEncoder()
  const key = await crypto.subtle.importKey('raw', encoder.encode(env.OWNER_ACCESS_TOKEN), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign'])
  const signature = await crypto.subtle.sign('HMAC', key, encoder.encode('WORLDIFACT-PROJECT-FILE-v1:' + payload))
  const legacy = { ...s, token: payload + '.' + Buffer.from(signature).toString('hex') }
  const { fetcher, oracle } = services()
  for (const method of ['GET', 'PUT', 'DELETE'])
    assert.equal((await projectFileApi(fileRequest(legacy, method), env, fetcher))?.status, 401)
  assert.equal(oracle.length, 0)
})
