import assert from 'node:assert/strict'
import {createHash, randomBytes, randomUUID} from 'node:crypto'
import {mkdtemp, readFile, rm, stat} from 'node:fs/promises'
import {execFileSync, spawn} from 'node:child_process'
import {once} from 'node:events'
import {setTimeout as delay} from 'node:timers/promises'
import {fileURLToPath} from 'node:url'
import {request as sendHttp} from 'node:http'
import {createServer as serveHttps, request as sendHttps} from 'node:https'
import {chromium} from 'playwright-core'
import {tmpdir} from 'node:os'
import {DatabaseSync} from 'node:sqlite'
import {pilotIngressRule} from '../review-ingress.mjs'
import {join} from 'node:path'
import test from 'node:test'
import {Miniflare, convertV4MiniflareOptions} from 'miniflare'

const issuer = 'https://studio-test.invalid'
const resource = issuer + '/mcp'
const scope = 'studio:samples'
const client = 'https://client.example.test/client.json'
const redirect = 'https://client.example.test/oauth/callback'
const identityOrigin = 'https://fixture.supabase.co'
const nonce = () => randomBytes(32).toString('base64url')
const digest = data => createHash('sha256').update(data)
const bearer = token => ({authorization: 'Bearer ' + token})

function account(label) {
  return {id: randomUUID(), email: label + '@example.invalid', password: nonce()}
}

// Implements just the upstream identity protocol. Every assertion below still
// traverses the actual Studio account adapter, authorization server and MCP.
function identityDirectory(accounts) {
  const tokens = new Map()
  return async request => {
    const url = new URL(request.url)
    assert.equal(url.origin, identityOrigin)
    if (request.method === 'POST' && url.pathname === '/auth/v1/token') {
      assert.equal(url.searchParams.get('grant_type'), 'password')
      const {email, password} = await request.json()
      const account = accounts.find(row => row.email === email && row.password === password)
      if (!account) return Response.json({error: 'invalid_grant'}, {status: 400})
      const {id} = account
      const user = {id, email, email_confirmed_at: new Date().toISOString(), is_anonymous: false}
      const payload = {sub: id, exp: Math.floor(Date.now() / 1000) + 3600}
      const encode = obj => Buffer.from(JSON.stringify(obj)).toString('base64url')
      const access = [encode({alg: 'HS256',typ: 'JWT'}), encode(payload), nonce()].join('.')
      tokens.set(access, user)
      return Response.json({access_token: access, expires_in: 3600, token_type: 'bearer', user})
    }
    assert.equal(request.method, 'GET')
    assert.equal(url.pathname, '/auth/v1/user')
    const user = tokens.get(request.headers.get('authorization')?.replace(/^Bearer /i, ''))
    return user ? Response.json(user) : Response.json({error: 'invalid_token'}, {status: 401})
  }
}

// Connect only to the test listener. The Host header preserves the worker's
// external issuer. No DNS lookup or TLS termination is part of this test.
function viaHttp(address, url, init) {
  return new Promise((resolve, reject) => {
    const headers = Object.fromEntries(new Headers(init.headers))
    headers.host = url.host
    const send = address.protocol === 'https:' ? sendHttps : sendHttp
    const req = send({...address, path: url.pathname + url.search,
      method: init.method || 'GET', headers, timeout: 10000}, res => {
      const chunks = []
      res.on('data', chunk => chunks.push(chunk))
      res.on('error', reject)
      res.on('end', () => {
        const fields = new Headers()
        for (let i = 0; i < res.rawHeaders.length; i += 2) {
          fields.append(res.rawHeaders[i], res.rawHeaders[i + 1])
        }
        const body = [204, 205, 304].includes(res.statusCode) ? null : Buffer.concat(chunks)
        resolve(new Response(body, {status: res.statusCode, headers: fields}))
      })
    })
    req.on('error', reject)
    req.on('timeout', () => req.destroy(new Error('Local Studio HTTP timeout')))
    req.end(init.body)
  })
}

