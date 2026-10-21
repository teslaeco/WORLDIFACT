import test from 'node:test'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { build } from 'esbuild'
import { Miniflare, convertV4MiniflareOptions } from 'miniflare'
import { fileURLToPath } from 'node:url'

test('native Workers and R2 return bounded exact ranges with immutable identity', async t => {
  const total = 9 * 1024 * 1024, raw = new Uint8Array(total)
  raw.set([137,80,78,71,13,10,26,10]); const view = new DataView(raw.buffer)
  view.setUint32(8,13); view.setUint32(12,0x49484452); view.setUint32(16,8192); view.setUint32(20,8192)
  const sha = createHash('sha256').update(raw).digest('hex')
  const id = '12345678-1234-4234-8234-123456789abc', scope = '55055d5f79ce5573d5fb08fb0b0ca7295fe32385ba172872dc2843b51d5d7249'
  const prefix = `jobs/${scope}/${id}/outputs/`
  const entries = [
    {id:'geometry',name:'model.geometry.glb',bytes:24,sha256:'a'.repeat(64),mime:'model/gltf-binary'},
    {id:'original',name:'model.textured.glb',bytes:24,sha256:'a'.repeat(64),mime:'model/gltf-binary'},
    {id:'manifest',name:'manifest.json',bytes:2,sha256:'b'.repeat(64),mime:'application/json'},
    {id:`texture-${sha}`,name:`${sha}.png`,bytes:total,sha256:sha,mime:'image/png',width:8192,height:8192},
  ]
  const files = Object.fromEntries(entries.map(file => [file.id,{key:prefix+file.name,bytes:file.bytes,sha256:file.sha256,mime:file.mime}]))
  const model = {revision:'general3d-owner-library-v1',id,fingerprint:'c'.repeat(64),prompt:'Synthetic inert range fixture',at:1,completedAt:1,resultSha256:'d'.repeat(64),
    imported:{revision:'general3d-owner-library-v1',geometryEngine:'microsoft/TRELLIS.2-4B',planner:'no-astra-image-conditioned',conditioning:'single-image',preview:'untextured-geometry',artifacts:entries},preview:files.geometry,files}
  const bundle = await build({stdin:{contents:`
    import {importedModelDownload} from './server/importedModelLibrary.ts';
    const model=${JSON.stringify(model)};
    export default {async fetch(request,env){
      if(new URL(request.url).pathname==='/seed'){
        const raw=new Uint8Array(${total});raw.set(${JSON.stringify([...raw.slice(0,33)])});
        await env.BUCKET.put(${JSON.stringify(files[entries[3].id].key)},raw,{customMetadata:{sha256:'${sha}'},httpMetadata:{contentType:'image/png'}});
        return new Response('Synthetic fixture seeded');
      }
      return importedModelDownload(env.BUCKET,model,'texture-${sha}',request);
    }};`,resolveDir:fileURLToPath(new URL('..',import.meta.url))},bundle:true,write:false,format:'esm',platform:'neutral'})
  const mf = new Miniflare(convertV4MiniflareOptions({modules:true,compatibilityDate:'2026-09-14',cf:false,r2Buckets:['BUCKET'],script:bundle.outputFiles[0].text,
    outboundService:()=>new Response('External calls disabled',{status:503})}))
  t.after(()=>mf.dispose())
  assert.equal((await mf.dispatchFetch('http://localhost/seed')).status,200)
  const checksum = createHash('sha256')
  for(let start=0;start<total;start+=4*1024*1024){
    const end=Math.min(total,start+4*1024*1024)-1
    const response=await mf.dispatchFetch('http://localhost/download',{headers:{Range:`bytes=${start}-${end}`,'If-Match':`"${sha}"`}})
    assert.equal(response.status,206)
    assert.equal(response.headers.get('Content-Range'),`bytes ${start}-${end}/${total}`)
    assert.equal(response.headers.get('ETag'),`"${sha}"`)
    const bytes=new Uint8Array(await response.arrayBuffer());assert.equal(bytes.length,end-start+1);checksum.update(bytes)
  }
  assert.equal(checksum.digest('hex'),sha)
})
