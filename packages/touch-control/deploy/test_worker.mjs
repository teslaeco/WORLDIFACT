import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {createServer} from 'node:http';

const bytes = Buffer.from('Hello WORLDIFACT.');
const sha256 = createHash('sha256').update(bytes).digest('hex');
const fixture = {mime:'text/html; charset=utf-8',size:bytes.length,sha256,base64:bytes.toString('base64')};
const source = (await readFile(new URL('./worker.template.mjs', import.meta.url), 'utf8')).replace('__TOUCH_CONTROL_ASSETS__', JSON.stringify({'demo/index.html':fixture,'control.js':{...fixture,mime:'text/javascript; charset=utf-8'},'extension.zip':{...fixture,mime:'application/zip',download:'extension.zip'}}));
const {default:worker} = await import('data:text/javascript;base64,' + Buffer.from(source).toString('base64'));
const base='https://worldifact.com/tools/touch-control/';
const request=(path='demo/',options={})=>worker.fetch(new Request(base+path,options));

test('GET and HEAD return exact bytes and immutable evidence identity', async()=>{
  const get=await request(); assert.equal(get.status,200); assert.equal(await get.text(),bytes.toString());
  assert.equal(get.headers.get('etag'),'"'+sha256+'"');
  const head=await request('demo/',{method:'HEAD'}); assert.equal(await head.text(),'');
  assert.equal(head.headers.get('content-length'),String(bytes.length));
});
test('conditional response preserves security and has no body length',async()=>{
  const response=await request('demo/',{headers:{'If-None-Match':'"'+sha256+'"'}});
  assert.equal(response.status,304);assert.equal(await response.text(),'');assert.equal(response.headers.get('content-length'),null);
  assert.ok(response.headers.get('content-security-policy').includes("connect-src 'none'"));
});
test('strict route, host and explicit allowlist reject unrelated paths',async()=>{
  for(const path of ['private.txt','../creator-mouse.html','%69ndex.html','__proto__','index.html/','extension/../missing','/index.html']){
    assert.equal((await request(path)).status,404,path);
  }
  assert.equal((await worker.fetch(new Request('https://unrelated.example/tools/touch-control/'))).status,404);
  assert.equal((await worker.fetch(new Request('https://worldifact.com/atelier/creator-mouse.html'))).status,404);
  assert.equal((await worker.fetch(new Request('https://www.worldifact.com/tools/touch-control/demo/'))).status,200);
});
test('writes are refused and slash redirect never forwards query data',async()=>{
  for(const method of ['POST','PUT','DELETE','PATCH','OPTIONS'])assert.equal((await request('demo/',{method})).status,405);
  const response=await worker.fetch(new Request('https://worldifact.com/tools/touch-control?private=ignored'));
  assert.equal(response.status,302);assert.equal(response.headers.get('location'),'/tools/touch-control/demo/');
});
test('JS MIME, ZIP attachment and CSP are explicit',async()=>{
  const js=await request('control.js');assert.equal(js.headers.get('content-type'),'text/javascript; charset=utf-8');
  const zip=await request('extension.zip');assert.equal(zip.headers.get('content-disposition'),'attachment; filename="extension.zip"');
  for(const response of [js,zip,await request('missing')]){
    assert.equal(response.headers.get('cache-control'),'no-store');
    assert.equal(response.headers.get('x-content-type-options'),'nosniff');
    assert.equal(response.headers.get('referrer-policy'),'no-referrer');
    assert.ok(response.headers.get('content-security-policy').includes("form-action 'none'"));
  }
});
test('real localhost HTTP transport preserves static response, HEAD and errors',async()=>{
  const server=createServer(async(req,res)=>{
    const response=await worker.fetch(new Request('https://worldifact.com'+req.url,{method:req.method,headers:req.headers}));
    res.writeHead(response.status,Object.fromEntries(response.headers));res.end(Buffer.from(await response.arrayBuffer()));
  });
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  try{
    const url=`http://127.0.0.1:${server.address().port}/tools/touch-control/demo/`;
    const actual=await fetch(url);assert.equal(actual.status,200);assert.equal(await actual.text(),bytes.toString());
    const head=await fetch(url,{method:'HEAD'});assert.equal(head.headers.get('content-length'),String(bytes.length));assert.equal(await head.text(),'');
    assert.equal((await fetch(url+'absent.js')).status,404);
  }finally{await new Promise(resolve=>server.close(resolve));}
});