async function start(t, accounts, {reviewer, reviewSubject, browserTls = false} = {}) {
  const cimdCalls = []
  const directory = identityDirectory(reviewer ? [...accounts, reviewer] : accounts)
  const limits = {global: 1000, peer: 1000, download: 1000, login: 1000, account: 1000, broker: 1000}
  const dir = await mkdtemp(join(tmpdir(), 'worldifact-http-'))
  const filename = join(dir, 'studio.sqlite')
  const socketPath = join(dir, 'studio-store.sock')
  const store = spawn(process.execPath, [fileURLToPath(new URL('../private-store.mjs', import.meta.url)), dir],
    {env: {STUDIO_LIMITS_JSON: JSON.stringify(limits)}, stdio: 'ignore'})
  let mf
  t.after(async () => {
    try { await mf?.dispose() } finally {
      try {
        if (store.exitCode === null && store.signalCode === null) {
          const exited = once(store, 'exit')
          const force = setTimeout(() => store.kill('SIGKILL'), 3000)
          try { store.kill('SIGTERM'); await exited } finally { clearTimeout(force) }
        }
      } finally { await rm(dir, {recursive: true, force: true}) }
    }
  })
  const deadline = Date.now() + 5000
  for (;;) {
    try {
      assert.ok((await stat(socketPath)).isSocket())
      break
    } catch (e) {
      if (store.exitCode !== null) throw new Error('Test SQLite process exited before binding its Unix socket (exit ' + store.exitCode + ')')
      if (e.code !== 'ENOENT' || Date.now() >= deadline) throw e
      await delay(25)
    }
  }
  mf = new Miniflare(convertV4MiniflareOptions({
    host: '127.0.0.1', port: 0, https: browserTls, cf: false, modules: true, compatibilityDate: '2026-09-11', compatibilityFlags: ['global_fetch_strictly_public'],
    script: await readFile(new URL('../dist/studio.mjs', import.meta.url), 'utf8'),
    serviceBindings: {
      PRIVATE_STORE: async request => viaHttp({socketPath}, new URL(request.url), {
        method: request.method, headers: request.headers, body: Buffer.from(await request.arrayBuffer()),
      }),
      STUDIO_IDENTITY_FETCHER: directory,
    },
    bindings: {
      MCP_RESOURCE_URL: resource, PILOT_SUBJECTS: accounts.map(a => a.id).join(','),
      ...(reviewSubject !== undefined ? {STUDIO_REVIEW_SUBJECT: reviewSubject} : {}),
      MCP_OAUTH_CLIENT_ID: client, MCP_OAUTH_REDIRECT_URI: redirect,
      SUPABASE_URL: identityOrigin, SUPABASE_ANON_KEY: 'sb_publishable_' + nonce(),
    },
    outboundService: request => {
      assert.equal(request.url, client)
      assert.equal(request.method, 'GET')
      cimdCalls.push(request.url)
      return Response.json({client_id: client, client_name: 'Local test client',
        redirect_uris: [redirect], grant_types: ['authorization_code'],
        response_types: ['code'], token_endpoint_auth_method: 'none'})
    },
  }))
  const listener = await mf.ready
  assert.equal(listener.hostname, '127.0.0.1')
  const routes = new RegExp(pilotIngressRule('/private/test-studio.sock').path)
  const transport = {hostname: '127.0.0.1', port: listener.port}
  if (browserTls) Object.assign(transport, {protocol: 'https:', rejectUnauthorized: false})
  return {cimdCalls, filename, port: listener.port, fetch: (path, init = {}) => {
    const url = new URL(path, issuer)
    assert.equal(url.origin, issuer)
    assert.ok(routes.test(url.pathname), 'Full-service candidate must route every tested path')
    return viaHttp(transport, url, init)
  }}
}

function browser(fetch) {
  const cookies = new Map()
  return async (path, init = {}) => {
    const headers = new Headers(init.headers)
    if (cookies.size) headers.set('Cookie', [...cookies].map(([key, val]) => key + '=' + val).join('; '))
    const response = await fetch(path, {...init, headers})
    for (const header of response.headers.getSetCookie()) {
      const pair = header.split(';', 1)[0]
      const pos = pair.indexOf('=')
      cookies.set(pair.slice(0, pos), pair.slice(pos + 1))
    }
    return response
  }
}

