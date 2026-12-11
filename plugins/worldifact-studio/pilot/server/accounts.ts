import { safeLoginContinuation } from './loginPage.ts'

// The pilot uses the existing WORLDIFACT provider's password and /user APIs.
// Bind the provider explicitly here. A missing pilot configuration must stay offline.
export interface AccountEnv {
  SUPABASE_URL?: string
  SUPABASE_ANON_KEY?: string
  SUPABASE_GOOGLE_REDIRECT_READY?: string
  STUDIO_GOOGLE_CALLBACK_URL?: string
  STUDIO_IDENTITY_FETCHER?: { fetch: typeof fetch }
}

export interface AccountUser { id: string; email: string; displayName: string }

export class AccountError extends Error {
  status: number
  constructor(message: string, status = 503) {
    super(message)
    this.status = status
  }
}

const ACCESS_COOKIE = '__Host-worldifact-access'
const TOKEN = /^[A-Za-z0-9._~-]{8,3800}$/
const USER_ID = /^[a-f\d]{8}(-[a-f\d]{4}){3}-[a-f\d]{12}$/i
const responseHeaders = {
  'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff',
  'Referrer-Policy': 'no-referrer', Vary: 'Cookie'
}

function provider(env: AccountEnv) {
  const origin = env.SUPABASE_URL
  const key = env.SUPABASE_ANON_KEY
  if (!origin || !/^https:\/\/[a-z0-9]+\.supabase\.co\/?$/.test(origin) ||
      !key || !/^sb_publishable_[a-zA-Z0-9_-]{10,160}$/.test(key))
    throw new AccountError('Studio account sign-in is not configured.')
  return { origin: origin.replace(/\/$/, ''), key }
}

function json(data: unknown, status = 200, cookie?: string) {
  const headers = new Headers(responseHeaders)
  if (cookie) headers.set('Set-Cookie', cookie)
  return Response.json(data, { status, headers })
}

function readCookie(request: Request, name: string) {
  const raw = request.headers.get('Cookie') || ''
  if (raw.length > 12_000) return null
  const entries = raw.split(';').map(entry => entry.trim()).filter(entry => entry.startsWith(name + '='))
  if (entries.length !== 1) return null
  const value = entries[0].slice(name.length + 1)
  return TOKEN.test(value) ? value : null
}

function cookie(name: string, value: string, age: number) {
  return `${name}=${value}; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=${age}`
}

async function objectBody(source: Response | Request, limit: number, status: number): Promise<Record<string, unknown>> {
  const reader = source.body?.getReader()
  const invalid = new AccountError('Invalid account data.', status)
  if (!reader) throw invalid
  const decoder = new TextDecoder()
  let text = '', size = 0
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      size += value.byteLength
      if (size > limit) throw invalid
      text += decoder.decode(value, { stream: true })
    }
    const result = JSON.parse(text + decoder.decode())
    if (!result || typeof result !== 'object' || Array.isArray(result)) throw invalid
    return result
  } catch {
    await reader.cancel().catch(() => {})
    throw invalid
  }
}

function accountUser(raw: unknown): AccountUser {
  if (!raw || typeof raw !== 'object' || !('id' in raw) || typeof raw.id !== 'string' || !USER_ID.test(raw.id) ||
      ('is_anonymous' in raw && raw.is_anonymous === true))
    throw new AccountError('Verified account identity is unavailable.', 403)
  const email = 'email' in raw && typeof raw.email === 'string' ? raw.email.slice(0, 254) : ''
  return { id: raw.id, email, displayName: 'WORLDIFACT participant' }
}

async function upstream(env: AccountEnv, fetcher: typeof fetch, path: string, init: RequestInit, token?: string) {
  const { origin, key } = provider(env)
  const headers = new Headers({ apikey: key, 'Content-Type': 'application/json' })
  if (token) headers.set('Authorization', 'Bearer ' + token)
  // The optional binding lets an isolated test route provider traffic to its local service.
  const send = env.STUDIO_IDENTITY_FETCHER?.fetch.bind(env.STUDIO_IDENTITY_FETCHER) ?? fetcher
  try {
    const reply = await send(origin + '/auth/v1' + path, { ...init, headers, redirect: 'manual', signal: AbortSignal.timeout(25_000) })
    if (reply.status >= 300 && reply.status < 400) {
      await reply.body?.cancel()
      throw new AccountError('Unexpected provider redirect.')
    }
    return reply
  } catch {
    throw new AccountError('Studio account service is temporarily unavailable.')
  }
}

