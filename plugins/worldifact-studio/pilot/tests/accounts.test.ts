import test from 'node:test'
import assert from 'node:assert/strict'
import { accountApi, getVerifiedAccount, type AccountEnv } from '../server/accounts.ts'
import { loginPage, loginScript } from '../server/loginPage.ts'

const studio = 'https://studio.example.test'
const provider = 'https://fixture.supabase.co'
const email = 'participant@example.test'
const sessionCookie = '__Host-worldifact-access'
const loginURL = studio + '/api/account/login'

function login(origin = studio) {
  return new Request(loginURL, {
    method: 'POST', headers: { Origin: origin, 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password: crypto.randomUUID() })
  })
}

test('Studio requires explicit identity configuration and same-origin sign-in', async () => {
  const unexpected = () => { throw new Error('Unexpected provider request') }
  for (const env of [{}, { SUPABASE_URL: provider }, { SUPABASE_URL: provider + '/extra', SUPABASE_ANON_KEY: 'sb_publishable_' + crypto.randomUUID() }]) {
    const reply = await accountApi(login(), env, unexpected)
    assert.equal(reply?.status, 503)
    assert.match(await reply!.text(), /not configured/)
  }
  assert.equal((await accountApi(login('https://other.example.test'), {}, unexpected))?.status, 403)
  const absent = new Request(studio, { headers: { Cookie: sessionCookie + '=ambiguous-one; ' + sessionCookie + '=ambiguous-two' } })
  assert.equal(await getVerifiedAccount(absent, {}, unexpected), null)
})

test('login installs only the host access cookie and lookup verifies its subject with the configured provider', async () => {
  const token = crypto.randomUUID(), user = { id: crypto.randomUUID(), email }
  const routes: string[] = []
  const env: AccountEnv = {
    SUPABASE_URL: provider, SUPABASE_ANON_KEY: 'sb_publishable_' + crypto.randomUUID(),
    STUDIO_IDENTITY_FETCHER: { async fetch(input, init) {
      const url = new URL(String(input))
      assert.equal(url.origin, provider)
      assert.equal(init?.redirect, 'manual')
      routes.push(url.pathname + url.search)
      if (url.pathname === '/auth/v1/token') return Response.json({ access_token: token, expires_in: 3600, user })
      assert.equal(new Headers(init?.headers).get('Authorization'), 'Bearer ' + token)
      return Response.json(user)
    } }
  }
  const reply = await accountApi(login(), env)
  assert.equal(reply?.status, 200)
  const cookies = reply!.headers.getSetCookie()
  assert.equal(cookies.length, 1)
  assert.equal(cookies[0], sessionCookie + '=' + token + '; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=3600')
  assert.deepEqual(await reply!.json(), { signedIn: true })
  const authenticated = new Request(studio, { headers: { Cookie: cookies[0].split(';')[0] } })
  assert.equal((await getVerifiedAccount(authenticated, env))?.id, user.id)
  assert.deepEqual(routes, ['/auth/v1/token?grant_type=password', '/auth/v1/user'])
})

test('login resumes only one broker continuation on the Studio origin', async () => {
  const continuation = '/oauth/authorize?continuation=' + 'a'.repeat(43)
  async function page(values: string[]) {
    const url = new URL('/login', studio)
    for (const value of values) url.searchParams.append('next', value)
    const reply = loginPage(new Request(url))
    assert.match(reply.headers.get('Content-Security-Policy')!, /form-action 'self'/)
    assert.equal(reply.headers.get('Referrer-Policy'), 'no-referrer')
    return reply.text()
  }
  assert.ok((await page([continuation])).includes('data-next="' + continuation + '"'))
  for (const values of [[], ['https://other.example.test/'], [continuation, continuation]]) {
    assert.match(await page(values), /data-next=""/)
  }
  assert.ok(loginScript().headers.get('Content-Type')?.startsWith('text/javascript'))
})

test('Google sign-in requires a confirmed callback and returns to a verified continuation after PKCE', async () => {
  const subject = { id: crypto.randomUUID(), email }
  const accessToken = crypto.randomUUID(), authorizationCode = crypto.randomUUID()
  const next = '/oauth/authorize?continuation=' + 'b'.repeat(43)
  const callback = studio + '/api/account/oauth/callback'
  const routes: string[] = []
  let challenge = ''
  const env: AccountEnv = {
    SUPABASE_URL: provider, SUPABASE_ANON_KEY: 'sb_publishable_' + crypto.randomUUID(),
    STUDIO_IDENTITY_FETCHER: { async fetch(input, init) {
      const url = new URL(String(input))
      routes.push(url.pathname)
      assert.equal(url.origin, provider)
      if (url.pathname === '/auth/v1/token') {
        assert.equal(url.searchParams.get('grant_type'), 'pkce')
        const payload = JSON.parse(String(init?.body))
        assert.equal(payload.auth_code, authorizationCode)
        assert.equal(Buffer.from(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(payload.code_verifier))).toString('base64url'), challenge)
        return Response.json({ user: subject, access_token: accessToken, expires_in: 300 })
      }
      assert.equal(new Headers(init?.headers).get('Authorization'), 'Bearer ' + accessToken)
      return Response.json(subject)
    } }
  }
  const start = () => accountApi(new Request(studio + '/api/account/oauth/google', {
    method: 'POST', headers: { Origin: studio, 'Content-Type': 'application/json' }, body: JSON.stringify({ next })
  }), env)
  const methods = async () => (await (await accountApi(new Request(studio + '/api/account/config'), env))!.json()).methods
  assert.deepEqual(await methods(), ['email'])
  assert.match(await loginPage(new Request(studio + '/login')).text(), /id="google" hidden/)
  assert.equal((await start())?.status, 503)
  env.SUPABASE_GOOGLE_REDIRECT_READY = 'true'
  env.STUDIO_GOOGLE_CALLBACK_URL = 'https://other.example.test/api/account/oauth/callback'
  assert.deepEqual(await methods(), ['email'])
  env.STUDIO_GOOGLE_CALLBACK_URL = callback
  assert.deepEqual(await methods(), ['email', 'google'])
  const started = (await start())!
  assert.equal(started.status, 200)
  const cookies = started.headers.getSetCookie()[0].split(';')[0]
  const authorize = new URL((await started.json()).url)
  assert.equal(authorize.origin, provider)
  assert.equal(authorize.searchParams.get('provider'), 'google')
  assert.equal(authorize.searchParams.get('code_challenge_method'), 's256')
  challenge = authorize.searchParams.get('code_challenge')!
  const target = new URL(authorize.searchParams.get('redirect_to')!)
  assert.equal(target.origin + target.pathname, callback)
  target.searchParams.set('code', authorizationCode)
  assert.equal((await accountApi(new Request(target), env))?.status, 400)
  const mismatch = new URL(target)
  mismatch.searchParams.set('state', crypto.randomUUID())
  assert.equal((await accountApi(new Request(mismatch, { headers: { Cookie: cookies } }), env))?.status, 400)
  assert.deepEqual(routes, [])
  const verified = (await accountApi(new Request(target, { headers: { Cookie: cookies } }), env))!
  assert.equal(verified.status, 303)
  assert.equal(verified.headers.get('Location'), next + '#')
  assert.ok(verified.headers.getSetCookie().some(value => value.startsWith(sessionCookie + '=' + accessToken + '; ')))
  assert.deepEqual(routes, ['/auth/v1/token','/auth/v1/user'])
})
