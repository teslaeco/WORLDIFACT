import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { readFile } from 'node:fs/promises'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import { demoBlueprint } from '../src/lib/blueprint.ts'
import { exportRobloxPlace, LIGHTHOUSE_PLACE } from '../src/lib/robloxPlace.ts'

const root = new URL('../', import.meta.url)
const template = await readFile(new URL('public' + LIGHTHOUSE_PLACE, root), 'utf8')

test('Roblox place rebuilds exactly from the shared native exporter and course sources', () => {
  const script = fileURLToPath(new URL('scripts/lighthouse-game/build.py', root))
  const result = spawnSync('python3', ['-c', "import runpy,sys;sys.stdout.buffer.write(runpy.run_path(sys.argv[1])['build']())", script])
  assert.equal(result.status, 0, String(result.stderr))
  assert.equal(result.stdout.toString('utf8'), template)
})

test('old WorldBlueprints populate an inert, round-trippable XML value and keep all four scripts intact', async () => {
  const blueprint = demoBlueprint('coastal lighthouse')
  blueprint.title = 'Beacon & <bay> $& "Nórth" 🌊'
  const original = JSON.stringify(blueprint)
  const file = exportRobloxPlace(template, blueprint)
  assert.equal(JSON.stringify(blueprint), original)
  const xml = await file.text()
  const check = [
    'import sys,xml.etree.ElementTree as ET,json',
    'r=ET.fromstring(sys.stdin.buffer.read())',
    'assert r.tag=="roblox" and r.attrib["version"]=="4"',
    'data=r.find(".//Item[@class=\'StringValue\']/Properties/string[@name=\'Value\']")',
    'print(data.text)',
  ].join('\n')
  const result = spawnSync('python3', ['-c', check], { input: xml, encoding: 'utf8' })
  assert.equal(result.status, 0, result.stderr)
  assert.deepEqual(JSON.parse(result.stdout), blueprint)
  const sources = (value: string) => [...value.matchAll(/<ProtectedString name="Source">([\s\S]*?)<\/ProtectedString>/g)].map(m => m[1])
  assert.equal(sources(template).length, 4)
  assert.deepEqual(sources(xml), sources(template))
  assert.throws(() => exportRobloxPlace('not a place', blueprint))
})
