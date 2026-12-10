const headers = {
  'Cache-Control': 'private, no-store', 'Referrer-Policy': 'no-referrer',
  'X-Content-Type-Options': 'nosniff', 'X-Frame-Options': 'DENY'
}

export function safeLoginContinuation(value: unknown): string {
  return typeof value === 'string' && /^\/oauth\/authorize\?continuation=[A-Za-z0-9_-]{43}$/.test(value) ? value : ''
}

export function loginPage(request: Request) {
  const values = new URL(request.url).searchParams.getAll('next')
  // Only resume the broker's opaque, cookie-bound continuation.
  const next = values.length === 1 ? safeLoginContinuation(values[0]) : ''
  return new Response(`<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sign in · WORLDIFACT Studio</title>
<style>body{max-width:28rem;margin:3rem auto;padding:0 1.25rem;font:1rem/1.6 system-ui;color:#202b28;background:#f8f6f0}label,input,button{display:block}input,button{box-sizing:border-box;font:inherit;padding:.45rem;width:100%}input{margin-bottom:1rem}button{background:#224b40;color:white;border:0}[hidden]{display:none}button:focus-visible,input:focus-visible{outline:2px solid #224b40;outline-offset:3px}</style>
<script src="/studio-login.js" defer></script></head><body><main>
<h1>Sign in to WORLDIFACT Studio</h1>
<p>Use your existing WORLDIFACT account. Studio is available to approved pilot participants.</p>
<form action="/api/account/login" method="post" data-next="${next}">
<label for="email">Email</label><input id="email" name="email" type="email" autocomplete="username" maxlength="254" required>
<label for="password">Password</label><input id="password" name="password" type="password" autocomplete="current-password" maxlength="128" required>
<button>Sign in</button></form>
<button type="button" id="google" hidden>Continue with Google</button>
<p id="status" role="status"></p><noscript>Enable JavaScript to sign in.</noscript>
</main></body></html>`, { headers: {
    ...headers, 'Content-Type': 'text/html; charset=utf-8',
    'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
  } })
}

export function loginScript() {
  return new Response(`const form = document.querySelector('form')
const status = document.getElementById('status')
const google = document.getElementById('google')
fetch('/api/account/config', {credentials: 'same-origin', redirect: 'error'})
  .then(async reply => {
    if (reply.ok) google.hidden = !(await reply.json()).methods.includes('google')
  }).catch(() => {})
google.addEventListener('click', async () => {
  google.disabled = true
  try {
    const reply = await fetch('/api/account/oauth/google', {
      method: 'POST', credentials: 'same-origin', redirect: 'error',
      headers: {'Content-Type': 'application/json'}, body: JSON.stringify({next: form.dataset.next})
    })
    if (!reply.ok) throw new Error()
    location.assign((await reply.json()).url)
  } catch {
    status.textContent = 'Google sign-in is unavailable. Try again later.'
    google.disabled = false
  }
})
form.addEventListener('submit', async event => {
  event.preventDefault()
  const button = form.querySelector('button')
  if (button.disabled) return
  button.disabled = true
  status.textContent = 'Signing in…'
  try {
    const {email, password} = form.elements
    const reply = await fetch('/api/account/login', {
      method: 'POST', credentials: 'same-origin', redirect: 'error',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({email: email.value, password: password.value})
    })
    password.value = ''
    if (!reply.ok) {
      status.textContent = reply.status === 401 ? 'Check your email and password.' : 'Sign-in is unavailable. Try again later.'
      return
    }
    if (form.dataset.next) location.replace(form.dataset.next)
    else status.textContent = 'Signed in. Return to your Studio connection.'
  } catch {
    status.textContent = 'Could not reach Studio. Try again later.'
  } finally {
    button.disabled = false
  }
})
`, { headers: { ...headers, 'Content-Type': 'text/javascript; charset=utf-8' } })
}
