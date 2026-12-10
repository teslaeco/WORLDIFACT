import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { readFile, writeFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

const engine = resolve(process.argv[2] || '')
const bytes = await readFile(engine)
assert.equal(createHash('sha256').update(bytes).digest('hex'), '6084e434605cb6b045199e7c34d79a09caff2926478aa89705a818d17e7a07b1',
  'Expected the reviewed WORLDIFACT Studio pilot engine.mjs')
const {default: worker} = await import(pathToFileURL(engine))
const origin = 'https://studio-test.invalid'
const send = request => worker.fetch(request, {PUBLIC_ORIGIN: origin})
const response = await send(new Request(origin + '/mcp', {method: 'POST', headers: {'Content-Type': 'application/json'},
  body: JSON.stringify({jsonrpc:'2.0', id:1, method:'tools/call', params:{name:'create_game', arguments:{terrain:'coast',seed:42}}})}))
assert.equal(response.status, 200)
const {result} = await response.json()
const address = new URL(result.structuredContent.downloadUrl)
assert.equal(address.origin, origin)
const download = await send(new Request(address))
assert.equal(download.status, 200)
const html = Buffer.from(await download.arrayBuffer())
const hash = createHash('sha256').update(html).digest('hex')
assert.equal(hash, '28210595dc2971a246a82a382691b5e82989a140fb06dc0135202280597c295a')
await writeFile(new URL('../../public/experiments/lighthouse/five-checkpoints.html', import.meta.url), html)
console.log('WORLDIFACT Studio HTML sample:', html.length, 'bytes;', hash)
