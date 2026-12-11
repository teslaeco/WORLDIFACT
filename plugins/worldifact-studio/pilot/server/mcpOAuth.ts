import type { AuthRequest, OAuthAuthorizationServer } from '@cloudflare/workers-oauth-provider'
import { AccountError, getVerifiedAccount, type AccountEnv } from './accounts.ts'

const scope = 'studio:samples'
const loginCookie = '__Host-worldifact-studio-login'
const accessCookie = '__Host-worldifact-access'
const uuid = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/
const handleFormat = /^[A-Za-z0-9_-]{43}$/
const now = () => Math.floor(Date.now() / 1000)

export interface McpOAuthEnv extends AccountEnv {
  MCP_RESOURCE_URL: string
  MCP_OAUTH_CLIENT_ID?: string
  MCP_OAUTH_REDIRECT_URI?: string
  PILOT_SUBJECTS: string
  STUDIO_REVIEW_SUBJECT?: string
  OAUTH_KV: KVNamespace
  STUDIO_CLAIMS: Fetcher
  ACCOUNT_LIMITER?: { limit(input: { key: string }): Promise<{ success: boolean }> }
}
export type McpOAuthContext = ExecutionContext
type Provider = OAuthAuthorizationServer<McpOAuthEnv>
type GrantProps = { userId: string; accessToken: string; expiresAt: number }

type Audience = Pick<McpOAuthEnv, 'PILOT_SUBJECTS' | 'STUDIO_REVIEW_SUBJECT'>

export function studioSubjects(env: Audience): string[] | null {
  const owners = (env.PILOT_SUBJECTS || '').split(',')
  if (owners.length !== 2 || new Set(owners).size !== 2 || !owners.every(id => uuid.test(id))) return null
  const reviewer = env.STUDIO_REVIEW_SUBJECT
  if (reviewer === undefined) return owners
  if (typeof reviewer !== 'string' || !uuid.test(reviewer) || owners.includes(reviewer)) return null
  return [...owners, reviewer]
}

export function approved(env: McpOAuthEnv, subject: string) {
  return studioSubjects(env)?.includes(subject) === true
}

export function mcpOAuthBrokerConfig(env: McpOAuthEnv) {
  const url = new URL(env.MCP_RESOURCE_URL)
  if (url.protocol !== 'https:' || url.username || url.password || url.pathname !== '/mcp' ||
      url.search || url.hash || url.href !== env.MCP_RESOURCE_URL) {
    throw new AccountError('Invalid Studio resource configuration.', 503)
  }
  return { issuer: url.origin, resource: url.href }
}

function clientPair(env: McpOAuthEnv) {
  function https(value: string | undefined) {
    if (!value) return false
    const url = URL.canParse(value) && new URL(value)
    return url && url.protocol === 'https:' && url.href === value && !url.username && !url.password && !url.hash
  }
  if (!https(env.MCP_OAUTH_CLIENT_ID) || !https(env.MCP_OAUTH_REDIRECT_URI)) {
    throw new AccountError('Studio client registration is pending.', 503)
  }
  return { clientId: env.MCP_OAUTH_CLIENT_ID!, redirectUri: env.MCP_OAUTH_REDIRECT_URI! }
}

function cookieValue(request: Request, name: string) {
  const matches = (request.headers.get('cookie') || '').split(';')
    .map(part => part.trim()).filter(part => part.startsWith(name + '='))
  return matches.length === 1 ? matches[0].slice(name.length + 1) : ''
}

function exactScope(scopes: string[]) {
  return scopes.length === 1 && scopes[0] === scope
}

function verifiedSource(request: Request, env: McpOAuthEnv, token: string, fetcher: typeof fetch) {
  const internal = new Request(new URL('/api/account/session', request.url), {
    headers: { Cookie: accessCookie + '=' + token },
  })
  return getVerifiedAccount(internal, env, fetcher)
}

