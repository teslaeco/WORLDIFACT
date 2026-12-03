import test from 'node:test'
import assert from 'node:assert/strict'
import { access, mkdtemp, readFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { createServer } from 'node:http'
import { execFile } from 'node:child_process'
import { promisify } from 'node:util'

const run = promisify(execFile)
const root = new URL('../public/tools/kalkulator-81632/', import.meta.url)
const exercise = `
const id = key => document.getElementById(key)
function mode(value) { id('mode').value = value; id('mode').dispatchEvent(new Event('change')) }
function fill(key, value) { id(key).value = value; id(key).dispatchEvent(new Event('input', {bubbles:true})) }
function check(key, text) {
  if (!id(key).textContent.replace(/\\s/g, '').includes(text.replace(/\\s/g, ''))) throw Error(key + ': ' + id(key).textContent)
}
window.addEventListener('load', () => {
  try {
    check('answer', '2551 pełnych grup')
    id('presets').querySelector('button:last-child').click()
    check('answer', '19 pełnych grup'); check('details', '288')
    mode('hierarchy'); check('answer', '4864 pełnych ekip'); check('details', '3808')
    mode('liquid'); check('answer', '19,9296875 l na naczynie')
    mode('cuts'); check('answer', '16 szt.'); fill('scope','total'); check('answer', '9 szt.')
    mode('balance'); fill('n','5'); fill('d','2'); check('details','Grupy po 3 os.: 1')
    fill('d','0'); check('error','większy od zera')
    if (!id('output').hidden || !id('copy').disabled) throw Error('stale result')
    mode('multiply'); fill('n','9007199254740993'); fill('d','3'); check('answer','27021597764222979 os.')
    document.body.dataset.test = 'passed'
  } catch (error) { document.body.dataset.test = 'failed: ' + error.message }
})
`

test('all six questions and invalid input through a headless browser', async t => {
  let browser
  for (const executable of [process.env.CHROME_BIN, '/usr/bin/google-chrome', '/opt/google/chrome/chrome', '/usr/lib/chromium/chromium'].filter(Boolean)) {
    try { await access(executable); browser = executable; break } catch { /* try the next installation */ }
  }
  if (!browser) return t.skip('Chrome executable unavailable')
  const [page, module] = await Promise.all(['index.html', 'calculator.mjs'].map(file => readFile(new URL(file, root), 'utf8')))
  const server = createServer((req, res) => {
    if (req.url === '/') {
      res.setHeader('content-type','text/html; charset=utf-8')
      return res.end(page.replace('</body>', '<script>' + exercise + '</script></body>'))
    }
    if (req.url === '/calculator.mjs') {
      res.setHeader('content-type','application/javascript')
      return res.end(module)
    }
    res.writeHead(404).end()
  })
  const profile = await mkdtemp(join(tmpdir(), 'worldifact-calc-'))
  t.after(async () => {
    server.closeAllConnections()
    if (server.listening) await new Promise(resolve => server.close(resolve))
    await rm(profile, { recursive:true, force:true })
  })
  await new Promise((resolve, reject) => { server.once('error', reject); server.listen(0, '127.0.0.1', resolve) })
  const { stdout } = await run(browser, ['--headless', '--disable-gpu', '--no-sandbox', '--disable-dev-shm-usage', '--disable-background-networking', '--user-data-dir=' + profile, '--virtual-time-budget=4000', '--dump-dom', 'http://127.0.0.1:' + server.address().port], { timeout: 30000 })
  assert.match(stdout.match(/<body[^>]*>/)?.[0] ?? '', /data-test="passed"/)
})
