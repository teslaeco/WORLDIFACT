import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'
import { demoBlueprint } from '../src/lib/blueprint.ts'
import { crystalGameConfig, crystalGameHtml, localCrystalBlueprint, PUBLIC_CRYSTAL_PROMPT } from '../src/lib/crystalGame.ts'

const blueprint = demoBlueprint('ocean')
const template = await readFile(new URL('../src/lib/crystal-game.html', import.meta.url), 'utf8')

test('a lighthouse request produces a deterministic island scene with the requested crystal count', () => {
  const spec = crystalGameConfig(PUBLIC_CRYSTAL_PROMPT, blueprint)
  assert.equal(spec.scene, 'lighthouse')
  assert.equal(spec.count, 5)
  assert.equal(crystalGameConfig('A lighthouse with 7 crystals', blueprint).count, 7)
  assert.equal(crystalGameConfig('A lighthouse; collect FIVE crystals', blueprint).count, 5)
  assert.equal(crystalGameConfig('Collect twenty-five crystals', blueprint).count, 25)
  assert.equal(crystalGameConfig('Dwadzieścia pięć kryształów', blueprint).count, 25)
  assert.deepEqual(crystalGameConfig(PUBLIC_CRYSTAL_PROMPT, blueprint), spec)
  assert.equal(crystalGameConfig('A plain arena', blueprint).scene, 'plain')
  assert.throws(() => crystalGameConfig('Collect 999 crystals', blueprint), RangeError)
})

test('the exported standalone game safely carries the description and supports older blueprint data', () => {
  const prompt = PUBLIC_CRYSTAL_PROMPT + " </script> & $&"
  const html = crystalGameHtml(template, prompt, blueprint, 'pl')
  assert.equal((html.match(/<\/script>/gi) || []).length, 1)
  assert.ok(!html.includes('__WORLDIFACT_GAME_CONFIG__'))
  const serialized = html.match(/\}\)\((\{[^<]*\})\);\s*<\/script>/)?.[1]
  assert.ok(serialized)
  assert.deepEqual(JSON.parse(serialized), crystalGameConfig(prompt, blueprint, 'pl'))
  assert.match(html, /paintIsland/)
  assert.match(html, /requestAnimationFrame/)
})

test('the checked-in five-crystal download is the exact normal Polish result', async () => {
  const world = localCrystalBlueprint(PUBLIC_CRYSTAL_PROMPT)
  assert.equal(world.biome, 'ocean')
  assert.equal(world.title, 'Lighthouse Island')
  const download = await readFile(new URL('../public/experiments/lighthouse/lighthouse-crystals-fixed.html', import.meta.url), 'utf8')
  assert.equal(crystalGameHtml(template, PUBLIC_CRYSTAL_PROMPT, world, 'pl'), download)
})