async function browserSession(request: Request, env: McpOAuthEnv, fetcher: typeof fetch) {
  const token = cookieValue(request, accessCookie)
  if (!/^[A-Za-z0-9._~-]{8,3800}$/.test(token)) return null
  const user = await verifiedSource(request, env, token, fetcher)
  if (!user) return null
  if (!approved(env, user.id)) throw new AccountError('This account is outside the Studio pilot.', 403)
  // The issuer verified this exact token above. Its expiry can only shorten the Studio grant.
  let exp: number
  try {
    const encoded = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')
    exp = JSON.parse(atob(encoded + '='.repeat((4 - encoded.length % 4) % 4))).exp
  } catch { throw new AccountError('Refresh your WORLDIFACT session.', 401) }
  if (!Number.isSafeInteger(exp) || exp <= now() + 90) throw new AccountError('Refresh your WORLDIFACT session.', 401)
  return { user, props: { userId: user.id, accessToken: token, expiresAt: Math.min(exp, now() + 3600) } }
}

async function digest(value: string) {
  const bytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(value))
  return Array.from(new Uint8Array(bytes), byte => byte.toString(16).padStart(2, '0')).join('')
}

// The private store performs an atomic, expiring put-if-absent across worker isolates.
async function claim(env: McpOAuthEnv, key: string) {
  const response = await env.STUDIO_CLAIMS.fetch('https://studio-claims.invalid/', {
    method: 'POST', body: await digest(key),
  })
  if (response.status === 409) return false
  if (response.status !== 204) throw new AccountError('Studio transaction store unavailable.', 503)
  return true
}

async function provider(env: McpOAuthEnv) {
  const { issuer, resource } = mcpOAuthBrokerConfig(env)
  const { OAuthAuthorizationServer, OAuthError } = await import('@cloudflare/workers-oauth-provider')
  return new OAuthAuthorizationServer<McpOAuthEnv>({
    issuer, resources: [resource], defaultResource: resource, scopesSupported: [scope],
    authorizeEndpoint: '/oauth/authorize', tokenEndpoint: '/oauth/token',
    clientIdMetadataDocumentEnabled: true, cookiePrefix: '__Host-worldifact-studio-',
    accessTokenTTL: 3600, refreshTokenTTL: 0, allowTokenExchangeGrant: false,
    async tokenExchangeCallback(exchange) {
      const props = exchange.props as GrantProps
      if (exchange.grantType !== 'authorization_code' || exchange.clientId !== clientPair(env).clientId ||
          exchange.resource !== resource || !approved(env, exchange.userId) || props?.userId !== exchange.userId ||
          !Number.isSafeInteger(props.expiresAt) || !exactScope(exchange.scope) || !exactScope(exchange.requestedScope)) {
        throw new OAuthError('invalid_grant', { description: 'Reconnect your Studio account.' })
      }
      const lifetime = Math.min(3600, props.expiresAt - now() - 5)
      if (lifetime < 60) throw new OAuthError('invalid_grant', { description: 'Reconnect your Studio account.' })
      // The provider has already verified the code, audience, redirect URI and S256 verifier.
      if (!await claim(env, 'exchange:' + exchange.grantId)) throw new OAuthError('invalid_grant', { description: 'Reconnect your Studio account.' })
      return { accessTokenTTL: lifetime, refreshTokenTTL: 0 }
    },
  })
}

export async function getMcpOAuthSession(request: Request, env: McpOAuthEnv, fetcher: typeof fetch = fetch) {
  const { issuer, resource } = mcpOAuthBrokerConfig(env)
  const match = /^Bearer ([A-Za-z0-9:_-]{20,512})$/i.exec(request.headers.get('authorization') || '')
  if (!match || new URL(request.url).origin !== issuer) return null
  const token = await (await provider(env)).validateToken<GrantProps>(resource, match[1], env)
  if (!token || token.clientId !== clientPair(env).clientId || !exactScope(token.scope) ||
      token.audience !== resource || !approved(env, token.userId) || token.props?.userId !== token.userId ||
      !Number.isSafeInteger(token.props.expiresAt) || Math.min(token.expiresAt, token.props.expiresAt) <= now()) return null
  const user = await verifiedSource(request, env, token.props.accessToken, fetcher)
  return user?.id === token.userId ? { user, scopes: token.scope } : null
}

