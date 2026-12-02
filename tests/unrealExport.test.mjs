import assert from 'node:assert/strict'
import test from 'node:test'
import { createHash } from 'node:crypto'
import { execFileSync, spawnSync } from 'node:child_process'
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { unzipSync } from 'three/addons/libs/fflate.module.js'
import { makeUnrealPackage, inspectScene } from '../public/test-unreal-worldifact/unreal-export/package.mjs'

import { canExportCatalogRow } from '../public/test-unreal-worldifact/unreal-export/catalog.mjs'

test('only distributed GLBs are offered, including the published canopy model',()=>{
  const check=glb=>canExportCatalogRow({name:'Example',glb,glb_sha256:'a'.repeat(64)})
  assert.equal(check('canopy-flight/models/ram-air-canopy/ram-air-canopy.glb'),true)
  for(const path of ['canopy-flight/models/other/other.glb','models/../private/model.glb','https://example.invalid/model.glb','models/local.blend'])
    assert.equal(check(path),false)
  assert.equal(canExportCatalogRow({name:'Preview only', master:'private/coat.blend'}),false)
})

function fixture(external = false) {
  // One indexed-free triangle; padding tests multi-chunk hashing and storage.
  const bytes = 1048580
  const doc = {asset:{version:'2.0'},scene:0,scenes:[{nodes:[0]}],
    nodes:[{mesh:0}],meshes:[{primitives:[{attributes:{POSITION:0}}]}],
    accessors:[{bufferView:0,componentType:5126,count:3,type:'VEC3',min:[0,0,0],max:[1,1,0]}],
    bufferViews:[{buffer:0,byteLength:36}],buffers:[{byteLength:bytes}],
    ...(external?{images:[{uri:'https://elsewhere.invalid/image.png'}]}:{})}
  const json=Buffer.from(JSON.stringify(doc)), padded=(json.byteLength+3)&~3
  const file=Buffer.alloc(28+padded+bytes)
  file.write('glTF');file.writeUInt32LE(2,4);file.writeUInt32LE(file.length,8)
  file.writeUInt32LE(padded,12);file.write('JSON',16)
  file.fill(32,20,20+padded);json.copy(file,20)
  file.writeUInt32LE(bytes,20+padded);file.write('BIN\0',24+padded)
  file.writeFloatLE(1,28+padded+12);file.writeFloatLE(1,28+padded+28)
  return file
}
function installLocalImporter(t) {
  const importer=new URL('../public/test-unreal-worldifact/unreal-export/import_worldifact.py',import.meta.url)
  t.mock.method(globalThis,'fetch',async url=>{
    assert.equal(String(url),String(importer))
    return new Response(await readFile(importer))
  })
}
test('the browser ZIP preserves a multi-chunk GLB and passes external Python preflight',async t=>{
  installLocalImporter(t)
  const source=fixture(), expected=createHash('sha256').update(source).digest('hex'), updates=[]
  const result=await makeUnrealPackage(new Blob([source]),{expectedHash:expected,onProgress:n=>updates.push(n)})
  assert.deepEqual(updates,[1048576,source.length])
  assert.equal(result.name,'WORLDIFACT-Unreal-'+expected.slice(0,12)+'.zip')
  const archive=unzipSync(new Uint8Array(await result.blob.arrayBuffer()))
  assert.deepEqual(Object.keys(archive).sort(),['README.txt','import_worldifact.py','manifest.json','scene.glb'])
  assert.ok(source.equals(archive['scene.glb']))
  assert.equal(JSON.parse(Buffer.from(archive['manifest.json'])).sha256,expected)
  const directory=await mkdtemp(join(tmpdir(),'worldifact-unreal-'))
  t.after(()=>rm(directory,{recursive:true,force:true}))
  await Promise.all(Object.entries(archive).map(([name,data])=>writeFile(join(directory,name),data)))
  const script=join(directory,'import_worldifact.py')
  assert.match(execFileSync('python3',[script,'--check'],{encoding:'utf8'}),new RegExp(expected))
  source[source.length-1]^=1
  await writeFile(join(directory,'scene.glb'),source)
  const invalid=spawnSync('python3',[script,'--check'],{encoding:'utf8'})
  assert.notEqual(invalid.status,0)
  assert.match(invalid.stderr,/checksum/)
})
test('external resources, corrupt lengths, hash mismatch and revoked operations fail closed',async t=>{
  installLocalImporter(t)
  await assert.rejects(()=>inspectScene(new Blob([fixture(true)])),/Embed all/)
  const damaged=fixture()
  damaged.writeUInt32LE(7,8)
  await assert.rejects(()=>inspectScene(new Blob([damaged])),/binary header/)
  const model=new Blob([fixture()])
  await assert.rejects(()=>makeUnrealPackage(model,{expectedHash:'0'.repeat(64)}),/SHA-256/)
  await assert.rejects(()=>makeUnrealPackage(model,{signal:AbortSignal.abort()}),{name:'AbortError'})
})
