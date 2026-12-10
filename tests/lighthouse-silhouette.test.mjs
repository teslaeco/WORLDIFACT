import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { createHash } from 'node:crypto'

const output = new URL('../public/experiments/lighthouse/exports/', import.meta.url)
const hash = data => createHash('sha256').update(data).digest('hex')

test('each downloadable silhouette GLB includes its own geometry and the downloadable 1024 px normal texture', async () => {
  const normal = await readFile(new URL('lighthouse-hull-normal.png', output))
  assert.equal(normal.subarray(1, 4).toString(), 'PNG')
  assert.deepEqual([normal.readUInt32BE(16), normal.readUInt32BE(20)], [1024, 1024])
  const geometry = new Set()
  for (const kind of ['render', 'sketch', 'video']) {
    const file = await readFile(new URL(`lighthouse-${kind}-hull.glb`, output))
    assert.equal(file.subarray(0, 4).toString(), 'glTF')
    assert.equal(file.readUInt32LE(4), 2)
    assert.equal(file.readUInt32LE(8), file.length)
    const end = 20 + file.readUInt32LE(12)
    const gltf = JSON.parse(file.subarray(20, end).toString())
    const binary = file.subarray(end + 8)
    const slice = i => { const { byteOffset, byteLength } = gltf.bufferViews[i]; return binary.subarray(byteOffset, byteOffset + byteLength) }
    const primitive = gltf.meshes[0].primitives[0]
    assert.deepEqual(gltf.asset.extras.referenceViews, ['front', 'right'])
    for (const key of ['POSITION', 'NORMAL', 'COLOR_0', 'TEXCOORD_0']) assert.ok(gltf.accessors[primitive.attributes[key]].count > 0)
    assert.ok(gltf.accessors[primitive.indices].count > 300)
    geometry.add(hash(slice(gltf.accessors[primitive.attributes.POSITION].bufferView)))
    const texture = gltf.textures[gltf.materials[primitive.material].normalTexture.index]
    assert.equal(gltf.images[texture.source].mimeType, 'image/png')
    assert.deepEqual(slice(gltf.images[texture.source].bufferView), normal)
  }
  assert.equal(geometry.size, 3)
})