function json(data: unknown, status = 200) {
  return Response.json(data, { status, headers: { 'Cache-Control': 'private, no-store' } })
}

function sameOrigin(request: Request, issuer: string) {
  if (request.headers.get('origin') !== issuer || request.headers.get('sec-fetch-site') === 'cross-site') {
    throw new AccountError('This action must originate from Studio.', 403)
  }
}

function uniqueFields(params: URLSearchParams) {
  if (new Set(params.keys()).size !== params.size) throw new AccountError('Duplicate OAuth parameter.', 400)
}

function checkAuthorization(auth: AuthRequest, env: McpOAuthEnv) {
  const pair = clientPair(env)
  if (auth.issuer !== mcpOAuthBrokerConfig(env).issuer || auth.clientId !== pair.clientId ||
      auth.redirectUri !== pair.redirectUri || auth.resource !== env.MCP_RESOURCE_URL ||
      auth.responseType !== 'code' || auth.codeChallengeMethod !== 'S256' ||
      !handleFormat.test(auth.codeChallenge || '') || !exactScope(auth.scope)) {
    throw new AccountError('Unsupported Studio authorization request.', 400)
  }
}

function escapeHtml(text: string) {
  const entities: Record<string, string> = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }
  return text.replace(/[&<>"']/g, char => entities[char])
}

async function showConsent(request: Request, env: McpOAuthEnv, oauth: Provider, fetcher: typeof fetch) {
  const url = new URL(request.url)
  const { clientId, redirectUri } = clientPair(env)
  const helpers = oauth.getOAuthApi(env)
  const headers = new Headers({ 'Cache-Control': 'private, no-store', 'Referrer-Policy': 'no-referrer' })
  uniqueFields(url.searchParams)
  let auth: AuthRequest
  const continuation = url.searchParams.get('continuation')
  let pendingKey: string | undefined
  if (continuation !== null) {
    if (url.searchParams.size !== 1 || !handleFormat.test(continuation) || cookieValue(request, loginCookie) !== continuation) {
      throw new AccountError('Restart the Studio connection in your browser.', 400)
    }
    pendingKey = 'studio:login:' + await digest(continuation)
    const pending = await env.OAUTH_KV.get<AuthRequest>(pendingKey, 'json')
    if (!pending) throw new AccountError('The sign-in request expired.', 400)
    auth = pending
  } else {
    if (url.href.length > 4096 || url.searchParams.get('client_id') !== clientId ||
        url.searchParams.get('redirect_uri') !== redirectUri || url.searchParams.get('resource') !== env.MCP_RESOURCE_URL) {
      throw new AccountError('Unrecognized Studio client, callback or resource.', 400)
    }
    auth = await helpers.parseAuthRequest(request)
    if (!exactScope(auth.scope)) {
      const { authorizationErrorRedirect } = await import('@cloudflare/workers-oauth-provider')
      headers.set('Location', authorizationErrorRedirect(auth, 'invalid_scope', 'Studio requires the studio:samples scope.'))
      return new Response(null, { status: 303, headers })
    }
  }
  checkAuthorization(auth, env)
  const session = await browserSession(request, env, fetcher)
  if (!session) {
    const handle = continuation || btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(32))))
      .replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
    if (!continuation) {
      await env.OAUTH_KV.put('studio:login:' + await digest(handle), JSON.stringify(auth), { expirationTtl: 600 })
      headers.append('Set-Cookie', loginCookie + '=' + handle + '; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=600')
    }
    headers.set('Location', '/login?next=' + encodeURIComponent('/oauth/authorize?continuation=' + handle))
    return new Response(null, { status: 303, headers })
  }
  if (pendingKey) {
    await env.OAUTH_KV.delete(pendingKey)
    headers.append('Set-Cookie', loginCookie + '=; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=0')
  }
  const transaction = await helpers.beginConsent(auth)
  await env.OAUTH_KV.put('studio:consent:' + await digest(transaction.handle), session.user.id, { expirationTtl: 600 })
  for (const cookie of transaction.headers.getSetCookie()) headers.append('Set-Cookie', cookie)
  headers.set('Content-Type', 'text/html; charset=utf-8')
  // A no-referrer document can send Origin: null on its native POST. Send
  // only the HTTPS origin, never the continuation URL, and still require
  // the exact issuer in decideConsent.
  headers.set('Referrer-Policy', 'strict-origin')
  // Chromium checks form-action on the consent POST's redirect as well.
  // Keep the callback's query out of the policy and delimiters inside its path.
  const callback = new URL(redirectUri)
  const callbackPath = callback.pathname.replace(/['*,;]/g, c => '%' + c.charCodeAt(0).toString(16))
  headers.set('Content-Security-Policy', `default-src 'none'; form-action 'self' ${callback.origin}${callbackPath}; base-uri 'none'; frame-ancestors 'none'`)
  headers.set('X-Content-Type-Options', 'nosniff')
  const page = `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Connect WORLDIFACT Studio</title><main><h1>Connect WORLDIFACT Studio</h1>
<p>Signed in as ${escapeHtml(session.user.email || session.user.displayName)}. Allow ${escapeHtml(new URL(clientId).host)} to create Studio samples and download them on your behalf?</p>
<p>The connection lasts up to one hour. Return address: ${escapeHtml(redirectUri)}</p>
<form method="post" action="/oauth/authorize"><input type="hidden" name="handle" value="${escapeHtml(transaction.handle)}">
<input type="hidden" name="scope" value="studio:samples"><button name="action" value="approve">Allow Studio samples</button>
<button name="action" value="deny">Deny</button></form></main></html>`
  return new Response(page, { headers })
}

async function decideConsent(request: Request, env: McpOAuthEnv, oauth: Provider, fetcher: typeof fetch) {
  sameOrigin(request, mcpOAuthBrokerConfig(env).issuer)
  const form = await fields(request)
  const handle = form.get('handle') || ''
  const decision = form.get('action')
  if (!handle || handle.length > 256 || !['approve', 'deny'].includes(decision || '') ||
      [...form.keys()].some(key => !['action', 'handle', 'scope'].includes(key))) throw new AccountError('Invalid consent decision.', 400)
  const session = await browserSession(request, env, fetcher)
  if (!session) throw new AccountError('Sign in before approving Studio.', 401)
  const key = 'studio:consent:' + await digest(handle)
  if (await env.OAUTH_KV.get(key) !== session.user.id) throw new AccountError('The consent request expired or the account changed.', 400)
  const helpers = oauth.getOAuthApi(env)
  if (decision === 'deny') {
    const denied = await helpers.denyConsent(request, handle)
    if (!await claim(env, key)) throw new AccountError('Consent already completed.', 400)
    await env.OAUTH_KV.delete(key)
    return new Response(null, { status: 303, headers: denied.headers })
  }
  if (form.get('scope') !== scope) throw new AccountError('Invalid Studio scope.', 400)
  const granted = await helpers.approveConsent(request, handle, { scope: [scope] })
  checkAuthorization(granted.request, env)
  if (!await claim(env, key)) throw new AccountError('Consent already completed.', 400)
  const result = await helpers.completeAuthorization({ request: granted.request, userId: session.user.id,
    scope: [scope], props: session.props, metadata: { expiresAt: session.props.expiresAt } })
  await env.OAUTH_KV.delete(key)
  granted.headers.set('Location', result.redirectTo)
  return new Response(null, { status: 303, headers: granted.headers })
}

async function fields(request: Request) {
  if (request.headers.get('content-type')?.split(';')[0].trim() !== 'application/x-www-form-urlencoded') {
    throw new AccountError('A form-encoded request is required.', 400)
  }
  // The shared entry point has already bounded the request body to 8192 bytes.
  const form = new URLSearchParams(await request.text())
  uniqueFields(form)
  return form
}

async function connections(request: Request, env: McpOAuthEnv, oauth: Provider, fetcher: typeof fetch) {
  const session = await browserSession(request, env, fetcher)
  if (!session) throw new AccountError('Sign in to manage Studio connections.', 401)
  const helpers = oauth.getOAuthApi(env)
  if (request.method === 'GET') {
    const grants = await helpers.listUserGrants(session.user.id, { limit: 100 })
    return json({ grants: grants.items.filter(grant => grant.resource === env.MCP_RESOURCE_URL &&
      grant.clientId === clientPair(env).clientId).map(grant => ({ id: grant.id, scopes: grant.scope })) })
  }
  if (request.method !== 'POST') return json({ error: 'method_not_allowed' }, 405)
  sameOrigin(request, mcpOAuthBrokerConfig(env).issuer)
  if (request.headers.get('content-type')?.split(';')[0].trim() !== 'application/json') throw new AccountError('JSON required.', 400)
  const input = await request.json().catch(() => null) as { grantId?: unknown } | null
  if (typeof input?.grantId !== 'string' || !/^[A-Za-z0-9_-]{8,180}$/.test(input.grantId)) throw new AccountError('Invalid grant.', 400)
  await helpers.revokeGrant(input.grantId, session.user.id)
  return json({ revoked: true })
}

export async function handleMcpOAuth(request: Request, env: McpOAuthEnv, fetcher: typeof fetch, context: McpOAuthContext) {
  const { origin, pathname } = new URL(request.url)
  if (!['/.well-known/oauth-authorization-server', '/oauth/authorize', '/oauth/token', '/api/mcp/connection'].includes(pathname)) return null
  try {
    if (origin !== mcpOAuthBrokerConfig(env).issuer) return json({ error: 'invalid_request' }, 400)
    const oauth = await provider(env)
    if (pathname === '/.well-known/oauth-authorization-server') {
      const result = await oauth.fetch(request, env, context)
      if (request.method !== 'GET' || !result.ok) return result
      const metadata = await result.json() as Record<string, unknown>
      metadata.grant_types_supported = ['authorization_code']
      metadata.token_endpoint_auth_methods_supported = ['none']
      return Response.json(metadata, { headers: result.headers })
    }
    if (pathname === '/api/mcp/connection') return await connections(request, env, oauth, fetcher)
    const pair = clientPair(env)
    if (pathname === '/oauth/authorize') {
      if (request.method === 'GET') return await showConsent(request, env, oauth, fetcher)
      if (request.method === 'POST') return await decideConsent(request, env, oauth, fetcher)
      return json({ error: 'method_not_allowed' }, 405)
    }
    if (request.method === 'OPTIONS') return await oauth.fetch(request, env, context)
    if (request.method !== 'POST') return json({ error: 'method_not_allowed' }, 405)
    const form = await fields(request.clone())
    if (request.headers.has('authorization') || form.has('client_secret') || form.has('client_assertion') || form.get('client_id') !== pair.clientId) {
      return json({ error: 'invalid_client' }, 401)
    }
    // A revocation request names its token and client, without a grant_type.
    if (!form.has('token') || form.has('grant_type')) {
      if (form.has('scope') && form.get('scope') !== scope) return json({ error: 'invalid_scope' }, 400)
      if (form.get('grant_type') !== 'authorization_code') return json({ error: 'unsupported_grant_type' }, 400)
      if (form.get('redirect_uri') !== pair.redirectUri || (form.has('resource') && form.get('resource') !== env.MCP_RESOURCE_URL)) {
        return json({ error: 'invalid_grant' }, 400)
      }
    }
    return await oauth.fetch(request, env, context)
  } catch (error) {
    if (error instanceof AccountError) return json({ error: error.message }, error.status)
    if (error instanceof Error && error.name === 'AuthorizationError') {
      const { AuthorizationError } = await import('@cloudflare/workers-oauth-provider')
      if (error instanceof AuthorizationError && pathname === '/oauth/authorize' &&
          error.redirectUri === env.MCP_OAUTH_REDIRECT_URI && error.redirectTo) {
        return new Response(null, { status: 303, headers: {
          Location: error.redirectTo, 'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer',
        } })
      }
      return json({ error: 'invalid_request' }, 400)
    }
    return json({ error: 'temporarily_unavailable' }, 503)
  }
}