const form = data => ({method: 'POST', headers: {origin: issuer, 'content-type': 'application/x-www-form-urlencoded'}, body: new URLSearchParams(data).toString()})
const post = (body, headers = {}) => ({method: 'POST', headers: {'content-type': 'application/json', ...headers}, body: JSON.stringify(body)})

function authorizationRequest(state, verifier, overrides = {}) {
  const query = new URLSearchParams({response_type: 'code', client_id: client, redirect_uri: redirect,
    resource, scope, state, code_challenge_method: 'S256', code_challenge: digest(verifier).digest('base64url'),
    ...overrides})
  return '/oauth/authorize?' + query
}

async function connect(studio, user) {
  const browse = browser(studio.fetch)
  const state = nonce(), verifier = nonce()
  const prompt = await browse(authorizationRequest(state, verifier))
  assert.ok([302, 303].includes(prompt.status), 'An unsigned browser must first sign in')
  const login = new URL(prompt.headers.get('location'), issuer)
  assert.equal(login.origin, issuer)
  assert.equal(login.pathname, '/login')
  const page = await browse(login)
  assert.equal(page.status, 200)
  assert.match(await page.text(), /src="\/studio-login\.js"/)
  const script = await browse('/studio-login.js')
  assert.match(script.headers.get('content-type'), /javascript/)
  assert.equal((await browse('/api/account/config')).status, 200)
  const signedIn = await browse('/api/account/login', post({email: user.email, password: user.password}, {origin: issuer}))
  assert.equal(signedIn.status, 200, 'The fixture account signs in through the Studio adapter')

  const consent = await browse(login.searchParams.get('next'))
  assert.equal(consent.status, 200, 'Signing in displays a consent form')
  const html = await consent.text()
  assert.match(html, /studio:samples/)
  const handle = /name="handle" value="([^"]+)"/.exec(html)?.[1]
  assert.ok(handle, 'Consent form must identify the pending request')
  const approved = await browse('/oauth/authorize', form({handle, action: 'approve', scope}))
  assert.ok([302, 303].includes(approved.status), 'Approval redirects back to the client')
  const callback = new URL(approved.headers.get('location'))
  assert.equal(callback.origin + callback.pathname, redirect)
  assert.equal(callback.searchParams.get('state'), state)
  assert.equal(callback.searchParams.get('iss'), issuer)
  const code = callback.searchParams.get('code')
  assert.ok(code)
  const exchange = {grant_type: 'authorization_code', client_id: client, redirect_uri: redirect,
    code, code_verifier: verifier, resource}
  const unverified = await studio.fetch('/oauth/token', form({...exchange, code_verifier: nonce()}))
  assert.equal(unverified.status, 400, 'A different verifier cannot redeem the code')
  assert.equal((await unverified.json()).error, 'invalid_grant')
  const response = await studio.fetch('/oauth/token', form(exchange))
  assert.equal(response.status, 200, 'The CIMD client exchanges the S256-bound code')
  const token = await response.json()
  assert.ok(token.access_token)
  assert.equal(token.token_type.toLowerCase(), 'bearer')
  assert.equal(token.scope, scope)
  assert.equal(token.refresh_token, undefined)
  assert.ok(token.expires_in >= 60 && token.expires_in <= 3600)
  return {browse, token: token.access_token}
}

const samples = [
  ['create_model', {shape: 'tower', width: 80, depth: 40, height: 120}, '760d0d6ddbcf8453e35bfa8380783406c2c605d13af32b8e808a7bb7795e23fd'],
  ['create_world', {terrain: 'island', seed: 42}, '44a0aa8a96f8d39f5434bb7e6ba0bd5886cd39712f4825f1ebe6d051c28b7811'],
  ['create_game', {terrain: 'coast', seed: 42}, '28210595dc2971a246a82a382691b5e82989a140fb06dc0135202280597c295a'],
  ['create_icon', {shape: 'gem', color: 'teal'}, '19790736a7bde345e71ac5d39ab8b2dce0fc9f14f8425506bd09d0e6fe86174d'],
  ['create_model', {shape: 'box', width: 10, depth: 10, height: 10}, '2eabfabc62d69e8ecf6b6a1aac4a1e216d65679fb79c2f7316f8a6c2cbe79285'],
]

