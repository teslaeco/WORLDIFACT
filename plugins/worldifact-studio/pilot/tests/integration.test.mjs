import assert from 'node:assert/strict'
import {createHash, randomBytes, randomUUID} from 'node:crypto'
import {readFile} from 'node:fs/promises'
import test from 'node:test'
import {Miniflare, convertV4MiniflareOptions} from 'miniflare'
import {openStore} from '../private-store.mjs'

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

async function start(t, accounts) {
  const cimdCalls = []
  const directory = identityDirectory(accounts)
  const limits = {global: 1000, peer: 1000, download: 1000, login: 1000, account: 1000, broker: 1000}
  const store = openStore(':memory:', limits)
  const mf = new Miniflare(convertV4MiniflareOptions({
    cf: false, modules: true, compatibilityDate: '2026-09-11', compatibilityFlags: ['global_fetch_strictly_public'],
    script: await readFile(new URL('../dist/studio.mjs', import.meta.url), 'utf8'),
    serviceBindings: {PRIVATE_STORE: request => store.fetch(request), STUDIO_IDENTITY_FETCHER: directory},
    bindings: {
      MCP_RESOURCE_URL: resource, PILOT_SUBJECTS: accounts.map(a => a.id).join(','),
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
  t.after(async () => {
    try { await mf.dispose() } finally { store.close() }
  })
  return {cimdCalls, fetch: (path, init = {}) => {
    const url = new URL(path, issuer)
    assert.equal(url.origin, issuer)
    return mf.dispatchFetch(url.href, {...init, redirect: 'manual'})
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
  assert.equal((await browse(login)).status, 200)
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

  const grants = await owner.browse('/api/mcp/connection')
  assert.equal(grants.status, 200)
  const {grants: [grant]} = await grants.json()
  assert.ok(grant.id)
  const revoked = await owner.browse('/api/mcp/connection', post({grantId: grant.id}, {origin: issuer}))
  assert.ok(revoked.ok)
  assert.equal((await call(samples[0], owner.token)).status, 401)
  assert.equal((await call(samples[0], other.token)).status, 200)
})
