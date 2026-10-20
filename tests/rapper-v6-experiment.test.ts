import test from 'node:test'
import assert from 'node:assert/strict'
import {RAPPER_V6, ROLE_BY_MATERIAL, readStoredTextureArchive, verifiedHostedAsset} from '../src/lib/rapperV6Experiment.ts'
function storedArchive(role='stone',kinds:readonly string[]=['baseColor','normal','metallicRoughness']){
 const chunks:Buffer[]=[]
 for(const kind of kinds){
  const filename=Buffer.from('textures/'+role+'/'+kind+'.jpg')
  const payload=Buffer.from([0xff,0xd8,0xff,0xd9])
  const header=Buffer.alloc(30)
  header.writeUInt32LE(0x04034b50,0);header.writeUInt16LE(20,4)
  header.writeUInt32LE(payload.length,18);header.writeUInt32LE(payload.length,22)
  header.writeUInt16LE(filename.length,26)
  chunks.push(header,filename,payload)
 }
 const end=Buffer.alloc(4);end.writeUInt32LE(0x02014b50,0)
 const buf=Buffer.concat([...chunks,end])
 return buf.buffer.slice(buf.byteOffset,buf.byteOffset+buf.byteLength)
}
test('V6 source evidence is truthful: locally generated geometry, not hosted H100',()=>{
 assert.equal(RAPPER_V6.meshCount,803)
 assert.equal(RAPPER_V6.triangles,797496)
 assert.equal(RAPPER_V6.gpuGenerated,false)
 assert.equal(RAPPER_V6.referenceAccepted,false)
 assert.equal(RAPPER_V6.hostedModelUrl,null)
 assert.equal(verifiedHostedAsset(null,RAPPER_V6.geometryBytes,RAPPER_V6.geometrySha256),false)
})
test('each correct ZIP exposes three independent packed PBR map bytes',()=>{
 const maps=readStoredTextureArchive(storedArchive())
 assert.deepEqual(maps.map(item=>item.kind),['baseColor','normal','metallicRoughness'])
 assert.ok(maps.every(item=>item.role==='stone'&&item.bytes.length===4))
})
test('unsafe, incomplete and cross-category ZIPs are rejected',()=>{
 assert.throws(()=>readStoredTextureArchive(storedArchive('../secret')),/Wrong|duplicate/)
 assert.throws(()=>readStoredTextureArchive(storedArchive('stone',['baseColor'])),/three|size/)
 assert.throws(()=>readStoredTextureArchive(new ArrayBuffer(4)),/size/)
})
test('all 23 real V6 material roles are assigned to a shared PBR category',()=>{
 const roles=['sandstone','sandstone-shadow','white','amber','amber-light','pupil','eye-specular',
  'hoodie','hoodie-light','hoodie-dark','pants','pants-panel','cloth-stitch','cap','cap-seam',
  'cap-strap','gold','gold-shadow','shoe-green','shoe-green-light','shoe-cream','outsole',
  'outsole-green','watch-dial']
 assert.ok(roles.every(role=>ROLE_BY_MATERIAL[role]))
})