export async function getVerifiedAccount(request: Request, env: AccountEnv, fetcher: typeof fetch = fetch): Promise<AccountUser | null> {
  const token = readCookie(request, ACCESS_COOKIE)
  if (!token) return null
  const reply = await upstream(env, fetcher, '/user', { method: 'GET' }, token)
  if (!reply.ok) {
    await reply.body?.cancel()
    if ([400, 401, 403].includes(reply.status)) return null
    throw new AccountError('Studio could not verify the account.')
  }
  return accountUser(await objectBody(reply, 32_768, 502))
}

async function readSession(reply: Response) {
  const data = await objectBody(reply, 32_768, 502)
  if (typeof data.access_token !== 'string' || !TOKEN.test(data.access_token) || typeof data.expires_in !== 'number' ||
      !Number.isSafeInteger(data.expires_in) || data.expires_in < 1)
    throw new AccountError('Studio received an invalid session.', 502)
  return { user: accountUser(data.user), token: data.access_token, cookie: cookie(ACCESS_COOKIE, data.access_token, Math.min(3600, data.expires_in)) }
}

// Same provider-hosted Google + PKCE flow as the shared accounts service.
// An owner must confirm the literal callback in the provider before enabling it.
const FLOW_COOKIE = '__Host-worldifact-google-flow'
const FLOW_SECONDS = 600
type GoogleFlow = { verifier: string; state: string; next: string; created: number }
function googleCallbackURL(request: Request, env: AccountEnv): string | null {
  const url = new URL(request.url)
  const expected = url.origin + '/api/account/oauth/callback'
  return url.protocol === 'https:' && env.SUPABASE_GOOGLE_REDIRECT_READY === 'true' &&
    env.STUDIO_GOOGLE_CALLBACK_URL === expected ? expected : null
}
function base64url(bytes: Uint8Array) {
  return btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}
async function startGoogle(request: Request, env: AccountEnv, input: Record<string, unknown>) {
  const target = googleCallbackURL(request, env)
  if (!target) throw new AccountError('Google sign-in is awaiting confirmation of the Studio callback.')
  if (Object.keys(input).some(key => key !== 'next')) throw new AccountError('Invalid sign-in request.', 400)
  const flow: GoogleFlow = {
    state: base64url(crypto.getRandomValues(new Uint8Array(32))),
    verifier: base64url(crypto.getRandomValues(new Uint8Array(48))),
    next: safeLoginContinuation(input.next),
    created: Date.now()
  }
  const callback = new URL(target)
  callback.searchParams.set('state', flow.state)
  const authorization = new URL('/auth/v1/authorize', provider(env).origin)
  authorization.searchParams.set('provider', 'google')
  authorization.searchParams.set('redirect_to', callback.href)
  const challenge = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(flow.verifier))
  authorization.searchParams.set('code_challenge', base64url(new Uint8Array(challenge)))
  authorization.searchParams.set('code_challenge_method', 's256')
  const encoded = base64url(new TextEncoder().encode(JSON.stringify(flow)))
  return json({ url: authorization.href }, 200, cookie(FLOW_COOKIE, encoded, FLOW_SECONDS))
}
function readFlow(request: Request): GoogleFlow | null {
  const encoded = readCookie(request, FLOW_COOKIE)
  if (!encoded || !/^[A-Za-z0-9_-]{1,2048}$/.test(encoded)) return null
  try {
    const data = JSON.parse(atob(encoded.replace(/-/g, '+').replace(/_/g, '/')))
    if (typeof data.state !== 'string' || !/^[A-Za-z0-9_-]{43}$/.test(data.state) ||
        typeof data.verifier !== 'string' || !/^[A-Za-z0-9_-]{64}$/.test(data.verifier) ||
        data.next !== safeLoginContinuation(data.next) || !Number.isSafeInteger(data.created) ||
        Date.now() < data.created || Date.now() - data.created > FLOW_SECONDS * 1000) return null
    return data
  } catch { return null }
}
async function finishGoogle(request: Request, env: AccountEnv, fetcher: typeof fetch) {
  if (!googleCallbackURL(request, env)) throw new AccountError('Studio callback is not configured.')
  const url = new URL(request.url), flow = readFlow(request)
  if (!flow || url.searchParams.getAll('state').length !== 1 || url.searchParams.get('state') !== flow.state)
    return json({ error: 'This sign-in request is invalid or expired.' }, 400)
  const cleared = cookie(FLOW_COOKIE, '', 0)
  const codes = url.searchParams.getAll('code')
  if (url.search.length > 2048 || url.searchParams.has('error') || url.searchParams.has('error_code') ||
      codes.length !== 1 || !/^[A-Za-z0-9_-]{12,512}$/.test(codes[0]))
    return json({ error: 'Studio sign-in was not completed.' }, 400, cleared)
  try {
    const reply = await upstream(env, fetcher, '/token?grant_type=pkce', {
      method: 'POST', body: JSON.stringify({ auth_code: codes[0], code_verifier: flow.verifier })
    })
    if (!reply.ok) {
      await reply.body?.cancel()
      return json({ error: 'Studio could not complete the sign-in exchange.' }, reply.status === 429 ? 429 : 401, cleared)
    }
    const session = await readSession(reply)
    const check = new Request(request.url, { headers: { Cookie: ACCESS_COOKIE + '=' + session.token } })
    if ((await getVerifiedAccount(check, env, fetcher))?.id !== session.user.id)
      return json({ error: 'Could not verify the account.' }, 401, cleared)
    const headers = new Headers(responseHeaders)
    headers.set('Location', (flow.next || '/login?signed-in=1') + '#')
    headers.append('Set-Cookie', cleared)
    headers.append('Set-Cookie', session.cookie)
    return new Response(null, { status: 303, headers })
  } catch (error) {
    return json({ error: 'Studio could not complete sign-in.' }, error instanceof AccountError ? error.status : 503, cleared)
  }
}

