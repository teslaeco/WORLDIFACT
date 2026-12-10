import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { createRequire } from 'node:module'
import { runInNewContext } from 'node:vm'
import ts from 'typescript'
import * as worlds from '../src/lib/blueprint.ts'
import * as places from '../src/lib/robloxPlace.ts'

const require = createRequire(import.meta.url)

// As in the portal lifecycle tests, drive the actual component event handlers.
// Use real Blob URLs and read the downloadable bytes at the anchor's href.
async function component(name, imports, globals = {}) {
  const file = new URL('../src/components/' + name + '.tsx', import.meta.url)
  const code = ts.transpileModule(await readFile(file, 'utf8'), {
    fileName: file.pathname,
    compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, target: ts.ScriptTarget.ES2022 },
  }).outputText
  let cursor = 0
  const slots = [], effects = []
  const react = {
    useState(initial) {
      const index = cursor++
      if (!(index in slots)) slots[index] = initial
      return [slots[index], value => { slots[index] = typeof value === 'function' ? value(slots[index]) : value }]
    },
    useEffect(callback, deps) {
      const index = cursor++
      if (!slots[index] || deps.some((v, i) => v !== slots[index].deps[i])) {
        slots[index]?.cleanup?.()
        slots[index] = { deps }
        effects.push(() => { slots[index].cleanup = callback() })
      }
    },
  }
  const module = { exports: {} }
  runInNewContext(code, { exports: module.exports, module, URL, AbortController, ...globals,
    require: id => id === 'react' ? react : id in imports ? imports[id] : require(id),
  })
  return {
    render(props) { cursor = 0; const element = module.exports.default(props); while (effects.length) effects.shift()(); return element },
    close() { for (const slot of slots) slot?.cleanup?.() },
  }
}

test('the public Generate button produces a working Roblox place download in both languages', async () => {
  const template = await readFile(new URL('../public' + places.LIGHTHOUSE_PLACE, import.meta.url), 'utf8')
  for (const language of ['pl', 'en']) {
    const game = await component('LighthouseGameExport', { '../lib/blueprint': worlds, './RobloxPlaceDownload': {default: 'download'} })
    const download = await component('RobloxPlaceDownload', { '../lib/robloxPlace': places }, {
      fetch: async path => { assert.equal(path, places.LIGHTHOUSE_PLACE); return new Response(template) },
    })
    try {
      const generate = game.render({language})
      assert.equal(generate.type, 'button')
      generate.props.onClick()
      const props = game.render({language}).props
      assert.equal(props.blueprint.title, 'Lighthouse Island')
      assert.equal(download.render(props).props.role, 'status')
      await new Promise(resolve => setImmediate(resolve))
      const anchor = download.render(props)
      assert.equal(anchor.type, 'a')
      assert.match(anchor.props.download, /\.rbxlx$/)
      const xml = await (await fetch(anchor.props.href)).text()
      assert.equal(xml, await places.exportRobloxPlace(template, props.blueprint).text())
    } finally { game.close(); download.close() }
  }
})
