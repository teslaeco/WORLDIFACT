import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

const inputs = new URL('../public/experiments/lighthouse/inputs/', import.meta.url)
const file = name => readFile(new URL(name, inputs))

test('the authored lighthouse GLB embeds the downloadable plaster map', async () => {
  const bytes = await file('reference.glb')
  assert.equal(bytes.subarray(0,4).toString(), 'glTF')
  assert.equal(bytes.readUInt32LE(4), 2)
  assert.equal(bytes.readUInt32LE(8), bytes.length)
  const jsonEnd = 20 + bytes.readUInt32LE(12)
  const scene = JSON.parse(bytes.subarray(20,jsonEnd).toString())
  const image = scene.images.find(entry => entry.mimeType === 'image/png')
  const view = scene.bufferViews[image.bufferView]
  const start = jsonEnd + 8 + (view.byteOffset || 0)
  assert.deepEqual(bytes.subarray(start, start + view.byteLength), await file('plaster.png'))
  assert.ok(scene.materials.some(material => material.pbrMetallicRoughness.baseColorTexture))
})

test('the renderer and drawn front/side inputs are distinct, aligned RGBA PNGs', async () => {
  const views = await Promise.all(['front.png','side.png','front-sketch.png','side-sketch.png'].map(file))
  for (const png of views) {
    assert.equal(png.subarray(12,16).toString(),'IHDR')
    assert.equal(png.readUInt32BE(16),384)
    assert.equal(png.readUInt32BE(20),384)
    assert.equal(png[25],6)
  }
  assert.equal(new Set(views.map(buffer => buffer.toString('base64'))).size,4)
})