export async function accountApi(request: Request, env: AccountEnv, fetcher: typeof fetch = fetch): Promise<Response | null> {
  const { pathname, origin } = new URL(request.url)
  if (!pathname.startsWith('/api/account/')) return null
  const action = pathname.slice('/api/account/'.length)
  if (!['config', 'login', 'logout', 'oauth/google', 'oauth/callback'].includes(action)) return json({ error: 'Account route unavailable.' }, 404)
  try {
    if (action === 'oauth/callback') {
      if (request.method !== 'GET') return json({ error: 'Method not allowed.' }, 405)
      return await finishGoogle(request, env, fetcher)
    }
    const method = action === 'config' ? 'GET' : 'POST'
    if (request.method !== method) return json({ error: 'Method not allowed.' }, 405)
    const caller = request.headers.get('Origin')
    if ((method === 'POST' && caller !== origin) || (caller && caller !== origin) || request.headers.get('Sec-Fetch-Site') === 'cross-site')
      return json({ error: 'Same-origin account request required.' }, 403)
    provider(env)
    if (action === 'config') return json({ configured: true, methods: googleCallbackURL(request, env) ? ['email', 'google'] : ['email'] })
    if (action === 'logout') {
      const token = readCookie(request, ACCESS_COOKIE)
      if (token) {
        const reply = await upstream(env, fetcher, '/logout?scope=local', { method: 'POST' }, token)
        await reply.body?.cancel()
        if (!reply.ok && ![401, 403].includes(reply.status)) throw new AccountError('Studio could not complete sign-out.')
      }
      return json({ user: null }, 200, cookie(ACCESS_COOKIE, '', 0))
    }
    if (request.headers.get('Content-Type')?.toLowerCase().split(';')[0].trim() !== 'application/json')
      return json({ error: 'Use application/json.' }, 415)
    const input = await objectBody(request, 4096, 400)
    if (action === 'oauth/google') return await startGoogle(request, env, input)
    const { email, password } = input
    if (typeof email !== 'string' || email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim()) ||
        typeof password !== 'string' || password.length < 1 || password.length > 128)
      return json({ error: 'Enter an email address and password.' }, 400)
    const reply = await upstream(env, fetcher, '/token?grant_type=password', {
      method: 'POST', body: JSON.stringify({ email: email.trim(), password })
    })
    if (!reply.ok) {
      await reply.body?.cancel()
      if (reply.status === 429) return json({ error: 'Too many sign-in requests.' }, 429)
      if (reply.status >= 500) throw new AccountError('Studio account service is temporarily unavailable.')
      return json({ error: 'Studio sign-in failed.' }, 401)
    }
    const session = await readSession(reply)
    return json({ signedIn: true }, 200, session.cookie)
  } catch (error) {
    const known = error instanceof AccountError
    return json({ error: known ? error.message : 'Studio account service is unavailable.' }, known ? error.status : 503)
  }
}
