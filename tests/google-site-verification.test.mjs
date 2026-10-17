import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'

const verificationFile = new URL('../public/google3b6fe4cd02f9c7ef.html', import.meta.url)

test('Google Search Console ownership file matches the issued token exactly', async () => {
  const body = await readFile(verificationFile, 'utf8')
  assert.equal(body, 'google-site-verification: google3b6fe4cd02f9c7ef.html')
})