test('built Studio worker describes its resource and redirects OAuth errors only to its registered callback', async t => {
  const studio = await start(t, [account('first'), account('second')])
  const discover = await studio.fetch('/.well-known/oauth-authorization-server')
  assert.equal(discover.status, 200)
  const metadata = await discover.json()
  assert.equal(metadata.issuer, issuer)
  assert.equal(metadata.client_id_metadata_document_supported, true)
  assert.deepEqual(metadata.code_challenge_methods_supported, ['S256'])
  const protectedResource = await studio.fetch('/.well-known/oauth-protected-resource/mcp')
  assert.equal(protectedResource.status, 200)
  const description = await protectedResource.json()
  assert.equal(description.resource, resource)
  assert.deepEqual(description.authorization_servers, [issuer])
  assert.deepEqual(description.scopes_supported, [scope])

  const state = nonce(), verifier = nonce()
  const unsupported = await studio.fetch(authorizationRequest(state, verifier, {response_type: 'token'}))
  assert.equal(unsupported.status, 303)
  const callback = new URL(unsupported.headers.get('location'))
  assert.equal(callback.origin + callback.pathname, redirect)
  assert.equal(callback.searchParams.get('iss'), issuer)
  assert.equal(callback.searchParams.get('state'), state)
  assert.equal(callback.searchParams.get('error'), 'unsupported_response_type')
  const unknownCallback = await studio.fetch(authorizationRequest(state, verifier, {redirect_uri: client}))
  assert.equal(unknownCallback.status, 400)
  assert.equal(unknownCallback.headers.get('location'), null)
})

test('built Studio worker issues scoped grants and enforces download ownership and revocation', async t => {
  const accounts = [account('first'), account('second')]
  const studio = await start(t, accounts)
  const rpc = (method, params, token) => studio.fetch('/mcp',
    post({jsonrpc: '2.0', id: 1, method, params}, token ? bearer(token) : {}))
  const call = (sample, token) => rpc('tools/call', {name: sample[0], arguments: sample[1]}, token)
  const anonymous = await call(samples[0])
  assert.equal(anonymous.status, 401)
  const challenge = anonymous.headers.get('www-authenticate')
  assert.match(challenge, /resource_metadata="https:\/\/studio-test\.invalid\/\.well-known\/oauth-protected-resource\/mcp"/)
  assert.match(challenge, /scope="studio:samples"/)
  assert.match(challenge, /error="invalid_token"/)
  assert.match(challenge, /error_description="[^"]+"/)
  assert.deepEqual((await anonymous.json()).result._meta['mcp/www_authenticate'], [challenge])

  const {result: {tools}} = await (await rpc('tools/list', {})).json()
  assert.deepEqual(tools.map(tool => tool.name).sort(), [...new Set(samples.map(sample => sample[0]))].sort())
  for (const tool of tools) {
    assert.deepEqual(tool.annotations, {readOnlyHint: false, idempotentHint: false, destructiveHint: false, openWorldHint: false})
    assert.deepEqual(tool.securitySchemes, [{type: 'oauth2', scopes: [scope]}])
    assert.deepEqual(tool._meta.securitySchemes, tool.securitySchemes)
  }

  const owner = await connect(studio, accounts[0])
  const other = await connect(studio, accounts[1])
  assert.ok(studio.cimdCalls.length > 0, 'Worker read CIMD metadata through its isolated outbound service')
  const handles = new Set()
  for (const sample of [...samples, samples[0]]) {
    const response = await call(sample, owner.token)
    assert.equal(response.status, 200)
    const {result} = await response.json()
    const link = new URL(result.structuredContent.downloadUrl)
    assert.equal(link.origin, issuer)
    assert.match(link.pathname, /^\/download\/[0-9a-f-]{36}$/)
    assert.ok(!handles.has(link.href), 'Every successful call must allocate a fresh handle')
    handles.add(link.href)
    const download = await owner.browse(link)
    assert.equal(download.status, 200)
    assert.match(download.headers.get('cache-control'), /private, no-store/)
    assert.equal(digest(new Uint8Array(await download.arrayBuffer())).digest('hex'), sample[2])
    assert.equal((await other.browse(link)).status, 403)
    assert.equal((await studio.fetch(link, {headers: bearer(other.token)})).status, 403)
    assert.equal((await studio.fetch(link)).status, 401)
  }
  const created = await call(samples[0], other.token)
  assert.equal(created.status, 200)
  const otherLink = (await created.json()).result.structuredContent.downloadUrl
  assert.equal((await owner.browse(otherLink)).status, 403)
  assert.equal((await studio.fetch(otherLink, {headers: bearer(other.token)})).status, 200)

  const audit = new DatabaseSync(studio.filename, {readOnly: true})
  try {
    const rows = audit.prepare("SELECT count(*) AS n, min(expires) AS soonest, max(expires) AS latest FROM kv WHERE key LIKE 'studio-download:%'").get()
    assert.equal(rows.n, handles.size + 1)
    const now = Math.floor(Date.now() / 1000)
    assert.ok(rows.soonest > now && rows.latest <= now + 3600)
  } finally { audit.close() }

  const grants = await owner.browse('/api/mcp/connection')
  assert.equal(grants.status, 200)
  const {grants: [grant]} = await grants.json()
  assert.ok(grant.id)
  const revoked = await owner.browse('/api/mcp/connection', post({grantId: grant.id}, {origin: issuer}))
  assert.ok(revoked.ok)
  assert.equal((await call(samples[0], owner.token)).status, 401)
  assert.equal((await call(samples[0], other.token)).status, 200)
  const priorFile = [...handles][0]
  assert.equal((await studio.fetch(priorFile, {headers: bearer(owner.token)})).status, 401)
  assert.equal((await owner.browse(priorFile)).status, 200, 'Grant revocation preserves the separate owner browser session')
})

test('offline full-service rule leaves listing, private storage and unapproved routes outside its scope', () => {
  const rule = pilotIngressRule('/private/test-studio.sock')
  assert.equal(rule.hostname, 'studio-pilot.worldifact.com')
  const matcher = new RegExp(rule.path)
  for (const path of ['/', '/support', '/health', '/privacy', '/terms', '/assets/runicon.png',
    '/kv', '/claim', '/limit', '/api/account/oauth/google', '/api/account/oauth/callback', '/download/test']) {
    assert.equal(matcher.test(path), false, path)
  }
  assert.throws(() => pilotIngressRule('/private/studio-store.sock'))
})

test('independent sample reviewer signs in from a clean Chromium context', async t => {
  const owners = [account('pilot-one'), account('pilot-two')]
  const reviewer = account('dedicated-review')
  const studio = await start(t, owners, {reviewer, reviewSubject: reviewer.id, browserTls: true})
  const state = nonce(), verifier = nonce()
  const temp = await mkdtemp(join(tmpdir(), 'studio-test-callback-'))
  t.after(() => rm(temp, {recursive: true, force: true}))
  const key = join(temp, 'key.pem'), cert = join(temp, 'cert.pem')
  execFileSync('openssl', ['req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
    '-subj', '/CN=client.example.test', '-keyout', key, '-out', cert], {stdio: 'ignore'})
  let callback
  const receiver = serveHttps({key: await readFile(key), cert: await readFile(cert)}, (req, res) => {
    const target = new URL(req.url, redirect)
    if (req.method !== 'GET' || req.headers.host !== new URL(redirect).host ||
        target.origin + target.pathname !== redirect) return res.writeHead(404).end()
    callback = target
    res.writeHead(200, {'content-type': 'text/html', 'cache-control': 'no-store'}).end('<title>Local test client</title>')
  })
  await new Promise(resolve => receiver.listen(0, '127.0.0.1', resolve))
  t.after(() => { receiver.closeAllConnections(); return new Promise(resolve => receiver.close(resolve)) })
  const executablePath = process.env.STUDIO_TEST_CHROME || '/usr/bin/google-chrome'
  const chrome = await chromium.launch({executablePath, args: ['--no-proxy-server',
    '--host-resolver-rules=MAP studio-test.invalid:443 127.0.0.1:' + studio.port +
    ', MAP client.example.test:443 127.0.0.1:' + receiver.address().port]})
  t.after(() => chrome.close())
  const context = await chrome.newContext({ignoreHTTPSErrors: true})
  assert.equal((await context.cookies()).length, 0)
  await context.route('**/*', route => {
    const url = new URL(route.request().url())
    return url.origin === issuer || url.origin + url.pathname === redirect ? route.continue() : route.abort()
  })
  const page = await context.newPage()
  await page.goto(issuer + authorizationRequest(state, verifier))
  await page.getByLabel('Email', {exact: true}).fill(reviewer.email)
  await page.getByLabel('Password', {exact: true}).fill(reviewer.password)
  await page.getByRole('button', {name: 'Sign in', exact: true}).click()
  const allow = page.getByRole('button', {name: 'Allow Studio samples'})
  await allow.waitFor()
  const consentReply = page.waitForResponse(r => new URL(r.url()).pathname === '/oauth/authorize' && r.request().method() === 'POST')
  await allow.click()
  const decision = await consentReply
  const submittedHeaders = await decision.request().allHeaders()
  assert.ok(submittedHeaders.origin === issuer, 'Native consent form sends the exact issuer origin')
  assert.ok(!submittedHeaders.referer || submittedHeaders.referer === issuer + '/', 'Only the origin may be sent as referrer')
  assert.equal(decision.status(), 303, 'Broker must redirect the normal consent form')

  await page.waitForFunction(() => document.title === 'Local test client')
  assert.ok(callback && callback.searchParams.get('state') === state && callback.searchParams.get('iss') === issuer)
  const exchange = await studio.fetch('/oauth/token', form({grant_type: 'authorization_code',
    client_id: client, redirect_uri: redirect, code: callback.searchParams.get('code'), code_verifier: verifier, resource}))
  assert.equal(exchange.status, 200)
  const token = await exchange.json()
  assert.equal(token.scope, scope)
  const generate = async (access, [name, args]) => {
    const reply = await studio.fetch('/mcp', post({jsonrpc: '2.0', id: 1, method: 'tools/call',
      params: {name, arguments: args}}, bearer(access)))
    assert.equal(reply.status, 200)
    return (await reply.json()).result.structuredContent.downloadUrl
  }
  await page.goto(issuer + '/login')
  const owner = await connect(studio, owners[0])
  for (const sample of samples) {
    const ownFile = await generate(token.access_token, sample)
    const bytes = await page.evaluate(async url => {
      const reply = await fetch(url)
      const digest = await crypto.subtle.digest('SHA-256', await reply.arrayBuffer())
      return {status: reply.status, sha: Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2,'0')).join('')}
    }, ownFile)
    assert.deepEqual(bytes, {status: 200, sha: sample[2]})
    assert.equal((await owner.browse(ownFile)).status, 403)
  }
  const ownerFile = await generate(owner.token, samples[0])
  assert.equal(await page.evaluate(async url => (await fetch(url)).status, ownerFile), 403)
})

test('review access is operator opt-in and a duplicate or malformed subject fails closed', async t => {
  const owners = [account('pilot-one'), account('pilot-two')], reviewer = account('review')
  const studio = await start(t, owners, {reviewer})
  const browse = browser(studio.fetch)
  const prompt = await browse(authorizationRequest(nonce(), nonce()))
  const login = new URL(prompt.headers.get('location'), issuer)
  const signIn = await browse('/api/account/login', post({email: reviewer.email, password: reviewer.password}, {origin: issuer}))
  assert.equal(signIn.status, 200)
  assert.equal((await browse(login.searchParams.get('next'))).status, 403)
  for (const reviewSubject of [owners[0].id, 'invalid']) {
    const invalid = await start(t, owners, {reviewer, reviewSubject})
    assert.equal((await invalid.fetch('/mcp', post({jsonrpc: '2.0', id: 1, method: 'tools/list'}))).status, 503)
  }
})
